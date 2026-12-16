"""Market HTTP routes submit work and read bounded views; no network in handlers."""

import re
from urllib.parse import parse_qs, urlsplit

from packages.marketdata.timeframes import capabilities


def query(handler,names):
    fields=parse_qs(urlsplit(handler.path).query,strict_parsing=True,keep_blank_values=True)
    if set(fields)-set(names) or any(len(v)!=1 for v in fields.values()):raise ValueError('Invalid market query parameters.')
    return {k:v[0] for k,v in fields.items()}


def center(name):
    from importlib import import_module
    if name not in ('data','instrument','partition','depth','exchange'):raise ValueError('Unknown market section.')
    return import_module('apps.openpine.'+name+'_center')


def get(handler,path):
    server=handler.server
    if match:=re.fullmatch(r'/api/market/([a-z]+)/([a-z]+)',path):
        if match[1] in ('data','instrument','partition','depth','exchange'):
            params=query(handler,('symbol','start','stop','as_of','channel','quantity','speed','limit','timeframe',
                                  'offset','after','q','profile','trading','name','page'))
            with server.jobs.limiter.slot('read'):
                handler.send(200,center(match[1]).get(server.history,match[2],params))
            return True
    if path=='/api/market/capabilities':value=capabilities()
    elif path=='/api/market/resolve':
        params=query(handler,('symbol','as_of'))
        value=server.history.scanner.resolve(params['symbol'],int(params['as_of']) if 'as_of' in params else None)
    elif path=='/api/market/scanner':
        with server.jobs.limiter.slot('read'):
            value=server.history.scanner.view(**query(handler,('q','profile','sort','order','limit','watch','resolve','offset','threshold')))
    elif path=='/api/market/providers':
        value=server.history.capabilities()
    elif path=='/api/market/streams':
        value=server.history.events_live.status()
    elif path=='/api/market/events':
        from packages.contracts.market import InstrumentKey
        params=query(handler,('symbol','channel','start','stop','limit','as_of','format'))
        with server.jobs.limiter.slot('read'):
            value=server.history.event_store().read(InstrumentKey.from_pine(params['symbol']),params['channel'],
                int(params['start']),int(params['stop']),int(params.get('limit',1000)),
                as_of=int(params['as_of']) if 'as_of' in params else 2**63-1)
        if params.get('format')=='event':
            from packages.contracts.venue import event
            value=[event(InstrumentKey.from_pine(params['symbol']),params['channel'],row) for row in value]
    elif path=='/api/market/storage':
        from apps.openpine.market_overview import overview
        params=query(handler,('start','limit'))
        value=overview(server.jobs,server.live,start=int(params.get('start','0')),limit=int(params.get('limit','50')))
    elif path=='/api/market/storage/segments':
        from apps.openpine.market_maintenance import MarketMaintenance
        value=MarketMaintenance(server.jobs,live=server.live).segments()
    elif path=='/api/market/instruments':
        params=query(handler,('q','limit','as_of'))
        value={'instruments':server.history.repository.search_instruments(params.get('q',''),int(params.get('limit','100')),
            as_of=int(params['as_of']) if 'as_of' in params else None)}
    elif path=='/api/market/versions':
        from packages.contracts.market import InstrumentKey
        params=query(handler,('symbol','limit'))
        value=server.history.repository.versions(InstrumentKey.from_pine(params['symbol']),int(params.get('limit',100)))
    elif path=='/api/market/history':value=server.history.repository.tasks()
    elif match:=re.fullmatch(r'/api/market/history/([0-9a-f]{32})',path):value=server.history.status(match[1])
    elif path=='/api/market/live':
        value=[{'session_id':s['session_id'],'feed_id':s['feed_id'],'desired':s['desired'],'status':s['status'],
            'created_at':s['created_at']} for s in server.live.repository.sessions()]
    elif match:=re.fullmatch(r'/api/market/live/([0-9a-f]{32})(/(chart|ledger|journal))?',path):
        if match[3]:
            params=query(handler,('start','limit'));start=int(params.get('start','0'));limit=int(params.get('limit','1000'))
            if match[3]=='journal':
                if not 0<=start or not 1<=limit<=1000:raise ValueError('Journal requires a nonnegative start and limit 1..1000.')
                state=server.live.repository.session(match[1])
                with server.jobs.limiter.slot('read'):
                    records=list(server.live.repository.records(state['feed_id'],start,limit))
                value={'records':records,'next':start+len(records),'total':server.live.repository.state(state['feed_id'])['accepted']}
            else:value=server.live.view(match[1],match[3],start,limit)
        else:value=server.live.status(match[1])
    else:return False
    handler.send(200,value);return True


def post(handler,path,payload):
    server=handler.server
    if match:=re.fullmatch(r'/api/market/(data|instrument|partition|depth|exchange)/([a-z]+)',path):
        if type(payload)!=dict:raise ValueError('Expected an object.')
        if match[1]=='data' and match[2] in ('audit','compare','derive','seconds'):
            with server.jobs.limiter.slot('prepare'):
                value=center(match[1]).post(server.history,match[2],payload)
        else:value=center(match[1]).post(server.history,match[2],payload)
        status=200
    elif path.startswith('/api/market/scanner/'):
        import time
        scanner=server.history.scanner
        if type(payload)!=dict:raise ValueError('Expected scanner settings.')
        if path.endswith('/refresh') and set(payload)=={'profiles'}:
            value=scanner.refresh(payload['profiles']);status=202
        elif path.endswith('/watch') and 'symbols' in payload and set(payload)<={'symbols','interval','bars','timeframe'}:
            value=scanner.configure(**payload);status=200
        elif path.endswith('/sync') and set(payload)=={'symbols','timeframe','bars'}:
            value=scanner.sync(**payload,now=time.time_ns()//1000000);status=202
        else:raise ValueError('Invalid scanner action.')
    elif path.startswith('/api/market/maintenance/'):
        from apps.openpine.market_maintenance import MarketMaintenance
        maintenance=MarketMaintenance(server.jobs,live=server.live)
        if path=='/api/market/maintenance/rotate':
            if payload!={}:raise ValueError('Rotation takes no fields.')
            value=maintenance.rotate()
        elif path in ('/api/market/maintenance/preview','/api/market/maintenance/apply'):
            names={'before_ms','grace_seconds'}|({'preview_id'} if path.endswith('/apply') else set())
            if type(payload) is not dict or payload.keys()!=names:raise ValueError('Invalid reviewed maintenance fields.')
            value=maintenance.apply(payload['before_ms'],payload['preview_id'],grace_seconds=payload['grace_seconds']) if path.endswith('/apply') else maintenance.preview(**payload)
        else:return False
        status=200
    elif path=='/api/market/streams':
        from packages.contracts.market import InstrumentKey
        if type(payload) is not dict or not {'symbol','channel'}<=payload.keys()<={'symbol','channel','persistent'}:raise ValueError('Expected symbol and channel.')
        value=server.history.events_live.subscribe(InstrumentKey.from_pine(payload['symbol']),payload['channel'],persistent=payload.get('persistent',False))
        status=202
    elif match:=re.fullmatch(r'/api/market/streams/([0-9a-f]{32})/stop',path):
        if payload!={}:raise ValueError('Unexpected fields.')
        value=server.history.events_live.unsubscribe(match[1]);status=200
    elif match:=re.fullmatch(r'/api/market/events/([a-z]+)',path):
        from apps.openpine.venue_tools import offline
        with server.jobs.limiter.slot('prepare'):
            value=offline(server.history,match[1],payload)
        status=200
    elif path=='/api/market/history/batch':value=server.history.batch(payload);status=202
    elif path=='/api/market/history':value=server.history.submit(payload);status=202
    elif path=='/api/market/events':
        if type(payload) is not dict or set(payload)!={'instrument','channel'}:raise ValueError('Expected instrument and channel.')
        value=server.history.events(payload['instrument'],payload['channel']);status=202
    elif path=='/api/market/catalog/refresh':
        if type(payload) is not dict or set(payload)-{'instrument'}:raise ValueError('Expected optional instrument.')
        value=server.history.refresh_catalog(payload.get('instrument'));status=202
    elif match:=re.fullmatch(r'/api/market/history/([0-9a-f]{32})/(cancel|resume)',path):
        if payload!={}:raise ValueError('Acquisition actions take no fields.')
        value=getattr(server.history,match[2])(match[1]);status=200
    elif path=='/api/market/live':value=server.live.create(payload);status=202
    elif match:=re.fullmatch(r'/api/market/live/([0-9a-f]{32})/(stop|resume)',path):
        if payload!={}:raise ValueError('Live actions take no fields.')
        value=getattr(server.live,match[2])(match[1]);status=200
    else:return False
    handler.send(status,value);return True
