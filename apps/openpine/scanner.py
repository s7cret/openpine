"""Durable watchlist, bounded quote refreshes and rolling history jobs."""
import time
from dataclasses import asdict

from packages.contracts.market import HistoryRequest,InstrumentKey
from packages.contracts.wire import canonical,loads
from packages.marketdata.quotes import FIELDS,pair,quality
from packages.marketdata.registry import module,health,validate


class Scanner:
    def __init__(self,history):
        self.history=history
        self.db=history.manager.db
        self.next_check=0

    def load(self,name,default):
        rows=self.db.execute('SELECT value FROM settings WHERE name=?',('scanner:'+name,))
        return loads(rows[0][0]) if rows else default

    def save(self,name,value):
        self.db.execute('INSERT OR REPLACE INTO settings(name,value) VALUES(?,?)',('scanner:'+name,canonical(value)))

    def refresh(self,profiles):
        if type(profiles)!=list or not 1<=len(profiles)<=32:raise ValueError('Select 1..32 markets.')
        tasks=[]
        with self.db.transaction():
            for profile in profiles:
                if type(profile)!=str:raise ValueError('Invalid market.')
                e,_,m=profile.partition('.')
                sample=module(e).SAMPLE.get(m)
                if not sample:raise ValueError('Unknown market.')
                key=InstrumentKey(e,m,sample)
                tasks.append(self.history.repository.submit(dict(schema_version='openpine.quotes.1',instrument=asdict(key))))
        self.history.wake.set()
        return tasks

    def configure(self,symbols,interval=0,timeframe='60',bars=24):
        if type(symbols)!=list or len(symbols)>1000:raise ValueError('Maximum 1000 symbols.')
        keys=[InstrumentKey.from_pine(s) for s in symbols]
        if type(interval)!=int or interval and not 60<=interval<=86400:raise ValueError('Set interval in seconds or zero to stop.')
        if type(bars)!=int or not 1<=bars<=10000 or type(timeframe)!=str or not timeframe.isdigit() or len(timeframe)>5:
            raise ValueError('Invalid rolling minute window.')
        if interval:
            if not 1<=len(keys)<=32:raise ValueError('Schedule 1..32 instruments.')
            for k in keys:validate(k,timeframe)
        value=dict(symbols=list(dict.fromkeys(k.pine_symbol for k in keys)),interval=interval,timeframe=timeframe,bars=bars,due=0)
        self.save('watch',value)
        return value

    def sync(self,symbols,timeframe,bars,now,*,scheduled=False):
        if type(symbols)!=list or not 1<=len(symbols)<=32 or type(bars)!=int or not 1<=bars<=10000:
            raise ValueError('Expected 1..32 symbols and 1..10000 bars.')
        if type(timeframe)!=str or not timeframe.isdigit() or len(timeframe)>5 or not int(timeframe):
            raise ValueError('Expected a positive minute timeframe.')
        step=int(timeframe)*60000
        end=now//step*step
        if scheduled:
            with self.db.transaction():
                return [self.history.repository.submit(dict(
                    HistoryRequest(InstrumentKey.from_pine(s),timeframe,end-step*bars,end).payload(),
                    sync=dict(tail=min(2,bars),bars=bars,holes=[]))) for s in symbols]
        return self.history.batch([HistoryRequest(InstrumentKey.from_pine(s),timeframe,end-step*bars,end,
                                                  refresh=True).payload() for s in symbols])

    def tick(self):
        if time.monotonic()<self.next_check:return
        self.next_check=time.monotonic()+5
        now=time.time_ns()//1000000
        with self.db.transaction():
            rule=self.load('watch',{})
            if not rule.get('interval') or rule['due']>now:return
            try:
                tasks=self.sync(rule['symbols'],rule['timeframe'],rule['bars'],now,scheduled=True)
                rule.update(tasks=[t['task_id'] for t in tasks],error=None,due=now+rule['interval']*1000)
            except ValueError as exc:
                rule.update(error=str(exc),due=now+60000)
            self.save('watch',rule)

    def resolve(self,symbol,as_of=None):
        repository=self.history.repository
        key=InstrumentKey.from_pine(symbol)
        meta=repository.instrument(key,as_of=as_of)
        alias=None
        if not meta and symbol.isascii() and symbol.upper()==symbol and len(symbol.split(':')[1])<=64:
            alias=repository.resolve_alias(symbol,as_of=as_of)
            if alias:
                key=alias
                meta=repository.instrument(key,as_of=as_of)
        peers=[]
        if meta and key.market=='spot' and meta.base_asset and meta.quote_asset:
            for candidate in repository.search_instruments(meta.base_asset,200,as_of=as_of):
                row=InstrumentKey.from_payload(candidate['instrument'])
                if (row.market=='spot' and row.price_kind==key.price_kind and row!=key
                        and candidate['base_asset']==meta.base_asset and candidate['quote_asset']==meta.quote_asset
                        and candidate['status']=='TRADING'):
                    peers.append(row.pine_symbol)
        return dict(symbol=key.pine_symbol,alias=bool(alias),known=bool(meta),instrument=asdict(key),
                    metadata=meta.payload() if meta else None,alternatives=peers)

    def view(self,q='',profile='',sort='volume',order='desc',watch='0',limit='100',resolve='',offset='0',threshold='5'):
        if not 0<=int(offset)<=1000000 or sort not in (*FIELDS,'symbol','time_ms','deviation_pct') or order not in ('asc','desc') or not 1<=int(limit)<=1000:
            raise ValueError('Invalid scanner sorting or limit.')
        config=self.load('watch',{'symbols':[]})
        selected=set(config['symbols'])
        rows=[]
        for value, in self.db.execute("SELECT value FROM settings WHERE name GLOB 'scanner:quotes:*' ORDER BY name"):
            batch=loads(value)
            for r in batch['rows']:
                r.update(partial=batch.get('partial',False),profile=batch['profile'],task_id=batch['task_id'],observed_ms=batch['observed_ms'])
                rows.append(r)
        quality(rows,time.time_ns()//1000000,float(threshold))
        if resolve:
            key=InstrumentKey.from_pine(resolve)
            target=pair(key)
            rows=[r for r in rows if r['symbol']==key.pine_symbol or target and r['pair']==target]
        rows=[r for r in rows if q.upper() in r['symbol'].upper() and (not profile or r['profile']==profile)
              and (watch!='1' or r['symbol'] in selected)]
        items=sorted((r for r in rows if r.get(sort) is not None),key=lambda r:r[sort],reverse=order=='desc')
        items.extend(r for r in rows if r.get(sort) is None)
        end=int(offset)+int(limit)
        return dict(total=len(rows),rows=items[int(offset):end],next=end if end<len(rows) else None,watch=config,health=health())
