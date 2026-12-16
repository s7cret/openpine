"""Bulk public quotes. Unknown fields stay null and never participate in arithmetic."""
import math
import time
from statistics import median
from packages.contracts.market import InstrumentKey
from .registry import adapter

FIELDS=('last','bid','ask','volume','change_pct','funding','open_interest')


def number(v):
    if v in (None,'') or isinstance(v,bool):return None
    n=float(v)
    return n if math.isfinite(n) else None


def change(last,opening):
    a,b=number(last),number(opening)
    return 100*(a/b-1) if a and b else None


def records(key,control):
    e,m=key.exchange,key.market
    client=adapter(key)
    if hasattr(client,'quotes'):
        yield from client.quotes(control)
        return
    def get(path,**params):return client.transport(path,params,control=control)
    if e=='binance':
        from .binance_venue import PREFIX
        for r in get(PREFIX[m]+('ticker' if m=='option' else 'ticker/24hr')):
            yield dict(symbol=r['symbol'],last=r['lastPrice'],bid=r.get('bidPrice'),ask=r.get('askPrice'),
                       volume=r['volume'],change_pct=r.get('priceChangePercent'),time_ms=r.get('closeTime'))
    elif e=='bybit':
        response=get('/v5/market/tickers',category=m,**({'baseCoin':'BTC'} if m=='option' else {}))
        for r in response['result']['list']:
            yield dict(symbol=r['symbol'],last=r['lastPrice'],bid=r.get('bid1Price'),ask=r.get('ask1Price'),
                       volume=r['volume24h'],funding=r.get('fundingRate'),open_interest=r.get('openInterest'),
                       change_pct=change(r['lastPrice'],r.get('prevPrice24h')),time_ms=response.get('time'))
    elif e=='okx':
        for r in get('/api/v5/market/tickers',instType=m.upper(),**({'instFamily':'BTC-USD'} if m=='option' else {}))['data']:
            yield dict(symbol=r['instId'],last=r['last'],bid=r['bidPx'],ask=r['askPx'],volume=r['vol24h'],
                       change_pct=change(r['last'],r['open24h']),time_ms=r['ts'])
    elif e=='deribit':
        for r in get('/api/v2/public/get_book_summary_by_currency',currency='BTC',kind='option' if m=='option' else 'future')['result']:
            if r['instrument_name'].endswith('PERPETUAL')!=(m=='perpetual'):continue
            yield dict(symbol=r['instrument_name'],last=r['last'],bid=r['bid_price'],ask=r['ask_price'],
                       volume=r['volume'],change_pct=r['price_change'],open_interest=r['open_interest'],
                       funding=r.get('funding_8h'),time_ms=r.get('creation_timestamp'))
    elif e=='moex':
        from .moex_venue import _rows
        for r in _rows(client._fetch(client.path,'marketdata',control),'marketdata','secid'):
            yield dict(symbol=r['secid'],last=r.get('last') or r.get('currentvalue'),bid=r.get('bid'),
                       ask=r.get('offer'),volume=r.get('voltoday'),open_interest=r.get('openposition'),
                       change_pct=r.get('lasttoprevprice'))


def collect(key,control):
    from .transport import RequestControl
    sample=getattr(adapter(key),'sample_quotes',None)
    if key.profile=='deribit.option':sample=adapter(key).nearby_quotes
    if not sample:return normalize(key,records(key,control))
    try:
        deadline=RequestControl(cancelled=control.cancelled,timeout=min(145 if key.profile=='kraken.spot' else 35,control.deadline-control.clock()))
        return normalize(key,records(key,deadline))
    except (TimeoutError,OSError) as exc:
        control.check()
        return dict(normalize(key,sample(control)),partial=True,reason=type(exc).__name__)


def normalize(key,raw_rows):
    result={}
    for i,raw in enumerate(raw_rows):
        if i>=(50000 if key.profile=='moex.options' else 20000):raise ValueError('Oversized ticker response.')
        try:
            symbol=InstrumentKey(key.exchange,key.market,raw['symbol']).pine_symbol
            row={k:number(raw.get(k)) for k in FIELDS}
            stamp=int(raw.get('time_ms') or 0)
        except (ValueError,TypeError,OverflowError):continue
        if row['last'] is None or row['last']<=0:continue
        for k in ('ask','bid','volume','open_interest'):
            if row[k] is not None and (row[k]<0 or k in ('ask','bid') and not row[k]):row[k]=None
        if symbol in result:raise ValueError('Duplicate provider symbol.')
        result[symbol]=dict(row,symbol=symbol,time_ms=stamp or None)
    if not result:raise ValueError('No valid tickers returned.')
    return dict(observed_ms=time.time_ns()//1000000,profile=key.profile,rows=list(result.values()))


def pair(key):
    if key.market!='spot':return None
    s=key.symbol
    if key.exchange=='upbit':s=''.join(reversed(s.split('-')))
    s=s.replace('-','').replace('_','')
    for quote in ('USDT','USDC','USD','EUR','KRW','BTC','ETH','JPY','GBP'):
        if s.endswith(quote) and len(s)>len(quote):
            base=s[:-len(quote)]
            if key.exchange=='kraken' and base=='XBT':base='BTC'
            return base+'/'+quote
    return None


def quality(rows,now,threshold=5):
    if not 0<threshold<=1000:raise ValueError("Invalid deviation threshold.")
    groups={}
    for r in rows:
        key=InstrumentKey.from_pine(r['symbol'])
        r['pair']=pair(key)
        flags=r['flags']=[]
        if r.get('partial'):flags.append('sample')
        t=r['time_ms'] or r['observed_ms']
        if t>now+60000:flags.append('future')
        if now-min(t,r['observed_ms'])>300000:flags.append('stale')
        if r['bid'] and r['ask'] and r['bid']>r['ask']:flags.append('crossed')
        if not flags and r['pair']:groups.setdefault(r['pair'],[]).append(r)
    for group in groups.values():
        if len({r['profile'] for r in group})<3:continue
        ref=median(r['last'] for r in group)
        for r in group:
            r['deviation_pct']=100*(r['last']/ref-1)
            if abs(r['deviation_pct'])>threshold:r['flags'].append('outlier')
