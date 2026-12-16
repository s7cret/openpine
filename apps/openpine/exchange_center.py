"""Observed-only isolated replay. Existing Pine job and its snapshot remain immutable."""
from packages.contracts.market import InstrumentKey,timestamp
from packages.contracts.wire import digest
from packages.marketdata.historical_depth import rebuild,visible
from packages.simulation.isolated import DEFAULTS,PROFILE,replay
from .venue_tools import strategy_fills,window


def get(history,action,params):
    if action!='profile' or params:raise ValueError('Expected exchange profile.')
    return dict(profile=PROFILE,defaults=DEFAULTS.copy())


def _key(symbol,inverse):
    key=InstrumentKey.from_pine(symbol)
    if key.price_kind!='trade' or key.market not in ('linear','inverse','swap','usdm','coinm','perpetual','futures'):
        raise ValueError('Expected native derivative candles.')
    if (key.market in ('linear','usdm') and inverse) or (key.market in ('inverse','coinm') and not inverse):
        raise ValueError('Settlement unit disagrees with instrument.')
    return key


def post(history,action,payload):
    required={'symbol','start','stop','as_of'}
    if (action!='replay' or type(payload)!=dict or not required<=payload.keys()<=required|set(DEFAULTS)|{'orders','job_id','rolls'}
            or ('orders' in payload)==('job_id' in payload)):
        raise ValueError('Expected a replay window and either a Pine job or orders.')
    options={k:payload.get(k,v) for k,v in DEFAULTS.items()}
    key=_key(payload['symbol'],options['inverse'])
    start,stop,cut=(payload[k] for k in ('start','stop','as_of'))
    if not all(timestamp(t) for t in (start,stop,cut)) or not start<stop<=cut+1:
        raise ValueError('Expected closed observation window.')
    origin={}
    if 'job_id' in payload:
        orders,origin=strategy_fills(history.manager,key,payload)
    else:
        orders=payload['orders']
        if (options['execution']!='depth' or type(orders)!=list or not 1<=len(orders)<=1000
                or any(type(o)!=dict or not {'time_ms','quantity'}<=o.keys()<={'time_ms','quantity','limit'} for o in orders)):
            raise ValueError('Expected 1..1000 signed quantities for depth execution.')
    if not 1<=len(orders)<=1000 or any(not timestamp(o['time_ms']) or not start<=o['time_ms']<stop for o in orders):
        raise ValueError('All orders must be within the selected window.')
    rolls=payload.get('rolls',[])
    if type(rolls)!=list or len(rolls)>16:raise ValueError('Expected up to 16 expiry records.')
    store=history.event_store()
    legs=[]
    seen={key.pine_symbol}
    for i,expiry in enumerate([*rolls,None]):
        end=stop
        if expiry is not None:
            if (type(expiry)!=dict or set(expiry) not in ({'time_ms','price'},{'time_ms','price','symbol','next_price'})
                    or not timestamp(expiry['time_ms']) or not start<expiry['time_ms']<stop):
                raise ValueError('Expected ascending expiry records inside the replay.')
            end=expiry['time_ms']
        bounds=dict(start=start,stop=end,as_of=cut)
        books=rebuild(window(store,key,'book',bounds),cut) if options['execution']=='depth' else []
        marks=visible(window(store,key,'premium',bounds),cut)
        rates=visible(window(store,key,'funding',bounds),cut)
        if any(r.get('kind')=='gap' for r in marks+rates):
            raise ValueError('Missing recorded derivative observations.')
        legs.append(dict(symbol=key.pine_symbol,books=books,marks=[r for r in marks if r.get('mark') is not None],
                         funding=[r for r in rates if 'rate' in r],expiry=expiry))
        if not expiry:break
        if 'symbol' not in expiry:
            if i!=len(rolls)-1:raise ValueError('A terminal expiry must be last.')
            break
        next_key=_key(expiry['symbol'],options['inverse'])
        if next_key.pine_symbol in seen or (key.exchange,key.market)!=(next_key.exchange,next_key.market):
            raise ValueError('Roll requires a distinct contract on the same market.')
        seen.add(next_key.pine_symbol)
        key,start=next_key,end
    result=replay(orders,legs,options,cut)
    observations=[dict(symbol=l['symbol'],books=len(l['books']),marks=len(l['marks']),funding=len(l['funding']))
                  for l in legs]
    return dict(**origin,coverage='observed_only',options=options,result=result,observations=observations,
                inputs_sha256=digest([PROFILE,origin,payload,legs,orders]))
