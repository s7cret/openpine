"""Numeric array statistics with exact binary sums before final rounding."""
from collections import Counter
from fractions import Fraction
import math


def checked_integer(value,heap,node):
    if not -(2**63)<=value<2**63:heap.error('ARRAY_NUMERIC','Array statistic exceeds signed int64.',node)
    return value


def trunc_ratio(numerator, denominator):
    """Truncate an exact quotient toward zero without a binary64 conversion."""
    magnitude = abs(numerator) // denominator
    return -magnitude if numerator < 0 else magnitude


def aggregate(heap,evaluation,node,items):
    operation = node.operation
    heap.charge(len(items),evaluation,node)
    if operation in ('min','max'):
        choose = min if operation == 'min' else max
        return choose((value for value in items if value is not None), default=None)
    values = [value for value in items if value is not None]
    if not values:return None
    average = operation=='avg'
    if node.element=='int':
        total = sum(values)
        if not average:return checked_integer(total,heap,node)
        if node.value_type.base=='int':
            return trunc_ratio(total, len(values))
        return total/len(values)
    divisor = len(values) if average else 1
    try:
        return math.fsum(values)/divisor
    except OverflowError:
        # A finite mean or a finite sum after cancellation can survive an
        # overflowing intermediate floating-point sum.
        heap.charge(len(values),evaluation,node)
        total = sum(map(Fraction,values))
        try:
            return float(total/divisor)
        except OverflowError:
            heap.error('ARRAY_NUMERIC','Array aggregate exceeds the numeric range.',node)


def sqrt_ratio(numerator, denominator):
    if not numerator:return 0.0
    # Scale by an even power of two so the quotient fits before taking its root.
    exponent=(numerator.bit_length()-denominator.bit_length())//2
    if exponent>=0:
        scaled=numerator/(denominator << (2*exponent))
    else:
        scaled=(numerator << (-2*exponent))/denominator
    return math.ldexp(math.sqrt(scaled),exponent)


def evaluate(heap,evaluation,node,items,biased):
    op=node.operation
    size=len(items)
    heap.charge(size,evaluation,node)
    if biased is None:return None
    if op=='range':
        bottom=top=None
        for x in items:
            if x is not None:
                bottom=x if bottom is None else min(bottom,x)
                top=x if top is None else max(top,x)
        if bottom is None:return None
        value=top-bottom
        if node.element=='float' and not math.isfinite(value):
            heap.error('ARRAY_NUMERIC','Array range exceeds the numeric range.',node)
        return checked_integer(value,heap,node) if node.element=='int' else value

    # All finite int/float values have a power-of-two denominator. Rescale
    # the two sums exactly when a smaller binary unit is encountered.
    scale=1
    count=total=squares=0
    for x in items:
        if x is None:continue
        n,d=x.as_integer_ratio()
        if d>scale:
            factor=d//scale
            total*=factor
            squares*=factor*factor
            scale=d
        else:n*=scale//d
        count+=1
        total+=n
        squares+=n*n
    scatter=count*squares-total*total
    integer=node.element=='int'
    if op=='standardize':
        length = 0 if heap.version>=5 and not count else size
        heap.capacity(len(heap.objects)+1,heap.cells+length,length,heap.bytes,node)
        if not length:
            return heap.create(node.element,[],0,evaluation,node)
        heap.charge(length,evaluation,node)
        normalized=[]
        for x in items:
            if x is None or not scatter:
                normalized.append(None)
                continue
            n,d=x.as_integer_ratio()
            centered=count*n*(scale//d)-total
            square=centered*centered
            magnitude=math.isqrt(square//scatter) if integer else sqrt_ratio(square,scatter)
            normalized.append(-magnitude if centered<0 else magnitude)
        return heap.create(node.element,normalized,0,evaluation,node)
    divisor=count*(count if biased else count-1)*scale*scale
    if not divisor:return None
    try:
        if integer:
            whole=scatter//divisor
            return checked_integer(whole if op=='variance' else math.isqrt(whole),heap,node)
        return scatter/divisor if op=='variance' else sqrt_ratio(scatter,divisor)
    except OverflowError:
        heap.error('ARRAY_NUMERIC','Array statistic exceeds the numeric range.',node)


def ranked(heap, evaluation, node, obj, args, *, require_repetition=False):
    items = obj.items
    if not len(items):
        return None
    operation = node.operation
    heap.charge(len(items), evaluation, node)
    if operation == 'percentrank':
        target = items[heap.index(args[1], obj, node)]
        if target is None:
            return None
        count = at_or_below = 0
        for value in items:
            if value is not None:
                count += 1
                at_or_below += value <= target
        return trunc_ratio(100 * at_or_below, count) if node.element == 'int' else 100 * at_or_below / count

    values = [value for value in items if value is not None]
    if not values:
        return None
    if operation == 'mode':
        frequencies = Counter(values)
        highest = max(frequencies.values())
        if require_repetition and highest==1:
            return None
        return min(value for value, count in frequencies.items() if count == highest)

    percentage = 50 if operation == 'median' else args[1]
    if percentage is None:
        return None
    if not 0 <= percentage <= 100:
        heap.error('ARRAY_PERCENTAGE', 'Percentage must be between 0 and 100.', node)
    heap.charge(len(values) * (len(values) - 1).bit_length(), evaluation, node)
    values.sort()
    fraction = Fraction(percentage) / 100
    if operation == 'percentile_nearest_rank':
        return values[max(0, math.ceil(len(values) * fraction) - 1)]
    position = (len(values) - 1) * fraction
    lower = math.floor(position)
    weight = position - lower
    if not weight:
        return values[lower]
    # Exact convex combination avoids int64 precision loss and float overflow.
    result = (1 - weight) * Fraction(values[lower]) + weight * Fraction(values[lower + 1])
    return trunc_ratio(result.numerator, result.denominator) if node.element == 'int' else float(result)


def covariance(heap, evaluation, node, left, right, biased):
    if len(left) != len(right):
        heap.error('ARRAY_SIZE', 'Covariance requires arrays of equal length.', node)
    if biased is None:
        return None
    count = 0
    total_x = total_y = products = 0
    for x, y in zip(left, right, strict=True):
        heap.charge(1, evaluation, node)
        if x is None or y is None:
            continue
        # Preserve int64 and binary-float differences until the final conversion.
        x, y = Fraction(x), Fraction(y)
        count += 1
        total_x += x
        total_y += y
        products += x * y
    divisor = count * (count if biased else count - 1)
    if not divisor:
        return None
    try:
        return float((count * products - total_x * total_y) / divisor)
    except OverflowError:
        heap.error('ARRAY_NUMERIC', 'Covariance exceeds the numeric range.', node)
