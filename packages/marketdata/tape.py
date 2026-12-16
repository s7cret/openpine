"""Deterministic trade windows, ordered independently of Parquet block boundaries."""
from decimal import Decimal, InvalidOperation
from itertools import groupby

from packages.contracts.calendar import floor_open, next_open, timeframe
from packages.contracts.market import timestamp
from packages.contracts.model import HistoricalBar, HistoricalData
from packages.contracts.wire import digest
from .providers import make_snapshot


def trade(row):
    if type(row) is not dict or not timestamp(row.get('time_ms')):
        raise ValueError('Missing trade timestamp.')
    identifier = row.get('trade_id')
    if type(identifier) is not str or not 1 <= len(identifier) <= 128 or row.get('side') not in ('buy','sell'):
        raise ValueError('Expected an identified trade with a known aggressor.')
    values = []
    for field in ('price','quantity'):
        try:
            number = Decimal(str(row.get(field)))
        except InvalidOperation as exc:
            raise ValueError('Invalid trade decimal.') from exc
        if not number.is_finite() or not 0 < number <= Decimal('1e30') or not float(number):
            raise ValueError('Invalid trade amount.')
        values.append(number)
    return identifier,(row['time_ms'], *values, row['side'])


def aggregate(rows, tf, *, as_of, start=0, stop=2**63-1):
    seconds=tf in ('1S','5S','10S','15S','30S','45S')
    if not seconds:timeframe(tf)
    width=int(tf[:-1])*1000 if seconds else None
    if not timestamp(as_of) or not timestamp(start) or not timestamp(stop) or start>=stop:
        raise ValueError('Invalid trade window.')
    seen = {}
    duplicates = 0
    aggregation = None
    for row in rows:
        received = row.get('received_at', row['time_ms'])
        if not timestamp(received):
            raise ValueError('Invalid receive time.')
        if received > as_of or not start <= row['time_ms'] < stop:
            continue
        if row.get('kind')=='gap':
            raise ValueError('Cannot publish a trade window spanning a recorded gap.')
        kind = row.get('aggregate',False)
        if aggregation is not None and kind!=aggregation:
            raise ValueError('Separate individual and aggregated trade prints.')
        aggregation=kind
        identifier, item = trade(row)
        if identifier in seen:
            if seen[identifier]!=item:
                raise ValueError('Conflicting trade revisions require reconciliation.')
            duplicates += 1
        else:
            seen[identifier] = item
    def order(pair):
        name, item = pair
        return item[0], int(name) if name.isdecimal() else -1, name
    ordered = [item for _,item in sorted(seen.items(),key=order)]
    result, prints, cvd = [], [], Decimal(0)
    for opened, items in groupby(ordered, key=lambda x:x[0]//width*width if seconds else floor_open(x[0],tf)):
        if opened < start or (opened+width if seconds else next_open(opened,tf))>min(stop,as_of):
            continue
        group = list(items)
        prices = [p for _,p,_,_ in group]
        volume = sum(q for _,_,q,_ in group)
        buy = sum(q for _,_,q,side in group if side=='buy')
        delta = 2*buy-volume
        cvd += delta
        result.append(dict(time=opened,open=float(prices[0]),high=float(max(prices)),low=float(min(prices)),
            close=float(prices[-1]),volume=float(volume),buy_volume=float(buy),sell_volume=float(volume-buy),
            delta=float(delta),cvd=float(cvd),count=len(group),vwap=float(sum(p*q for _,p,q,_ in group)/volume)))
        prints.append([opened,[[t,float(p),float(q),s] for t,p,q,s in group]])
    return result,prints,duplicates


def snapshot(key,tf,rows,*,as_of,start,stop):
    timeframe(tf)
    bars,prints,_=aggregate(rows,tf,as_of=as_of,start=start,stop=stop)
    if not bars:
        raise ValueError('No closed trade buckets in this range.')
    values=tuple(HistoricalBar(**{k:r[k] for k in ('time','open','high','low','close','volume')}) for r in bars)
    data=HistoricalData(key.profile+'.tape.'+tf,key.pine_symbol,tf,values,schema_version='openpine.historical-bars.2')
    return make_snapshot(data,dict(provider='openpine.trade-tape.1',trade_prints=prints,as_of=as_of,
        start_ms=start,end_ms=stop,events_sha256=digest(rows),coverage='observed_only'))
