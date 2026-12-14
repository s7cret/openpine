"""Finer OHLCV data, with exact coverage of a single parent interval."""
from decimal import Decimal, localcontext
from math import isfinite

from .calendar import next_open


def index(provenance):
    windows = provenance.get('intrabar_ohlcv', [])
    if type(windows) is not list:
        raise ValueError('Expected intrabar windows.')
    result = {}
    for pair in windows:
        if type(pair) is not list or len(pair) != 2:
            raise ValueError('Invalid intrabar window.')
        time, rows = pair
        if (type(time) is not int or result and time <= next(reversed(result))
                or type(rows) is not list or not 2 <= len(rows) <= 1440):
            raise ValueError('Expected unique ordered windows of 2..1440 candles.')
        result[time] = rows
    return result


def checked(bar, rows, timeframe):
    step, remainder = divmod(next_open(bar.time, timeframe) - bar.time, len(rows))
    if remainder or step < 1000 or step % 1000:
        raise ValueError('Intrabars must partition the parent into equal whole seconds.')
    with localcontext() as context:
        context.prec = 700
        total = Decimal(0)
        for i, row in enumerate(rows):
            if type(row) is not list or len(row) != 6:
                raise ValueError('Expected intrabar time and OHLCV.')
            stamp, op, high, low, close, volume = row
            if (type(stamp) is not int or stamp != bar.time + step*i
                    or any(type(x) not in (int,float) or abs(x)>1e308 or not isfinite(x) for x in row[1:])
                    or low > min(op,close) or high < max(op,close) or volume < 0):
                raise ValueError('Invalid intrabar OHLCV or gap.')
            total += Decimal(str(volume))
        if (bar.volume is None or total != Decimal(str(bar.volume))
                or (rows[0][1],max(x[2] for x in rows),min(x[3] for x in rows),rows[-1][4])
                != (bar.open,bar.high,bar.low,bar.close)):
            raise ValueError('Intrabar OHLCV differs from parent.')
    return rows
