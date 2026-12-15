"""Bounded offline operations over durable event and candle partitions."""
import time
from packages.contracts.market import InstrumentKey
from packages.contracts.wire import digest
from packages.marketdata import tape


def window(store,key,channel,args):
    start,stop,cut=(args[name] for name in ('start','stop','as_of'))
    rows=store.read(key,channel,start,stop,10000,as_of=cut)
    if len(rows)>=10000:
        raise ValueError('Narrow the window to fewer than 10000 events to prevent truncation.')
    return rows


def offline(history,action,args):
    if type(args) is not dict:
        raise ValueError('Expected venue options.')
    if action=='continuous':
        return continuous(history.manager.market,args)
    key=InstrumentKey.from_pine(args['symbol'])
    if key.price_kind!='trade':
        raise ValueError('Select a native instrument for events.')
    store=history.event_store()
    if action in ('aggregate','snapshot','compare'):
        rows=window(store,key,'trades',args)
        tf=args['timeframe']
        mode=args.get('prints','auto')
        if mode not in ('auto','aggregate','individual'):raise ValueError('Invalid trade aggregation.')
        if mode!='auto':
            rows=[row for row in rows if row.get('kind')=='gap' or row.get('aggregate',False)==(mode=='aggregate')]
        bounds={k:args[k] for k in ('start','stop','as_of')}
        if action=='snapshot':
            result=tape.snapshot(key,tf,rows,**bounds)
            ref=history.manager.market.save(result)
            store.protect(key,'trades',ref,bounds['start'],bounds['stop'])
            return dict(snapshot_id=ref,count=len(result.data.bars),coverage='observed_only')
        bars,_,duplicates=tape.aggregate(rows,tf,**bounds)
        if action=='compare':
            source=history.manager.market.source(args['snapshot_id'])
            if (source.identity.symbol,source.identity.timeframe)!=(key.pine_symbol,tf):
                raise ValueError('Comparison must use the same symbol and timeframe.')
            observed={r['time']:r for r in bars}
            diffs=[]
            total=0
            for b in source.rows(bounds['start'],bounds['stop'],limit=10001):
                total+=1
                if total>10000:raise ValueError('Reduce reference window.')
                row=observed.pop(b.time,None)
                fields=[f for f in ('open','high','low','close','volume') if not row or row[f]!=getattr(b,f)]
                if fields:diffs.append(dict(time=b.time,fields=fields))
            return dict(reference=total,matched=total-len(diffs),missing_or_changed=len(diffs),
                        extra=len(observed),differences=diffs[:100])
        return dict(bars=bars,duplicates=duplicates,coverage='observed_only')
    if action=='replay':
        from packages.simulation.derivatives import replay
        books=window(store,key,'book',args)
        funding=window(store,key,'funding',args)
        if any(r.get('kind')=='gap' for r in books+funding):
            raise ValueError('A recorded gap interrupts derivative replay.')
        funding=[row for row in funding if 'rate' in row]  # Indicative quotes are not settlements.
        if type(args['orders']) is not list or len(args['orders'])>1000:
            raise ValueError('Use at most 1000 orders.')
        if any(not args['start']<=order['time_ms']<args['stop'] for order in args['orders']):
            raise ValueError('Order outside replay window.')
        return dict(result=replay(args['orders'],books,funding,inverse=args.get('inverse',False),
            multiplier=args.get('multiplier',1),fee_rate=args.get('fee_rate',0),as_of=args['as_of']),
            inputs_sha256=digest([args,books,funding]))
    channel=args['channel']
    if action=='policy':return store.policy(key,channel)
    if action=='configure':
        return store.configure(key,channel,quota_bytes=args['quota_bytes'],retention_ms=args['retention_ms'])
    if action=='compact':return store.compact(key,channel)
    if action=='expire':
        return store.expire(key,channel,now_ms=time.time_ns()//1000000,apply=args.get('apply') is True)
    raise ValueError('Unknown event operation.')


def continuous(market,args):
    from packages.marketdata.futures_roll import continuous as join
    legs=[]
    if type(args['legs']) is not list or not 1<=len(args['legs'])<=32:
        raise ValueError('Choose up to 32 ordered futures snapshots.')
    count=0
    for leg in args['legs']:
        source=market.source(leg['snapshot_id'])
        key=InstrumentKey.from_pine(source.identity.symbol)
        if key.market not in ('usdm','coinm','linear','inverse','futures') or key.price_kind!='trade':
            raise ValueError('Expected futures trade candles.')
        current=(key.exchange,key.market,source.identity.timeframe)
        if legs and current!=identity:raise ValueError('Mismatched futures series.')
        identity=current
        count+=source.identity.count
        if count>100000:raise ValueError('Reduce futures range.')
        legs.append(dict(symbol=key.pine_symbol,expiry_ms=leg['expiry_ms'],
                         **({'roll_ms':leg['roll_ms']} if 'roll_ms' in leg else {}),
                         bars=list(source.rows())))
    result=join(legs,adjustment=args.get('adjustment','none'),lead_ms=args.get('lead_ms',0))
    meta=dict(symbol=identity[0].upper()+':CONT_'+digest(args)[:12].upper(),
              context_id='continuous.'+digest(args)[:16],timeframe=identity[2],bar_schema='openpine.historical-bars.2')
    ref=market.ingest(meta,result['bars'],dict(provider='openpine.continuous.1',selection=args,rolls=result['rolls']))
    return dict(snapshot_id=ref,rolls=result['rolls'],symbol=meta['symbol'])
