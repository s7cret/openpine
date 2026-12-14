"""Optional ordered trade observations pinned inside snapshot provenance."""
from decimal import Decimal
from math import isfinite

from .calendar import next_open


def index(provenance):
    tape = provenance.get('trade_prints', [])
    if type(tape) is not list:
        raise ValueError('Expected an ordered list of trade windows.')
    result = {}
    for pair in tape:
        if type(pair) is not list or len(pair) != 2:
            raise ValueError('Invalid trade window.')
        time, rows = pair
        if (type(time) is not int or result and time <= next(reversed(result))
                or type(rows) is not list or not rows):
            raise ValueError('Expected a unique increasing nonempty trade window.')
        result[time] = rows
    return result


def checked(bar, rows, timeframe):
    previous = bar.time
    end = next_open(previous, timeframe)
    prices = []
    volume = Decimal(0)
    for row in rows:
        if type(row) is not list or len(row) != 4:
            raise ValueError('Invalid trade fields.')
        stamp, price, size, side = row
        if (type(stamp) is not int or not previous <= stamp < end
                or any(type(x) not in (int,float) or abs(x)>1e308 or not isfinite(x) for x in (price,size))
                or size <= 0 or side not in ('buy','sell')):
            raise ValueError('Invalid trade coordinates, amount or side.')
        previous = stamp
        volume += Decimal(str(size))
        prices.append(price)
    if ((prices[0],max(prices),min(prices),prices[-1]) != (bar.open,bar.high,bar.low,bar.close)
            or bar.volume is None or volume != Decimal(str(bar.volume))):
        raise ValueError('Trade observations disagree with candle OHLCV.')
    return rows


def validate(data, provenance):
    from . import intrabar_windows
    windows = index(provenance)
    lower = intrabar_windows.index(provenance)
    if windows.keys() & lower.keys():
        raise ValueError('Choose trades or intrabar OHLCV per window.')
    for bar in data.bars:
        if rows := lower.pop(bar.time, None):
            intrabar_windows.checked(bar, rows, data.timeframe)
        if not windows and not lower:
            return
        if rows := windows.pop(bar.time, None):
            checked(bar,rows,data.timeframe)
    if windows or lower:
        raise ValueError('Trade observations outside the snapshot.')
