"""Bounded offline depth reconstruction and playback over persisted venue events."""
from packages.contracts.market import InstrumentKey,timestamp
from packages.marketdata import historical_depth as history_book
from packages.simulation.derivatives import replay
from .venue_tools import offline,window


def _bounds(params):
    if not {'symbol','start','stop','as_of'}<=set(params):
        raise ValueError('Specify symbol, start, stop and as_of.')
    if any(type(params[k]) not in (str,int) for k in ('start','stop','as_of')):
        raise ValueError('Invalid event time.')
    key=InstrumentKey.from_pine(params['symbol'])
    if key.price_kind!='trade':raise ValueError('Expected native event symbol.')
    args={k:int(params[k]) for k in ('start','stop','as_of')}
    if not all(map(timestamp,args.values())) or args['start']>=args['stop']:
        raise ValueError('Invalid event window.')
    return key,args


def get(history,action,params):
    key,args=_bounds(params)
    channel=params.get('channel','book')
    if channel not in ('book','trades') or action=='book' and channel!='book':
        raise ValueError('Expected book or trades.')
    rows=window(history.event_store(),key,channel,args)
    if action=='book':return history_book.quote(rows,args['as_of'],params.get('quantity','1'))
    if action=='replay':
        return history_book.replay(rows,channel,args['as_of'],float(params.get('speed',1)),
                                   int(params.get('limit',100)),int(params.get('offset',0)))
    raise ValueError('Unknown depth operation.')


def post(history,action,payload):
    if type(payload)!=dict:raise ValueError('Expected event window.')
    key,args=_bounds(payload)
    if action=='snapshot':return offline(history,'snapshot',dict(payload,**args))
    if action!='simulate':raise ValueError('Unknown replay operation.')
    orders=payload.get('orders')
    if (type(orders)!=list or not 1<=len(orders)<=1000 or
            any(type(r)!=dict or set(r)!={'time_ms','quantity'} or not timestamp(r['time_ms'])
                or not args['start']<=r['time_ms']<args['stop'] or r['time_ms']>args['as_of'] for r in orders)):
        raise ValueError('Expected 1..1000 timestamped signed quantities in the replay window.')
    store=history.event_store()
    books=history_book.rebuild(window(store,key,'book',args),args['as_of'])
    rates=window(store,key,'funding',args)
    if any(r.get('kind')=='gap' for r in rates):raise ValueError('Recorded funding gap.')
    return replay(orders,books,[r for r in rates if 'rate' in r],as_of=args['as_of'],
                  inverse=payload.get('inverse',False),fee_rate=payload.get('fee_rate',0),
                  multiplier=payload.get('multiplier',1))
