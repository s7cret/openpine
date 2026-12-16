"""One bounded acquisition coordinator shared by CLI and HTTP."""

import threading
import sys
import time
from dataclasses import asdict, replace
from contextlib import contextmanager

import apsw

from packages.contracts.market import HistoryRequest, InstrumentKey
from packages.contracts import Diagnostic,OpenPineError
from packages.contracts.marketdata import DataQuery
from packages.contracts.wire import digest
from packages.marketdata.catalog import InstrumentCatalog, normalize_exchange_info
from packages.marketdata.coverage import coverage_report
from packages.marketdata.history import BinanceHistory, metadata
from packages.marketdata.providers import input_snapshot, make_snapshot
from packages.marketdata.timeframes import check, floor_open, first_open
from packages.marketdata.transport import DEFAULT_TRANSPORT, RequestControl
from packages.storage.market import MarketRepository

DONE={'succeeded','empty','failed','cancelled'}


@contextmanager
def background_slot(limiter,kind,control):
    """Only admitted background workers may wait; HTTP remains fail-fast."""
    while True:
        control.check();reservation=limiter.slot(kind)
        try:reservation.__enter__();break
        except Exception as error:
            if getattr(getattr(error,'diagnostic',None),'code',None)!='COORDINATOR_BUSY':raise
            control.wait(.05)
    try:yield
    except BaseException:
        if not reservation.__exit__(*sys.exc_info()):raise
    else:reservation.__exit__(None,None,None)


class HistoryJobs:
    def __init__(self, manager, *, provider=None, start=True, checkpoint_rows=10000):
        self.manager,self.repository=manager,MarketRepository(manager.db)
        self.provider=provider or BinanceHistory()
        self.catalog=InstrumentCatalog(self.repository,self.provider.transport)
        self.checkpoint_rows=checkpoint_rows
        self.stopping,self.wake=threading.Event(),threading.Event()
        self.lock=threading.RLock();self.fatal=None
        from .event_hub import EventHub
        self.events_live=EventHub(self)
        from .scanner import Scanner
        self.scanner=Scanner(self)
        from .market_scheduler import Scheduler
        self.scheduler=Scheduler(self)
        self.repository.recover()
        self.thread=None
        self.option_catalog=None
        self.threads=[]
        if start:
            from packages.contracts.market import MARKETS
            self.thread=threading.Thread(target=self._schedule,name='openpine-market-timer',daemon=True)
            self.thread.start()
            for exchange in MARKETS:
                thread=threading.Thread(target=self._loop,args=(exchange,),name='openpine-history-'+exchange,daemon=True)
                self.threads.append(thread)
                thread.start()

    def resolve(self,key):
        if key.profile=='binance.spot':return self.provider
        from packages.marketdata.registry import adapter
        return adapter(key)

    def submit(self, payload):
        from packages.marketdata.registry import validate
        request=HistoryRequest.from_payload(payload);check(request.timeframe)
        validate(request.instrument,request.timeframe,request.source)
        # Bound work even when an exchange returns no bars over a huge range.
        if request.timeframe.isdigit() and (request.end_ms-request.start_ms)//(int(request.timeframe)*60000)>10000000:
            raise ValueError('Historical range exceeds ten million possible bars.')
        state=self.repository.submit(request.payload());self.wake.set();return state

    def batch(self,payload):
        if type(payload) is not list or not 1<=len(payload)<=32:
            raise ValueError('Submit 1..32 history requests.')
        # One transaction admits all requests or rolls back all new tasks.
        with self.manager.db.transaction():
            return [self.submit(item) for item in payload]

    def submit_file(self, snapshot, query):
        from packages.marketdata.providers import snapshot_payload, validate_query
        validate_query(query)
        state=self.repository.submit({'schema_version':'openpine.file-acquisition.1',
            'input_ref':self.manager.objects.put(snapshot_payload(snapshot)),'query':asdict(query)})
        self.wake.set();return state

    def events(self,instrument,channel):
        from packages.contracts.market import InstrumentKey
        from packages.marketdata.registry import channels
        key=InstrumentKey.from_payload(instrument)
        if key.price_kind!='trade' or channel not in channels(key.exchange,key.market):
            raise ValueError('Unsupported event channel.')
        state=self.repository.submit({'schema_version':'openpine.venue-events.1','instrument':instrument,'channel':channel})
        self.wake.set()
        return state

    def event_store(self):
        from packages.storage.venue_events import EventStore
        return EventStore(self.manager.market.root)

    def refresh_catalog(self, instrument=None):
        if instrument is not None:
            from packages.contracts.market import InstrumentKey
            key=InstrumentKey.from_payload(instrument)
            if key.profile!='binance.spot':
                state=self.repository.submit({'schema_version':'openpine.venue-catalog.1','instrument':instrument})
                self.wake.set();return state
        state=self.repository.submit({'schema_version':'openpine.catalog-acquisition.1'})
        self.wake.set();return state

    def status(self, identifier):
        if self.fatal: raise OpenPineError(Diagnostic('INPUT_UNAVAILABLE','STORAGE_UNAVAILABLE','Acquisition storage stopped: '+self.fatal))
        return self.repository.task(identifier)

    def cancel(self, identifier):
        with self.lock:
            state=self.status(identifier)
            if state['status'] not in DONE:
                self.repository.save_task({**state,'cancel_requested':True,
                    'status':'cancelled' if state['status']=='queued' else state['status']})
        self.wake.set();return self.status(identifier)

    def resume(self, identifier):
        with self.lock:
            state=self.status(identifier)
            if state['status'] not in ('failed','cancelled','interrupted'): raise ValueError('Task is not resumable.')
            self.repository.save_task({**state,'status':'queued','cancel_requested':False,'error':None},reset_cancel=True)
        self.wake.set();return self.status(identifier)

    def wait(self, identifier, timeout=3600):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            state=self.status(identifier)
            if state['status'] in DONE: return state
            time.sleep(.05)
        raise TimeoutError('Timed out waiting for acquisition; task remains available by its identifier.')

    def _control(self, identifier):
        return RequestControl(cancelled=lambda:self.stopping.is_set() or self.repository.task(identifier)['cancel_requested'],timeout=3600)

    def process(self, identifier):
        state=self.repository.task(identifier)
        if state['status']!='queued': return state
        state={**state,'status':'running','error':None,'waiting':None,'attempts':state['attempts']+1}
        self.repository.save_task(state)
        control=self._control(identifier)
        try:
            payload=self.repository.request(identifier)
            if payload['schema_version']=='openpine.catalog-acquisition.1':
                control.check()
                result=self.catalog.refresh(control)
                state={**state,'status':'succeeded','catalog':result}
            elif payload['schema_version']=='openpine.quotes.1':
                from packages.marketdata.quotes import collect
                batch=collect(InstrumentKey.from_payload(payload['instrument']),control)
                state={**state,'status':'succeeded','quotes':len(batch['rows']),'partial':batch.get('partial',False)}
            elif payload['schema_version']=='openpine.venue-events.1':
                from packages.marketdata.registry import adapter
                key=InstrumentKey.from_payload(payload['instrument'])
                rows=adapter(key).events(payload['channel'],control)
                control.check()
                with background_slot(self.manager.limiter,'prepare',control):
                    receipt=self.event_store().save(key,payload['channel'],rows,time.time_ns()//1000000)
                state={**state,'status':'succeeded','events':receipt}
            elif payload['schema_version']=='openpine.venue-catalog.1':
                key=InstrumentKey.from_payload(payload['instrument'])
                if key.profile=='deribit.option':
                    # This venue has one acquisition worker. Retain currency partitions
                    # for a bounded retry without publishing a partial option chain.
                    if self.option_catalog is None:self.option_catalog=self.resolve(key)
                    self.option_catalog.progress=self.repository
                    rows=list(self.option_catalog.discover(control))
                else:rows=list(self.resolve(key).discover(control))
                if not rows or any((r.instrument.exchange,r.instrument.market)!=(key.exchange,key.market) for r in rows):
                    raise ValueError('Unexpected catalogue scope.')
                control.check()
                self.repository.replace_instruments(rows,key.exchange+'/'+key.market+'/')
                state={**state,'status':'succeeded','catalog':{'instruments':len(rows)}}
            elif payload['schema_version']=='openpine.file-acquisition.1':
                state=self._file(state,payload,control)
            else:
                options=payload.pop('sync',None)
                state=self._history(state,HistoryRequest.from_payload(payload),control,options)
            control.check()
            with self.manager.db.transaction():
                if self.repository.task(identifier)['cancel_requested']: raise InterruptedError('Acquisition cancelled.')
                self.repository.save_task(state)
                if payload['schema_version']=='openpine.catalog-acquisition.1' and state['status']=='succeeded':
                    self.evidence(asdict(InstrumentKey('binance','spot','BTCUSDT')),'catalog',identifier)
                if state['status']=='succeeded' and 'instrument' in payload:
                    if 'quotes' in state:
                        self.scanner.save('quotes:'+batch['profile'],dict(batch,task_id=identifier))
                        self.evidence(payload['instrument'],'quotes.sample' if batch.get('partial') else 'quotes',identifier)
                    elif 'channel' in payload and rows:
                        if payload['channel'] in ('expiry','bond_terms'):
                            from .instrument_center import observe_terms
                            observe_terms(self,key,payload['channel'],rows,identifier)
                        self.evidence(payload['instrument'],'rest.'+payload['channel'],identifier)
                    elif 'timeframe' in payload and state['coverage']['confirmed_complete']:
                        self.evidence(payload['instrument'],'history.'+payload['source']+'.'+payload['timeframe'],identifier)
                    elif 'catalog' in state:
                        self.evidence(payload['instrument'],'catalog',identifier)
        except InterruptedError as error:
            current=self.repository.task(identifier)
            self.repository.save_task({**current,'status':'interrupted' if self.stopping.is_set() else 'cancelled','error':str(error)})
        except apsw.Error:
            raise
        except Exception as error:
            current=self.repository.task(identifier)
            if getattr(getattr(error,'diagnostic',None),'code',None)=='COORDINATOR_BUSY':
                self.repository.save_task({**current,'status':'queued','error':None,'waiting':error.admission,'retry_at':time.time()+1})
            else:
                self.repository.save_task({**current,'status':'failed','error':str(error)})
                if 'payload' in locals():
                    from .instrument_center import failure
                    failure(self,payload,error,identifier)
        return self.repository.task(identifier)

    def evidence(self,instrument,channel,identifier):
        from packages.contracts.wire import canonical
        key=InstrumentKey.from_payload(instrument)
        from packages.marketdata.registry import manifest
        name='market:evidence:'+key.profile+':'+channel
        self.manager.db.execute('INSERT OR REPLACE INTO settings(name,value) VALUES(?,?)',
            (name,canonical(dict(manifest_sha256=manifest(key.exchange,key.market)['manifest_sha256'],symbol=key.pine_symbol,profile=key.profile,channel=channel,task_id=identifier,
                                 observed_at=time.time_ns()//1000000))))

    def capabilities(self):
        from packages.marketdata.registry import matrix
        from packages.contracts.wire import loads
        observed=[loads(v) for v, in self.manager.db.execute(
            "SELECT value FROM settings WHERE name GLOB 'market:evidence:*' ORDER BY name")]
        profiles=matrix()
        feeds=self.events_live.status()
        for row in profiles:
            profile=row['exchange']+'.'+row['market']
            row['observations']=[o for o in observed if o['profile'].split('.')[:2]==profile.split('.')]
            evidence={o['channel']:o for o in row['observations'] if o.get('manifest_sha256')==row['manifest_sha256']}
            for feed in feeds:
                key=InstrumentKey.from_pine(feed['symbol'])
                if key.profile==profile and feed['written']>feed['gaps']:
                    evidence['ws.'+feed['channel']]=dict(symbol=key.pine_symbol,written=feed['written'])
            row['coverage']={name:dict(status='OBSERVED',evidence=o) for name,o in evidence.items()}
            row['quote_scope']='BTC' if row['exchange']=='deribit' or row['exchange'] in ('okx','bybit') and row['market']=='option' else 'market'
            for name in ('catalog','quotes',*('history.rest.'+tf for tf in row['timeframes'])):
                row['coverage'].setdefault(name,dict(status='UNVERIFIED',evidence=None))
            for transport,items in [('ws',row['streams']),('rest',row['events']+row['restricted'])]:
                for item in items:
                    name=transport+'.'+item
                    state='RESTRICTED' if item in row['restricted'] else 'UNVERIFIED'
                    if name in evidence:state='OBSERVED'
                    row['coverage'][name]=dict(status=state,evidence=evidence.get(name))
        return profiles

    def _file(self, state, payload, control):
        query=DataQuery(**payload['query']);snapshot=input_snapshot(self.manager.objects.get(payload['input_ref'],max_bytes=16*1024*1024))
        if (snapshot.data.symbol,snapshot.data.timeframe)!=(query.symbol,query.timeframe): raise ValueError('File identity differs from query.')
        rows=tuple(b for b in snapshot.data.bars if query.start_ms<=b.time<query.end_ms)
        if not rows: return {**state,'status':'empty'}
        snapshot=make_snapshot(replace(snapshot.data,bars=rows),{'provider':'file.2','source_ref':payload['input_ref'],'query':asdict(query)})
        control.check()
        with background_slot(self.manager.limiter,'prepare',control):
            identifier=self.manager.market.save(snapshot)
        return {**state,'status':'succeeded','bars':len(rows),'snapshot_id':identifier,'cursor':query.end_ms}

    def _history(self, state, request, control, options=None):
        rest=self.resolve(request.instrument)
        provider=rest
        if request.source!='rest':
            from packages.marketdata.archive import ArchiveHistory, AutoHistory
            provider=(ArchiveHistory if request.source=='archive' else AutoHistory)(rest)
        query=DataQuery(request.instrument.pine_symbol,request.timeframe,request.start_ms,request.end_ms)
        namespace=request.instrument.profile+'.'+request.source+'.1'
        legacy=request.instrument.profile=='binance.spot'
        if state['as_of'] is None:
            as_of=rest.server_time(control)
            if request.end_ms>as_of: raise ValueError('Historical range extends beyond exchange time.')
            meta=self.repository.instrument(request.instrument)
            if not legacy and meta is None:
                meta=rest.metadata(control)
                if meta.instrument!=request.instrument: raise ValueError('Unexpected provider instrument.')
                self.repository.upsert_instrument(meta)
            if meta is None:
                rows=normalize_exchange_info(self.provider.transport('/api/v3/exchangeInfo',{'symbol':request.instrument.symbol,'showPermissionSets':'false'},control=control),as_of)
                if len(rows)!=1 or rows[0].instrument!=request.instrument: raise ValueError('Exchange returned a different instrument.')
                self.repository.upsert_instrument(rows[0]);meta=rows[0]
            first=meta.first_available_ms
            if legacy and first is None:
                first=self.provider.first_available(request.instrument,as_of,control)
                if first is not None:self.repository.first_available(request.instrument,first)
            end=min(request.end_ms,floor_open(as_of,request.timeframe))
            ranges=([(request.start_ms,end)] if request.refresh else self.manager.market.missing(namespace,DataQuery(query.symbol,query.timeframe,query.start_ms,end))) if end>request.start_ms else []
            if options and end>request.start_ms:
                from .market_scheduler import recheck
                ranges=recheck(self.manager.market,namespace,DataQuery(query.symbol,query.timeframe,query.start_ms,end),
                               request,end,options)
            from packages.contracts.environment import spot_instrument
            state={**state,'instrument_environment':spot_instrument(meta) if request.instrument.market=='spot' else None,'trading_rules':{'schema_version':'openpine.trading-rules.1','tick_size':meta.tick_size,'quantity_step':meta.quantity_step,'minimum_quantity':None,'minimum_notional':None},'as_of':as_of,'first_available_ms':first,'ranges':ranges,'range_index':0,
                'cursor':ranges[0][0] if ranges else end}
            if not legacy:state['instrument_metadata']=meta.payload()
            if request.instrument.exchange=='moex':
                state['schedule']=rest.schedule(request,control)
            self.repository.save_task(state)
        for index in range(state['range_index'],len(state['ranges'])):
            start,stop=state['ranges'][index]
            cursor=max(start,state['cursor'])
            first=state['first_available_ms']
            if first is not None:
                before=min(stop,floor_open(first,request.timeframe))
                if cursor<before:
                    state={**state,'cursor':before,'range_index':index}
                    self.repository.commit_page(state,self.manager.market,namespace,query,cursor,before,None)
                    cursor=before
            pending=[];hashes=[];batch_start=cursor;batch_stop=cursor;pages=0
            def commit():
                nonlocal state,pending,hashes,batch_start,batch_stop,pages
                control.check()
                with background_slot(self.manager.limiter,'prepare',control):
                    snapshot_id=self.manager.market.ingest(metadata(request),pending,
                        {'provider':namespace,'request':request.payload(),'server_time_ms':state['as_of'],
                         'page_sha256':hashes,'range':'[start,end)','confirmed':True}) if pending else None
                state={**state,'cursor':batch_stop,'range_index':index,'pages':state['pages']+pages,'bars':state['bars']+len(pending)}
                if state['bars']>10000000: raise ValueError('Acquisition exceeds ten million bars.')
                self.repository.commit_page(state,self.manager.market,namespace,query,batch_start,batch_stop,snapshot_id)
                pending=[];hashes=[];pages=0;batch_start=batch_stop
            for page in provider.pages(request,start=cursor,stop=stop,as_of=state['as_of'],control=control):
                pending.extend(page.bars);hashes.append(page.sha256);pages+=1;batch_stop=page.stop_ms
                if len(pending)>=self.checkpoint_rows or pages>=100: commit()
            if pages: commit()
            state={**state,'range_index':index+1,'cursor':state['ranges'][index+1][0] if index+1<len(state['ranges']) else stop}
            self.repository.save_task(state)
        control.check()
        with background_slot(self.manager.limiter,'prepare',control):
            try: snapshot_id=self.manager.market.select(query,namespace=namespace)
            except ValueError as error:
                if getattr(getattr(error,'diagnostic',None),'code',None)!='DATA_EMPTY': raise
                snapshot_id=None
            if snapshot_id and state.get('instrument_environment') is not None:snapshot_id=self.manager.market.with_environment(snapshot_id,state['instrument_environment'],state.get('trading_rules'))
            if snapshot_id and not legacy:
                snapshot_id=self.manager.market.with_market_profile(snapshot_id,state['instrument_metadata'],
                    state['trading_rules'],state.get('schedule'))
            rows=self.manager.market.source(snapshot_id).rows() if snapshot_id else ()
            report=coverage_report(query,rows,as_of=state['as_of'],first_available=state['first_available_ms'],
                unfetched=self.manager.market.missing(namespace,query),market_schedule=state.get("schedule"))
        state={**state,'snapshot_id':snapshot_id,'coverage':report,'status':'succeeded' if snapshot_id else 'empty'}
        if snapshot_id and options:
            from .data_center import assess
            check_result=assess(self,snapshot_id)
            state['quality']={k:check_result[k] for k in ('score','counts','status')}
            if check_result['counts']:
                from packages.contracts.calendar import next_open
                state['suspect']=[[x['time_ms'],next_open(x['time_ms'],query.timeframe)]
                                  for x in check_result['examples'] if set(x['flags'])-{'gap'}][:32]
        if snapshot_id and report['confirmed_complete']:
            from .data_center import follow
            derived=follow(self,request,snapshot_id,control)
            if derived:state['derived']=derived
        if request.gap_policy=='fail' and not report['confirmed_complete']:
            # Keep the diagnostic report, but never publish a partial range as success.
            state={**state,'status':'failed','error':'Confirmed candle coverage is incomplete.'}
        return state

    def _schedule(self):
        while not self.stopping.wait(.5):
            try:
                self.scheduler.tick()
                self.scanner.tick()
            except Exception as error:
                self.fatal=str(error)
                return

    def _loop(self,exchange='binance'):
        # Serialize overlapping refreshes within one exchange, allow independent venues to progress.
        while not self.stopping.is_set():
            try:
                ready=self.manager.db.execute(
                    "SELECT task_id FROM data_tasks WHERE status='queued' "
                    "AND coalesce(json_extract(CAST(request AS TEXT),'$.instrument.exchange'),'binance')=? "
                    "AND coalesce(json_extract(CAST(state AS TEXT),'$.retry_at'),0)<=? ORDER BY created_at LIMIT 1",
                    (exchange,time.time()))
                if ready:self.process(ready[0][0])
                else:self.wake.wait(.25);self.wake.clear()
            except Exception as error:
                self.fatal=str(error);return

    def close(self):
        self.stopping.set();self.wake.set()
        self.events_live.close()
        from . import partition_center
        partition_center.close(self)
        for thread in self.threads+([self.thread] if self.thread else []):
            thread.join(timeout=35)
            if thread.is_alive(): raise RuntimeError('Acquisition thread did not stop within its network bound.')

    def __enter__(self):return self
    def __exit__(self,*args):self.close()
