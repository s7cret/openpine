"""Terminal market search. Network work is delegated to the acquisition coordinator."""
from dataclasses import asdict
from functools import lru_cache
import time

from apps.ui.market_routes import query
from packages.contracts.calendar import floor_open, next_open, shift_open
from packages.contracts.market import HistoryRequest, InstrumentKey, MARKETS
from packages.contracts.marketdata import DataQuery
from packages.contracts.wire import loads
from packages.marketdata.coverage import count_slots, coverage_report
from packages.marketdata.registry import frames, module, validate
from packages.marketdata.timeframes import check

ROUTE = '/api/studio/instruments'
DAY = 86400000
MARKET = dict(spot='Спот', futures='Фьючерсы', perpetual='Бессрочные', linear='Линейные',
              inverse='Обратные', usdm='USDⓈ-M', coinm='COIN-M', swap='Свопы',
              option='Опционы', options='Опционы', equities='Акции', bonds='Облигации',
              fx='Валюта', index='Индексы')


@lru_cache(maxsize=1)
def profiles():
    return [dict(exchange=e, market=m, label=MARKET[m], timeframes=list(frames(e, m)))
            for e, markets in MARKETS.items() for m in markets]


def bounds(tf, days, now):
    check(tf)
    if type(days) is not int or days not in (1, 7, 30, 90, 365):
        raise ValueError('Invalid candle horizon.')
    end = floor_open(now, tf)
    return floor_open(end-days*DAY, tf), end


def classes(key):
    if key.exchange == 'moex':
        return [MARKET[key.market]]
    result = ['Криптовалюты']
    if key.market in ('option', 'options'):
        result.append('Опционы')
    elif key.market != 'spot':
        result.append('Фьючерсы')
    return result


def cache_rows(history, tf, start, end, *, key=None, source='rest'):
    """Count only rows owned by the latest revision, including empty corrections."""
    narrow = key is not None
    rows = history.manager.db.execute(
        'SELECT symbol,namespace,start_ms,end_ms,snapshot_id FROM coverage '
        'WHERE timeframe=? AND end_ms>? AND start_ms<? '+
        ('AND symbol=? ' if narrow else '')+'ORDER BY id DESC',
        (tf,start,end,key.pine_symbol) if narrow else (tf,start,end))
    cache = {}
    for symbol,namespace,a,b,ref in rows:
        try:
            key = InstrumentKey.from_pine(symbol)
        except ValueError:
            continue
        if namespace != key.profile+'.'+source+'.1':
            continue
        item = cache.setdefault(symbol, dict(count=0, intervals=[], key=key))
        ranges = [(max(a,start), min(b,end))]
        for x,y in item['intervals']:
            ranges = [(p,q) for lo,hi in ranges for p,q in ((lo,min(x,hi)),(max(y,lo),hi)) if p<q]
        if not ranges:
            continue
        item['intervals'].extend(ranges)
        if not ref:
            continue
        store = history.manager.market
        identity = store.manifest(ref)['identity']
        left,right = identity['first_ms'],next_open(identity['last_ms'],tf)
        for lo,hi in ranges:
            if lo<=left and right<=hi:
                item['count'] += identity['count']
            elif lo<right and hi>left:
                if count_slots(left,right,tf)==identity['count'] and floor_open(lo,tf)==lo:
                    item['count'] += count_slots(max(lo,left),min(hi,right),tf)
                elif narrow:
                    return {symbol:dict(count=None)}
                else:
                    item['count'] += sum(1 for _ in store.source(ref).rows(lo,hi))
    return cache


def calendar_report(history, key, tf, start, end):
    """Use a matching exchange schedule, never assume that MOEX trades 24/7."""
    if key.exchange != 'moex':
        return None
    for task in history.repository.tasks(limit=200):
        if not task.get('schedule') or not task.get('coverage'):
            continue
        report = task['coverage']
        if (report['start_ms'],report['end_ms']) != (start,end):
            continue
        request = history.repository.request(task['task_id'])
        if request.get('instrument') == asdict(key) and request.get('timeframe') == tf:
            return task
    return None


def normalize(text):
    return text.casefold().replace('-', '').replace('_', '').replace('/', '').replace('ё','е')


# Search synonyms do not create listings. A match always needs a real catalog
# row, quote, explicit identifier, saved favorite or cached candle history.
SEARCH_NAMES = {'BTC':'Bitcoin Биткоин Биткойн', 'XBT':'Bitcoin Биткоин Биткойн',
                'ETH':'Ethereum Эфириум Эфир', 'SOL':'Solana Солана', 'DOGE':'Dogecoin',
                'XRP':'Ripple', 'LTC':'Litecoin', 'USDT':'Tether', 'XAU':'Gold Золото'}


def search(history, params, now):
    tf = params.get('tf','60')
    start,end = bounds(tf,int(params.get('days',30)),now)
    venue,market = params.get('venue',''),params.get('market','')
    status,kind = params.get('status',''),params.get('kind','')
    q = params.get('q','').strip()
    offset = int(params.get('offset',0))
    if (len(q)>128 or not 0<=offset<=1000000 or status not in ('','star','cache','gaps','empty')
            or venue and venue not in MARKETS or market and market not in MARKET):
        raise ValueError('Invalid search filters.')
    words = normalize(q).split()
    favorites = history.scanner.load('studio-favorites', {'symbols':history.scanner.load('watch',{}).get('symbols',[])})
    stars = set(favorites['symbols'])
    found = {}
    db = history.manager.db
    for ident,raw in db.execute('SELECT instrument_key,metadata FROM market_instruments '
                                'WHERE instr(instrument_key,?)=1 AND instr(instrument_key,?)>0',
                                (venue+'/' if venue else '', '/'+market+'/' if market else '')):
        meta = loads(raw)
        key = InstrumentKey.from_payload(meta['instrument'])
        found[key.pine_symbol] = dict(key=key, base=meta['base_asset'], quote=meta['quote_asset'],
                                      trading=meta['status'], listed=meta.get('first_available_ms'))
    for raw, in db.execute("SELECT value FROM settings WHERE name GLOB 'scanner:quotes:*'"):
        batch = loads(raw)
        for row in batch['rows']:
            key = InstrumentKey.from_pine(row['symbol'])
            found.setdefault(row['symbol'], dict(key=key)).update(
                price=row['last'], observed=row.get('time_ms') or batch['observed_ms'])
    cache = cache_rows(history,tf,start,end)
    for symbol in [*cache,*stars]:
        found.setdefault(symbol,dict(key=InstrumentKey.from_pine(symbol)))
    # An explicit identifier can be requested before its first catalog import.
    if ':' in q:
        try:
            key = InstrumentKey.from_pine(q if q.upper().startswith('MOEX:') else q.upper())
        except ValueError:
            pass
        else:
            found.setdefault(key.pine_symbol,dict(key=key, trading='UNVERIFIED'))
    rows = []
    for symbol,info in found.items():
        key = info['key']
        if venue and venue!=key.exchange or market and market!=key.market:
            continue
        groups = classes(key)
        if kind and kind not in groups:
            continue
        title = ' / '.join(v for v in (info.get('base'),info.get('quote')) if v)
        label = MARKET[key.market]
        names = [SEARCH_NAMES.get(info.get(k),'') for k in ('base','quote')]
        text = normalize(' '.join([symbol,key.key,title,label,*names,*groups]))
        if any(word not in text for word in words):
            continue
        count = cache.get(symbol,{}).get('count',0)
        expected = count_slots(max(start, floor_open(info.get('listed') or start, tf)),end,tf)
        if key.exchange=='moex':
            calendar = calendar_report(history,key,tf,start,end) if count else None
            expected = expected-calendar['coverage']['counts']['market_closed'] if calendar else None
        complete = bool(count and count==expected)
        if (status=='star' and symbol not in stars or status=='cache' and not count or
                status=='empty' and count or status=='gaps' and (not count or complete or expected is None)):
            continue
        rows.append(dict(symbol=symbol,ticker=key.symbol,exchange=key.exchange,market=key.market,
                         kind=key.price_kind, label=label,title=title,price=info.get('price'),
                         observed=info.get('observed'),trading=info.get('trading'),count=count,
                         expected=expected, complete=complete, available=tf in frames(key.exchange,key.market)))
    rows.sort(key=lambda r:(r['symbol'].casefold()!=q.casefold(),r['symbol'] not in stars,not r['count'],r['trading'] not in ('TRADING','A','LIVE'),
                            r['ticker'] not in ('BTCUSDT','BTC-USDT','BTC-USD','ETHUSDT','ETH-USDT'),r['symbol']))
    return dict(rows=rows[offset:offset+100],total=len(rows),start=start,end=end,profiles=profiles(),
                watch=favorites,offset=offset, timeframe=tf)


def candles(history, payload, now):
    if payload.keys() != {'action','symbol','tf','days'}:
        raise ValueError('Invalid candle selection.')
    key = InstrumentKey.from_pine(payload['symbol'])
    tf = payload['tf']
    start,end = bounds(tf,payload['days'],now)
    validate(key,tf)
    selection = DataQuery(key.pine_symbol,tf,start,end)
    ns = key.profile+'.rest.1'
    store = history.manager.market
    missing = store.missing(ns,selection)
    ref = None
    if missing != [(start,end)]:
        try:
            ref = store.select(selection,namespace=ns)
        except ValueError as exc:
            if getattr(getattr(exc,'diagnostic',None),'code',None)!='DATA_EMPTY':
                raise
    calendar = calendar_report(history,key,tf,start,end)
    meta = history.repository.instrument(key)
    report = None
    if calendar or key.exchange!='moex':
        report = coverage_report(selection,store.source(ref).rows() if ref else (),as_of=now,
                                 first_available=meta.first_available_ms if meta else None,
                                 unfetched=missing,market_schedule=calendar['schedule'] if calendar else None)
    if payload['action']=='open':
        if ref and meta:
            # Keep the instrument facts used for Pine syminfo and trading rules,
            # exactly as the regular history publication does after acquisition.
            rules = dict(schema_version='openpine.trading-rules.1',tick_size=meta.tick_size,
                         quantity_step=meta.quantity_step,minimum_quantity=None,minimum_notional=None)
            if key.market=='spot':
                from packages.contracts.environment import spot_instrument
                ref = store.with_environment(ref,spot_instrument(meta),rules)
            if key.profile!='binance.spot':
                ref = store.with_market_profile(ref,meta.payload(),rules,calendar['schedule'] if calendar else None)
        return dict(snapshot_id=ref,coverage=report,start=start,end=end)
    request = HistoryRequest(key,tf,start,end,gap_policy='allow_with_metadata')
    holes = [[item['start_ms'],item['end_ms']] for item in (report or {}).get('intervals',[])
             if item['reason']=='missing_candle']
    if not holes:
        return history.submit(request.payload())
    task = history.repository.submit(dict(request.payload(),sync=dict(holes=holes,tail=0)))
    history.wake.set()
    return task


def extend(history, payload):
    if set(payload)!={'action','snapshot_id'}:
        raise ValueError('Укажите исходный снимок.')
    manifest = history.manager.market.manifest(payload['snapshot_id'])
    identity = manifest['identity']
    key = InstrumentKey.from_pine(identity['symbol'])
    tf = identity['timeframe']
    provenance = manifest['provenance']
    if provenance.get('provider')!=key.profile+'.rest.1':
        raise ValueError('Можно расширить только биржевой снимок REST.')
    end = next_open(identity['last_ms'],tf)
    first = min(identity['first_ms'],provenance.get('query',{}).get('start_ms',identity['first_ms']))
    step = min(2000, count_slots(0,first,tf), 10000000-count_slots(first,end,tf))
    if step<=0:
        raise ValueError('Достигнута граница доступной истории.')
    try:
        start = shift_open(first,tf,-step)
    except ValueError:
        start = next_open(0,tf) if floor_open(0,tf)<0 else 0
    meta = history.repository.instrument(key)
    if meta and meta.first_available_ms is not None:
        start = max(start,floor_open(meta.first_available_ms,tf))
    if start>=first:
        raise ValueError('Более ранних свечей у биржи нет.')
    request = HistoryRequest(key,tf,start,end,gap_policy='allow_with_metadata')
    return history.submit(request.payload())


def get(handler,path):
    if path != ROUTE:
        return False
    params = query(handler,('q','venue','market','status','kind','offset','tf','days'))
    with handler.server.jobs.limiter.slot('read'):
        value = search(handler.server.history,params,time.time_ns()//1000000)
    handler.send(200,value)
    return True


def post(handler,path,payload):
    if path != ROUTE:
        return False
    if type(payload) is not dict or payload.get('action') not in ('open','load','refresh','favorite','extend'):
        raise ValueError('Unknown instrument action.')
    history = handler.server.history
    if payload['action']=='extend':
        result = extend(history,payload)
    elif payload['action']=='favorite':
        if payload.keys()!={'action','symbol','enabled'} or type(payload['enabled']) is not bool:
            raise ValueError('Select an instrument and a favorite state.')
        symbol = InstrumentKey.from_pine(payload['symbol']).pine_symbol
        # Scanner.watch can be a scheduled acquisition rule. A star in the
        # terminal must never change which instruments the scheduler downloads.
        with history.manager.db.transaction():
            saved = history.scanner.load('studio-favorites',history.scanner.load('watch',{}))
            symbols = [s for s in saved.get('symbols',[]) if s!=symbol]
            if payload['enabled']:
                symbols.insert(0,symbol)
            if len(symbols)>1000:
                raise ValueError('Maximum 1000 favorites.')
            result = dict(symbols=symbols)
            history.scanner.save('studio-favorites',result)
    elif payload['action']=='refresh':
        if payload.keys() != {'action','venue','market'}:
            raise ValueError('Expected venue and market.')
        e,m = payload['venue'],payload['market']
        if type(e) is not str or e not in MARKETS or m not in MARKETS[e]:
            raise ValueError('Unknown exchange or market.')
        key = InstrumentKey(e,m,module(e).SAMPLE[m])
        quote, = history.scanner.refresh([key.profile])
        catalog = history.refresh_catalog(asdict(key))
        result = dict(tasks=[catalog,quote])
    else:
        with handler.server.jobs.limiter.slot('prepare'):
            result = candles(history,payload,time.time_ns()//1000000)
    handler.send(202 if payload['action'] in ('load','refresh','extend') else 200,result)
    return True
