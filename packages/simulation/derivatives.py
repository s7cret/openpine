"""Single-contract, signed market orders against observed L2. No hypothetical liquidity.

Amounts use book units. A multiplier converts those units to base (linear) or
quote (inverse) exposure. Funding is discrete at supplied settlement times.
"""
from decimal import Decimal, InvalidOperation, localcontext

from packages.contracts.market import timestamp
from packages.contracts.wire import digest


def _decimal(value, *, positive=False):
    if type(value) not in (str,int,float) or len(str(value)) > 64:
        raise ValueError('Invalid decimal input.')
    try:
        v = Decimal(str(value))
    except InvalidOperation as error:
        raise ValueError('Invalid decimal input.') from error
    if not v.is_finite() or positive and v <= 0 or not -24 <= v.as_tuple().exponent <= 24 or v.adjusted() > 30:
        raise ValueError('Invalid contract economics.')
    return v


def _visible(rows, as_of):
    if type(rows) not in (list, tuple) or len(rows) > 10000:
        raise ValueError('Expected at most 10000 rows per input.')
    for row in rows:
        if type(row) is not dict or not timestamp(row.get('time_ms')):
            raise ValueError('Missing event timestamp.')
        observed = row.get('received_at', row['time_ms'])
        if not timestamp(observed):
            raise ValueError('Invalid event receipt time.')
        available = max(row['time_ms'], observed)
        if available <= as_of:
            yield available, row


def _depth(row):
    sides = []
    for side, direction in [('bids', -1), ('asks', 1)]:
        rows = row.get(side)
        if type(rows) is not list or not 1 <= len(rows) <= 5000:
            raise ValueError('Two-sided depth is required.')
        levels = []
        for pair in rows:
            if type(pair) not in (list, tuple) or len(pair) != 2:
                raise ValueError('Invalid depth pair.')
            price, size = (_decimal(v, positive=True) for v in pair)
            if levels and (price-levels[-1][0])*direction <= 0:
                raise ValueError('Unsorted depth.')
            levels.append([price,size])
        sides.append(levels)
    if sides[0][0][0] >= sides[1][0][0]:
        raise ValueError('Crossed book.')
    return sides


def replay(orders, books, funding, *, inverse=False, multiplier=1, fee_rate=0, as_of=2**63-1, fixed_fills=False):
    """Retrospective ledger. Orders may only use depth already received at that cut.

    Fixed Pine executions keep their original price and quantity. They never
    consume book liquidity. The valuation fee is independent of broker fees.
    For a missing settlement reference price use the latest observed midpoint,
    explicitly flagged in the ledger. A missing event cannot be inferred.
    """
    if type(inverse) is not bool or type(fixed_fills) is not bool or not timestamp(as_of):
        raise ValueError('Invalid valuation profile.')
    scale, fee = _decimal(multiplier, positive=True), _decimal(fee_rate)
    if not 0 <= fee < 1:
        raise ValueError('Invalid taker fee fraction.')
    timeline = []
    for available, row in _visible(books, as_of):
        timeline.append((available, 0, row))
    settlements = {}
    for available, row in _visible(funding, as_of):
        key = row['time_ms']
        previous = settlements.get(key)
        if previous is not None and previous[0] == available and row != previous[1]:
            raise ValueError('Ambiguous funding revision.')
        if previous is None or available > previous[0]:
            settlements[key] = (available,row)
    timeline.extend((cut,1,row) for cut,(_,row) in settlements.items())
    timeline.extend((cut,2,row) for cut,row in _visible(orders,as_of))
    timeline.sort(key=lambda x: (x[0],x[1]))
    with localcontext() as ctx:
        ctx.prec = 48
        qty = basis = realized = costs = financing = Decimal(0)
        fills, payments = [], []
        latest, depth, mid = None, None, None
        mark = mark_source = None
        for cut, kind, row in timeline:
            if kind == 0:
                seq = row.get('sequence',row.get('update_id',0))
                if type(seq) is not int or seq < 0:
                    raise ValueError('Invalid book sequence.')
                identity = (row['time_ms'],seq)
                if latest is not None and identity < latest:
                    continue
                if identity == latest:
                    if row['bids'] != prior['bids'] or row['asks'] != prior['asks']:
                        raise ValueError('Ambiguous book revision.')
                    continue
                latest, prior, depth = identity, row, _depth(row)
                mark = mid = (depth[0][0][0]+depth[1][0][0])/2
                mark_source = 'book_mid'
                continue
            if kind == 1:
                if not qty:
                    continue
                rate = _decimal(row['rate'])
                price = _decimal(row['price'], positive=True) if 'price' in row else mid
                if price is None:
                    raise ValueError('Missing settlement price and observed midpoint.')
                notional = scale / price if inverse else scale * price
                amount = -qty * notional * rate
                payments.append(dict(time_ms=cut, position=str(qty), rate=str(rate), price=str(price),
                                     source='provided' if 'price' in row else 'book_mid', amount=str(amount)))
                financing += amount
                continue
            if not fixed_fills and depth is None:
                raise ValueError('No observed depth before order.')
            wanted = _decimal(row['quantity'])
            if not wanted:
                raise ValueError('Zero-size order.')
            sign = 1 if wanted > 0 else -1
            remaining = abs(wanted)
            if fixed_fills:
                mark = _decimal(row['price'], positive=True)
                mark_source = 'last_fill'
                levels = [[mark, remaining]]
            else:
                levels = depth[1 if sign > 0 else 0]
            for level in levels:
                price, size = level
                if not size:
                    continue
                count = min(remaining, size)
                unit = -scale / price if inverse else scale * price
                charge = count * abs(unit) * fee
                if qty*sign < 0:
                    realized += min(count, abs(qty)) * (unit-basis) * (-sign)
                    if count >= abs(qty):
                        basis = unit if count > abs(qty) else Decimal(0)
                else:
                    basis = (abs(qty)*basis + count*unit)/(abs(qty)+count)
                qty += sign * count
                costs += charge
                level[1] -= count
                remaining -= count
                fills.append(dict(time_ms=cut, book_ms=None if fixed_fills else latest[0], price=str(price),
                                  quantity=str(sign*count), fee=str(charge), position=str(qty)))
                if fixed_fills:
                    fills[-1]['fill_id'] = row['fill_id']
                if len(fills) > 50000:
                    raise ValueError('Too many execution levels.')
                if not remaining:
                    break
            if remaining:
                raise ValueError('Insufficient observed liquidity for order.')
        unrealized = qty * ((-scale/mark if inverse else scale*mark)-basis) if qty else Decimal(0)
        extra = dict(execution='pine_fills', mark_source=mark_source, mark_price=str(mark)) if fixed_fills else {}
        return dict(**extra, schema_version='openpine.derivative-replay.1', inverse=inverse,
                    settlement_unit='base' if inverse else 'quote', position=str(qty), realized=str(realized),
                    unrealized=str(unrealized), fees=str(costs), funding=str(financing),
                    net=str(realized+unrealized-costs+financing), fills=fills, payments=payments,
                    as_of=as_of, multiplier=str(scale), fee_rate=str(fee), events_sha256=digest(timeline))
