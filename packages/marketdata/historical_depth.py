"""Replay top-of-book checkpoints and absolute level changes, with receipt time cuts."""
from decimal import Decimal, InvalidOperation, localcontext
from math import isfinite

from packages.contracts.market import timestamp
from packages.contracts.wire import digest
from .depth_stream import checksum,sequence

SIDES=('bids','asks')


def positive(value,zero=False):
    try:
        if isinstance(value,bool) or len(str(value))>64:raise ValueError('Invalid depth input.')
        result=Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError('Expected a positive decimal.') from error
    if not result.is_finite() or not (Decimal('1e-30')<=result<=Decimal('1e30') or zero and not result):
        raise ValueError('Invalid depth amount.')
    return result


def levels(rows,allow_zero=False):
    if type(rows)!=list or len(rows)>5000:raise ValueError('Invalid depth image.')
    result={}
    for pair in rows:
        if type(pair) not in (list,tuple) or len(pair)!=2:raise ValueError('Invalid depth pair.')
        px,qty=pair
        p=positive(px)
        if p in result:raise ValueError('Duplicate depth price.')
        positive(qty,allow_zero)
        result[p]=[str(px),str(qty)]
    return result


def edits(previous,current):
    result={}
    for side in SIDES:
        prior=levels(previous[side])
        after=levels(current[side])
        result[side]=[[prior[p][0],'0'] for p in prior if p not in after]+[v for p,v in after.items() if prior.get(p)!=v]
    return result


def visible(rows,cut):
    if not timestamp(cut):raise ValueError('Invalid replay cut.')
    def order(row):
        t=row['time_ms']
        received=row.get('received_at',t)
        if not timestamp(t) or not timestamp(received):raise ValueError('Invalid event time.')
        identifier=str(row.get('trade_id',''))
        # For tied book frames retain persisted arrival ordinals across sequence resets.
        seq=row.get('arrival',row.get('sequence',row.get('update_id',0)))
        return (max(received,t),received,t,sequence(seq if seq is not None else 0),
                int(identifier) if identifier.isdecimal() else -1,identifier,digest(row))
    indexed=[(order(r),r) for r in rows]
    return [r for key,r in sorted(indexed,key=lambda pair:pair[0]) if key[0]<=cut]


def rebuild(rows,cut,*,strict=True):
    """Anchor a window at a materialized image. A recorded gap always invalidates that image."""
    result=[]
    image=None
    broken=False
    for row in visible(rows,cut):
        if row.get('kind')=='gap':
            if strict:raise ValueError('Gap in recorded book.')
            image=None
            broken=True
            continue
        action=row.get('action','snapshot')
        if action not in ('snapshot','update','delta'):raise ValueError('Unknown depth action.')
        value=row.get('sequence',row.get('update_id',0))
        seq=sequence(value if value is not None else 0)
        if action=='snapshot':
            image=None
            broken=False
        elif image is None:
            if broken or action=='delta':raise ValueError('Missing depth anchor after gap.')
        elif row.get('previous')!=image['sequence']:
            raise ValueError('Missing depth sequence link.')
        current=dict(row,sequence=seq)
        for side in SIDES:
            changes=row if action=='delta' else row.get('changes')
            if image is not None and changes is not None:
                values=levels(image[side])
                for p,level in levels(changes[side],True).items():
                    if Decimal(level[1]):values[p]=level
                    else:values.pop(p,None)
                ordered=[values[p] for p in sorted(values,reverse=side=='bids')]
                if action!='delta' and ordered!=row[side]:raise ValueError('Depth changes disagree with checkpoint.')
            else:
                values=levels(row[side])
                if list(values)!=sorted(values,reverse=side=='bids'):raise ValueError('Unsorted depth.')
                ordered=list(values.values())
            if not ordered:raise ValueError('Empty depth side.')
            current[side]=ordered
        bids,asks=current['bids'],current['asks']
        if Decimal(bids[0][0])>=Decimal(asks[0][0]):raise ValueError('Crossed depth.')
        if row.get('checksum') and checksum(bids,asks)!=row['checksum']:raise ValueError('Depth CRC mismatch.')
        image=current
        result.append(current)
    if broken:raise ValueError('No fresh snapshot after gap.')
    return result


def _vwap(side,quantity):
    total=Decimal(0)
    left=quantity
    for price,size in side:
        fill=min(left,Decimal(size))
        total+=fill*Decimal(price)
        left-=fill
        if not left:return str(total/quantity)
    return None


def quote(rows,cut,quantity='1'):
    with localcontext() as ctx:
        ctx.prec=50
        quantity=positive(quantity)
        images=rebuild(rows,cut,strict=False)
        if not images:raise ValueError('No observable depth at this cut.')
        image=images[-1]
        bids,asks=image['bids'],image['asks']
        bid,ask=bids[0][0],asks[0][0]
        buy,sell=(sum(Decimal(q) for _,q in side) for side in (bids,asks))
        return dict(image,bid=bid,ask=ask,spread=str(Decimal(ask)-Decimal(bid)),
                    imbalance=str((buy-sell)/(buy+sell)),buy_vwap=_vwap(asks,quantity),
                    sell_vwap=_vwap(bids,quantity),quantity=str(quantity))


def replay(rows,channel,cut,speed,limit,offset=0):
    if not isfinite(speed) or not .1<=speed<=1000 or not 1<=limit<=1000 or offset<0:
        raise ValueError('Invalid replay speed or page.')
    events=rebuild(rows,cut) if channel=='book' else visible(rows,cut)
    if any(r.get('kind')=='gap' for r in events):raise ValueError('Replay window crosses a recorded gap.')
    def available(r):return max(r['time_ms'],r.get('received_at',0))
    origin=available(events[0]) if events else None
    frames=[dict(at_ms=round((available(row)-origin)/speed,3),event=row) for row in events[offset:offset+limit]]
    return dict(frames=frames,total=len(events),speed=speed,origin_ms=origin,offset=offset,events_sha256=digest(events))
