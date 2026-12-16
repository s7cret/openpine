"""One local control plane over immutable snapshots, schedules and the job coordinator."""
from dataclasses import asdict
import time

from packages.contracts.calendar import next_open,timeframe
from packages.contracts.market import HistoryRequest,InstrumentKey
from packages.contracts.marketdata import DataQuery
from packages.contracts.wire import digest,loads
from packages.marketdata.coverage import coverage_report
from packages.marketdata.quality import audit,compare
from packages.marketdata.resample import build
from packages.marketdata.registry import frames


def assess(history,ref,**options):
    source=history.manager.market.source(ref)
    meta=source.manifest['provenance']
    derived=meta.get('provider')=='openpine.resample.1'
    if meta.get('provider')=='openpine.seconds.1':
        raise ValueError('Second buckets are for tape inspection only.')
    row=audit(source.rows(),source.identity.timeframe,schedule=meta.get('market_schedule'),
              derived=derived and (meta.get('session') or meta.get('zone')!='UTC'),**options)
    if 'query' in meta and isinstance(meta['query'],dict) and {'start_ms','end_ms'}<=meta['query'].keys():
        q=meta['query']
        if not meta.get('market_schedule'):
            from packages.contracts.calendar import floor_open
            from packages.marketdata.coverage import count_slots
            tf=source.identity.timeframe
            first=floor_open(q['start_ms'],tf)
            if first<q['start_ms']:first=next_open(first,tf)
            end=floor_open(q['end_ms'],tf)
            extra=max(0,count_slots(first,source.identity.first_ms,tf))+max(0,count_slots(next_open(source.identity.last_ms,tf),end,tf))
            if extra:
                row['counts']['edge_gap']=extra
                row['missing']+=extra
                row['score']=round(100*max(0,row['rows']-row['affected'])/(row['rows']+row['missing']),4)
    if derived and meta.get('allow_partial'):
        row['counts']['partial_allowed']=1
    if meta.get('coverage')=='observed_only':
        row['counts']['observed_only']=1
    row.update(snapshot_id=ref,symbol=source.identity.symbol,timeframe=source.identity.timeframe,
               status='quarantined' if row['counts'] else 'passed',options=options)
    history.scheduler.put('quality:'+ref,row)
    return row


def transform(history,body):
    market=history.manager.market
    source=market.source(body['snapshot_id'])
    meta=source.manifest['provenance']
    target=timeframe(body['target'])
    mode=body.get('mode','auto')
    if mode not in ('auto','native','derived'):raise ValueError('Invalid candle origin.')
    native=None
    ident=source.identity
    if body.get('follow') and 'schedule' in body:raise ValueError('An explicit finite calendar cannot follow future data.')
    if mode!='derived' or body.get('compare'):
        key=InstrumentKey.from_pine(ident.symbol)
        if target in frames(key.exchange,key.market):
            query=DataQuery(ident.symbol,target,ident.first_ms,next_open(ident.last_ms,ident.timeframe))
            namespace=key.profile+'.rest.1'
            if not market.missing(namespace,query):
                try:native=market.select(query,namespace=namespace)
                except ValueError as exc:
                    if getattr(getattr(exc,'diagnostic',None),'code',None)!='DATA_EMPTY':raise
        if mode=='native' and not native:raise ValueError('Acquire native candles for the full selected window first.')
    if body.get('compare') and not native:raise ValueError('Acquire matching native candles before comparison.')
    if native and (mode=='native' or mode=='auto' and not body.get('compare')):
        return dict(snapshot_id=native,origin='native')
    zone=body.get('zone','UTC')
    partial=body.get('allow_partial',False)
    schedule=body.get('schedule',meta.get('market_schedule'))
    provenance=dict(provider='openpine.resample.1',parent=body['snapshot_id'],parent_sha256=ident.sha256,
                    zone=zone,session=schedule is not None,allow_partial=partial,schedule_sha256=digest(schedule))
    metadata=dict(symbol=ident.symbol,timeframe=target,context_id='derived.'+target+'.'+digest(provenance),
                  bar_schema='openpine.historical-bars.2')
    ref=market.ingest(metadata,build(source,target,zone,schedule,allow_partial=partial),provenance)
    result=dict(snapshot_id=ref,origin='derived',parent=body['snapshot_id'])
    if native:
        result.update(native=native,comparison=compare(market.source(ref).rows(),market.source(native).rows()))
    if body.get('follow'):

        rule=dict(symbol=ident.symbol,lower=ident.timeframe,target=target,zone=zone,allow_partial=partial)
        history.scheduler.put('resample:'+digest(rule),dict(rule,latest=ref,parent=body['snapshot_id']))
    return result


def follow(history,request,snapshot_id,control):
    changes=[]
    for name,value in history.manager.db.execute("SELECT name,value FROM settings WHERE name GLOB 'resample:*'"):
        rule=loads(value)
        if (rule['symbol'],rule['lower'])!=(request.instrument.pine_symbol,request.timeframe):continue
        parent=history.manager.market.source(rule['parent']).identity
        current=history.manager.market.source(snapshot_id).identity
        if request.end_ms<=parent.first_ms or request.start_ms>parent.last_ms or parent.sha256==current.sha256:continue
        control.check()
        try:
            previous=history.manager.market.manifest(rule['parent'])['provenance']
            namespace=request.instrument.profile+'.'+request.source+'.1'
            if previous.get('provider')!=namespace:continue
            query=DataQuery(parent.symbol,parent.timeframe,parent.first_ms,next_open(parent.last_ms,parent.timeframe))
            if history.manager.market.missing(namespace,query):continue
            ref=history.manager.market.select(query,namespace=namespace)
            if previous.get('market_schedule'):
                ref=history.manager.market.with_market_profile(ref,previous['instrument_metadata'],
                    previous['trading_rules'],previous['market_schedule'])
            if history.manager.market.source(ref).identity.sha256==parent.sha256:continue
            result=transform(history,dict(rule,snapshot_id=ref,mode='derived'))
            rule.update(parent=ref,latest=result['snapshot_id'],error=None)
        except ValueError as exc:rule['error']=str(exc)
        history.scheduler.put(name,rule)
        changes.append(rule)
    return changes


def coverage(history,params):
    key=InstrumentKey.from_pine(params['symbol'])
    tf=timeframe(params['timeframe'])
    query=DataQuery(key.pine_symbol,tf,int(params['start']),int(params['stop']))
    market=history.manager.market
    namespace=key.profile+'.rest.1'
    missing=market.missing(namespace,query)
    try:ref=market.select(query,namespace=namespace)
    except ValueError as exc:
        if getattr(getattr(exc,'diagnostic',None),'code',None)!='DATA_EMPTY':raise
        ref=None
    source=market.source(ref) if ref else None
    schedule=None
    if key.exchange=='moex':
        for task in history.repository.tasks(limit=200):
            if task.get('schedule') and task.get('snapshot_id'):
                payload=history.repository.request(task['task_id'])
                if (payload.get('instrument'),payload.get('timeframe'),payload.get('start_ms'),payload.get('end_ms'))==(
                        asdict(key),tf,query.start_ms,query.end_ms):
                    schedule=task['schedule']
                    break
        if schedule is None:raise ValueError('Fetch this MOEX range to obtain its trading calendar.')
    report=coverage_report(query,source.rows() if source else (),as_of=time.time_ns()//1000000,
                           unfetched=missing,market_schedule=schedule)
    return dict(report,snapshot_id=ref,symbol=query.symbol,timeframe=tf)


def get(history,action,params):
    if action=='maintenance':return history.scheduler.read('maintenance:periodic') or {}
    if action=='schedules':return history.scheduler.list()
    if action=='members':
        from .market_scheduler import identifier
        name=identifier(params['name'])
        return history.scheduler.read('schedule:members:'+name+':'+str(int(params.get('page',0)))) or []
    if action=='coverage':return coverage(history,params)
    if action in ('quality','derived'):
        pattern='quality:*' if action=='quality' else 'resample:*'
        return [loads(v) for v, in history.manager.db.execute(
            'SELECT value FROM settings WHERE name GLOB ? ORDER BY rowid DESC LIMIT 100',(pattern,))]
    if action=='log':
        result=[]
        for task in history.repository.tasks(limit=100):
            request=history.repository.request(task['task_id'])
            result.append(dict(task_id=task['task_id'],status=task['status'],error=task['error'],attempts=task['attempts'],
                               symbol=InstrumentKey.from_payload(request['instrument']).pine_symbol if request.get('instrument') else None,
                               timeframe=request.get('timeframe'),snapshot_id=task['snapshot_id']))
        return result
    raise ValueError('Unknown market operation.')


def post(history,action,body):
    if action=='maintenance':
        if (body.get('operation') not in ('verify','compact') or type(body.get('interval'))!=int
                or body['interval']!=0 and not 300<=body['interval']<=604800):
            raise ValueError('Use verify or compact every 300..604800 seconds, or zero to stop.')
        state=dict(operation=body['operation'],interval=body['interval'],due=0)
        history.scheduler.put('maintenance:periodic',state)
        return state
    if action=='schedule':return history.scheduler.configure(body)
    if action in ('pause','resume','run','delete'):return history.scheduler.change(body['name'],action)
    if action=='derive':return transform(history,body)
    if action=='seconds':
        from .venue_tools import window
        from packages.marketdata.tape import aggregate
        from packages.contracts.model import HistoricalBar
        tf=body['timeframe']
        if tf not in ('1S','5S','10S','15S','30S','45S'):raise ValueError('Select a supported second interval.')
        key=InstrumentKey.from_pine(body['symbol'])
        if key.price_kind!='trade':raise ValueError('Expected trades.')
        rows=window(history.event_store(),key,'trades',body)
        bars,_,duplicates=aggregate(rows,tf,start=body['start'],stop=body['stop'],as_of=body['as_of'])
        if not bars:raise ValueError('No closed second candles.')
        metadata=dict(context_id=key.profile+'.seconds.'+tf,symbol=key.pine_symbol,timeframe=tf,
                      bar_schema='openpine.historical-bars.2')
        ref=history.manager.market.ingest(metadata,(HistoricalBar(**{k:r[k] for k in ('time','open','close','high','low','volume')})
            for r in bars),dict(provider='openpine.seconds.1',events_sha256=digest(rows),coverage='observed_only',
                                start_ms=body['start'],end_ms=body['stop'],as_of=body['as_of']))
        history.event_store().protect(key,'trades',ref,body['start'],body['stop'])
        return dict(snapshot_id=ref,count=len(bars),duplicates=duplicates,preview=bars[:50])
    if action=='audit':
        return assess(history,body['snapshot_id'],**{k:body[k] for k in ('price_jump','volume_multiple','as_of') if k in body})
    if action=='compare':
        if 'tolerance' in body and type(body['tolerance']) not in (int,float):raise ValueError('Invalid tolerance.')
        market=history.manager.market
        left,right=(market.source(body[name]) for name in ('left','right'))
        if left.identity.timeframe!=right.identity.timeframe:raise ValueError('Expected matching timeframes.')
        return compare(left.rows(),right.rows(),body.get('tolerance',1e-8))
    if action=='repair':
        key=InstrumentKey.from_pine(body['symbol'])
        tf=timeframe(body['timeframe'])
        start,stop=body['start'],body['stop']
        return history.submit(HistoryRequest(key,tf,start,stop,refresh=True).payload())
    if action=='backtest':
        policy=body.get('policy','strict')
        if policy not in ('strict','warn','permissive'):raise ValueError('Unknown quality policy.')
        request=body['request']
        if type(request)!=dict or request.get('schema_version')!='openpine.job-request.2':raise ValueError('Expected a frozen job request.')
        with history.manager.limiter.slot('prepare'):
            quality=assess(history,request['snapshot_id'])
        if policy=='strict' and quality['counts']:raise ValueError('Quality quarantine: '+str(quality['counts']))
        job=history.manager.submit(request)
        receipt=dict(policy=policy,snapshot_id=request['snapshot_id'],quality_sha256=digest(quality))
        history.scheduler.put('admission:'+job['job_id'],receipt)
        return dict(job,**dict(admission=receipt,warnings=quality['counts'] if policy=='warn' else {}))
    raise ValueError('Unknown market action.')
