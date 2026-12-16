"""Price-bin aggregation and immutable nominal footprint objects."""

from decimal import Decimal, ROUND_FLOOR, localcontext
from math import isfinite

from packages.contracts.footprint import (FOOTPRINT, FOOTPRINT_LAYOUT, MAX_ROWS, REQUEST, REQUEST_KEY, ROW,
                                          ROW_LAYOUT)
from .engine import fail

FOOTPRINT_FIELDS = {name:index for index,(name,_) in enumerate(FOOTPRINT_LAYOUT)}
ROW_FIELDS = {name:index for index,(name,_) in enumerate(ROW_LAYOUT)}


def bin_index(price, width):
    index = (Decimal(str(price)) / width).to_integral_value(rounding=ROUND_FLOOR)
    if abs(index) >= 2**62:
        raise ValueError('Footprint price exceeds the supported price grid.')
    # A displayed binary64 edge may round just below its decimal grid line.
    # Binning its own down_price must still return the row that owns it.
    if type(price) is float and price == float((index + 1) * width):
        index += 1
    return int(index)


def sums(buy, sell):
    values = (float(buy),float(sell),float(buy+sell),float(buy-sell))
    if not all(map(isfinite,values)):
        raise ValueError('Footprint volume exceeds the finite scalar range.')
    return values


def imbalance(volume, opposite, factor):
    return opposite is not None and volume > 0 and volume >= opposite * factor


def value_area(totals, target):
    # Prefer the highest-volume row nearest the profile midpoint, then
    # the lower row. Twice the index keeps the distance integral.
    count = len(totals)
    center = max(range(count), key=lambda i: (totals[i], -abs(2*i-count+1)))
    left = right = center
    covered = totals[center]
    while covered < target and (left or right+1 < count):
        below = totals[left-1] if left else -1
        above = totals[right+1] if right+1 < count else -1
        if covered + max(below, above) > target:
            break
        if below > above or (below == above and center-left < right-center):
            left -= 1
            covered += below
        else:
            right += 1
            covered += above
    return center, right, left


def aggregate(children, tick, row_ticks, va_percent, imbalance_percent, *, charge=None):
    """Split ranges proportionally. Point prints keep their exact price bin."""
    if (type(row_ticks) is not int or not 0 < row_ticks < 2**31
            or type(va_percent) not in (int,float) or not isfinite(va_percent) or not 0 < va_percent <= 100
            or type(imbalance_percent) not in (int,float) or not isfinite(imbalance_percent) or imbalance_percent <= 0):
        raise ValueError('Footprint settings require positive ticks, value area in (0,100] and positive imbalance.')
    if not children:
        return None
    with localcontext() as context:
        context.prec = 50
        width = Decimal(tick) * row_ticks
        first = bin_index(min(item[0] for item in children),width)
        def highest(low, high):
            index = bin_index(high, width)
            # Ranges end at the upper edge. A single print has no span.
            if high > low and high == float(index*width):
                index -= 1
            return max(index, bin_index(low, width))

        last = max(highest(item[0],item[1]) for item in children)
        count = last - first + 1
        if not 1 <= count <= MAX_ROWS:
            raise ValueError('Footprint exceeds the per-bar limit of 4096 price rows.')
        zero = Decimal(0)
        volumes = [[zero,zero] for _ in range(count)]
        for low,high,close,volume,side in children:
            if (not low <= close <= high or not isfinite(volume) or volume < 0
                    or side not in (0,1)):
                raise ValueError('Invalid footprint observation.')
            start = bin_index(low, width)
            end = highest(low, high)
            amount = Decimal(str(volume))
            if start == end:
                volumes[start-first][side] += amount
                continue
            if charge:
                charge(end-start+1)
            lo, hi = Decimal(str(low)), Decimal(str(high))
            for i in range(start, end+1):
                overlap = min(hi, (i+1)*width) - max(lo, i*width)
                volumes[i-first][side] += amount * max(zero, overlap) / (hi-lo)
        buy_total,sell_total = (sum(values,zero) for values in zip(*volumes,strict=True))
        if not buy_total and not sell_total:
            return None
        totals = [buy+sell for buy,sell in volumes]
        target = (buy_total+sell_total)*Decimal(str(va_percent))/100
        center, right, left = value_area(totals, target)
        if va_percent == 100:
            right, left = count-1, 0
        factor = Decimal(str(imbalance_percent))/100
        rows = []
        for i,(buy,sell) in enumerate(volumes):
            lower = float(width*(first+i))
            upper = float(width*(first+i+1))
            if not (isfinite(lower) and isfinite(upper) and lower < upper):
                raise ValueError('Footprint row edges cannot be represented as distinct finite Pine prices.')
            rows.append([*sums(buy,sell),lower,upper,
                         imbalance(buy,volumes[i-1][1] if i else None,factor),
                         imbalance(sell,volumes[i+1][0] if i+1 < count else None,factor)])
        # A binary64 grid may lose a boundary even when its decimal step is positive.
        # Every returned lower edge must be addressable by get_row_by_price.
        if any(bin_index(row[4],width) != first+i for i,row in enumerate(rows)):
            raise ValueError('Footprint row boundaries cannot be addressed uniquely.')
        return sums(buy_total,sell_total), rows, center, right, left, first


def evaluate(evaluation, node):
    arguments = [None] * len(node.arguments)
    for index in node.evaluation_order:
        arguments[index] = evaluation.evaluate(node.arguments[index].expression)
    heap = evaluation.heap
    op = node.operation
    if op == REQUEST:
        if REQUEST_KEY not in evaluation.request_values:
            fail('FOOTPRINT_CONTEXT','Bind a pinned confirmed intrabar snapshot.',node,'INPUT_UNAVAILABLE')
        tick,children = evaluation.request_values[REQUEST_KEY]
        try:
            result = aggregate(children,tick,*arguments,
                               charge=lambda n: evaluation.work.charge(node,evaluation.cancelled,n))
        except (ValueError,ArithmeticError) as error:
            fail('FOOTPRINT_INPUT',str(error),node,'INPUT_INVALID')
        if result is None:
            return None
        totals, rows, poc, vah, val, first = result
        heap.charge(len(rows)*len(ROW_LAYOUT),evaluation,node)
        references = [heap.create_record(ROW,values,evaluation,node) for values in rows]
        row_array = heap.create(ROW,references,0,evaluation,node)
        return heap.create_record(FOOTPRINT,[*totals,row_array,poc,vah,val,tick,arguments[0],first],evaluation,node)
    if arguments[0] is None:
        fail('FOOTPRINT_NA','A footprint method requires a defined object. Check na first.',node)
    values = heap.record(arguments[0],node).items
    kind,field = op.split('.')
    if kind == ROW:
        return values[ROW_FIELDS[field]]
    if field in ('buy_volume','sell_volume','total_volume','delta'):
        return values[FOOTPRINT_FIELDS[field]]
    array = heap.object(values[FOOTPRINT_FIELDS['rows']],node)
    if field == 'rows':
        heap.charge(len(array.items),evaluation,node)
        return heap.create(ROW,list(array.items),0,evaluation,node)
    if field == 'get_row_by_price':
        if arguments[1] is None:
            return None
        with localcontext() as context:
            context.prec = 50
            width = Decimal(values[FOOTPRINT_FIELDS['tick']])*values[FOOTPRINT_FIELDS['row_ticks']]
            try:
                index = bin_index(arguments[1],width)-values[FOOTPRINT_FIELDS['first_row']]
            except ValueError:
                return None
        return array.items[index] if 0 <= index < len(array.items) else None
    return array.items[values[FOOTPRINT_FIELDS[field]]]
