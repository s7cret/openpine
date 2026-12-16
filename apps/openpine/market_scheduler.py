"""Durable rolling windows. Each cycle has one cut and a bounded admission cursor."""
from dataclasses import asdict
import re
import time

from packages.contracts.calendar import floor_open,shift_open
from packages.contracts.market import HistoryRequest,InstrumentKey
from packages.contracts.wire import canonical,loads
from packages.marketdata.registry import channels,validate
from packages.marketdata.timeframes import check


def integer(v,a,b):
    if type(v)!=int or not a<=v<=b:raise ValueError(f'Expected an integer in {a}..{b}.')
    return v


def identifier(value):
    if type(value)!=str or not re.fullmatch(r'[\w.-]{1,60}',value):raise ValueError('Invalid schedule name.')
    return value


def plan(symbols,name,interval=900,timeframe='60',bars=1000,tail=2,priority=5,kind='history',channel=None,enabled=True):
    if type(symbols)!=list or not 1<=len(symbols)<=10000:raise ValueError('Use 1..10000 instruments.')
    if kind not in ('history','catalog','quotes','events','repair') or type(enabled)!=bool:
        raise ValueError('Invalid schedule kind or status.')
    check(timeframe)
    keys=list(dict.fromkeys(InstrumentKey.from_pine(s) for s in symbols))
    if kind in ('quotes','catalog'):
        keys=list({k.profile:k for k in keys}.values())
    for k in keys:
        if kind in ('history','repair'):validate(k,timeframe)
        elif k.price_kind!='trade' or kind=='events' and channel not in channels(k.exchange,k.market):
            raise ValueError('Unsupported channel or price kind.')
    if kind!='events' and channel is not None:raise ValueError('Only event schedules take a channel.')
    # Round-robin across venues even when a group was pasted in exchange order.
    grouped={}
    for k in keys:grouped.setdefault(k.exchange,[]).append(k.pine_symbol)
    symbols=[g[i] for i in range(max(map(len,grouped.values()))) for g in grouped.values() if i<len(g)]
    return dict(name=identifier(name),interval=integer(interval,60,604800),timeframe=timeframe,
                bars=integer(bars,1,100000),tail=integer(tail,0,500),priority=integer(priority,0,9),
                kind=kind,channel=channel,enabled=enabled,symbols=symbols)


def window(key,tf,bars,now):
    end=floor_open(now,tf)
    return HistoryRequest(key,tf,shift_open(end,tf,-bars),end)


def combine(ranges):
    merged=[]
    for a,b in sorted(ranges):
        if b<=a:continue
        if merged and a<=merged[-1][1]:merged[-1][1]=max(b,merged[-1][1])
        else:merged.append([a,b])
    return merged


def recheck(store,namespace,query,request,end,options):
    ranges=store.missing(namespace,query)
    if options.get('tail'):
        ranges=list(ranges)+[(max(query.start_ms,shift_open(end,request.timeframe,-min(options['tail'],options['bars']))),end)]
    for a,b in options.get('holes',[]):
        ranges=list(ranges)+[(max(query.start_ms,a),min(end,b))]
    return combine(ranges)


class Scheduler:
    def __init__(self,history):
        self.h=history
        self.db=history.manager.db
        self.next_check=0

    def maintenance(self,now):
        state=self.read('maintenance:periodic')
        if not state or not state['interval'] or state['due']>now:return
        from .partition_center import post
        try:
            post(self.h,'maintain',dict(operation=state['operation']))
            state.update(due=now+1000*state['interval'],error=None)
        except ValueError as exc:
            state.update(due=now+60000,error=str(exc))
        self.put('maintenance:periodic',state)

    def put(self,key,value):
        self.db.execute('INSERT OR REPLACE INTO settings(name,value) VALUES(?,?)',(key,canonical(value)))

    def read(self,key):
        row=self.db.execute('SELECT value FROM settings WHERE name=?',(key,))
        return loads(row[0][0]) if row else None

    def list(self):
        return [loads(v) for v, in self.db.execute("SELECT value FROM settings WHERE name GLOB 'schedule:state:*' ORDER BY name")]

    def configure(self,payload):
        if type(payload)!=dict or not {'name','symbols'}<=payload.keys()<={'name','symbols','timeframe','interval','bars','priority','enabled','kind','channel','tail'}:
            raise ValueError('Invalid schedule fields.')
        config=plan(**payload)
        symbols=config.pop('symbols')
        name=config['name']
        state=dict(config,count=len(symbols),due=0,cursor=0,cut=None,active={},failed=0,completed=0,
                   cycles=0,last_error=None,retries=[],recent=[],last_dispatch=0)
        with self.db.transaction():
            old=self.read('schedule:state:'+name)
            if old and old['active']:raise ValueError('Pause and drain active tasks before replacing this group.')
            if not old and len(self.list())>=128:raise ValueError('Schedule limit reached.')
            self.db.execute('DELETE FROM settings WHERE name GLOB ?',('schedule:members:'+name+':*',))
            for i in range(0,len(symbols),256):
                self.put(f'schedule:members:{name}:{i//256}',symbols[i:i+256])
            self.put('schedule:state:'+name,state)
        self.next_check=0
        return state

    def change(self,name,action):
        key='schedule:state:'+identifier(name)
        with self.db.transaction():
            s=self.read(key)
            if not s:raise ValueError('Unknown schedule.')
            if action=='delete':
                if s['active']:raise ValueError('Pause and drain tasks first.')
                self.db.execute('DELETE FROM settings WHERE name=? OR name GLOB ?',(key,'schedule:members:'+name+':*'))
                return dict(deleted=name)
            if action not in ('pause','resume','run'):raise ValueError('Invalid action.')
            s['enabled']=action!='pause'
            if action=='run':s['due']=0
            self.put(key,s)
        self.next_check=0
        return s

    def submit(self,s,symbol,holes):
        key=InstrumentKey.from_pine(symbol)
        if s['kind']=='catalog':return self.h.refresh_catalog(asdict(key))
        if s['kind']=='quotes':return self.h.scanner.refresh([key.profile])[0]
        if s['kind']=='events':return self.h.events(asdict(key),s['channel'])
        req=window(key,s['timeframe'],s['bars'],s['cut'])
        return self.h.repository.submit(dict(req.payload(),sync=dict(tail=s['tail'],bars=s['bars'],holes=holes)))

    def reap(self,s,now):
        for task,job in list(s['active'].items()):
            current=self.h.repository.task(task)
            status=current['status']
            if status not in ('succeeded','empty','failed','cancelled'):continue
            del s['active'][task]
            failed=status!='succeeded'
            report=current.get('coverage') or {}
            holes=[[v['start_ms'],v['end_ms']] for v in report.get('intervals',[])
                   if v['reason'] in ('missing_candle','not_fetched')][:64]
            suspect=current.get('suspect',[])
            if suspect and job['attempt']==0 and not failed:
                s['retries'].append(dict(job,holes=suspect,attempt=1,due=now+5000))
            elif failed and status!='cancelled' and job['attempt']<2 and (holes or not report):
                s['retries'].append(dict(job,holes=holes,attempt=job['attempt']+1,due=now+5000*2**job['attempt']))
            else:
                s['completed']+=1
                s['failed']+=int(failed)
            if failed:s['last_error']=current.get('error') or status
            s['recent']=(s['recent']+[dict(symbol=job['symbol'],task=task,status=status,quality=current.get('quality'))])[-12:]
        if s['cut'] is not None and s['cursor']==s['count'] and not s['active'] and not s['retries']:
            s.update(cut=None,due=max(now+1000,s['cut']+s['interval']*1000),cycles=s['cycles']+1)

    def tick(self,now=None):
        if now is None:
            if time.monotonic()<self.next_check:return
            self.next_check=time.monotonic()+1
            now=time.time_ns()//1000000
        self.maintenance(now)
        with self.db.transaction():
            plans=self.list()
            if not plans:return
            slots=24-self.db.execute("SELECT count(*) FROM data_tasks WHERE status IN ('queued','running','interrupted')")[0][0]
            for s in sorted(plans,key=lambda v:(-v['priority'],v['last_dispatch'],v['name'])):
                if not s['active'] and (not s['enabled'] or s['due']>now):continue
                old=canonical(s)
                self.reap(s,now)
                if s['enabled'] and s['due']<=now and slots>0:
                    if s['cut'] is None:s.update(cut=now,cursor=0,failed=0,completed=0,last_error=None)
                    for _ in range(min(8,slots)):
                        job=next((x for x in s['retries'] if x['due']<=now),None)
                        if job:s['retries'].remove(job)
                        elif s['cursor']<s['count'] and len(s['retries'])<24:
                            i=s['cursor']
                            symbol=self.read(f"schedule:members:{s['name']}:{i//256}")[i%256]
                            job=dict(symbol=symbol,attempt=0,holes=[])
                            s['cursor']+=1
                        else:break
                        try:
                            result=self.submit(s,job['symbol'],job['holes'])
                            s['active'][result['task_id']]=job
                            slots-=1
                            s['last_dispatch']=now
                        except ValueError as exc:
                            s['last_error']=str(exc)
                            s['failed']+=1
                            s['completed']+=1
                if old!=canonical(s):self.put('schedule:state:'+s['name'],s)
        self.h.wake.set()
