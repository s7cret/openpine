"""Forward continuous contracts. Carry the adjustment into subsequent legs only."""
from dataclasses import replace
from math import isfinite

from packages.contracts.market import timestamp
from packages.contracts.model import HistoricalBar


def _check(bar):
    if (type(bar) is not HistoricalBar or not timestamp(bar.time)
            or any(type(v) not in (int,float) or not isfinite(v) or v <= 0
                   for v in (bar.low, bar.open, bar.close, bar.high))
            or not bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high
            or bar.volume is not None and (type(bar.volume) not in (int,float)
                                          or not isfinite(bar.volume) or bar.volume < 0)):
        raise ValueError('Invalid futures OHLCV.')


def continuous(legs, adjustment='none', *, lead_ms=0):
    """Use a pinned roll time or roll lead_ms before each expiry.

    An adjusted leg requires simultaneous closes at the previous leg's last
    selected timestamp. No future price or unobserved roll spread is used.
    """
    if (type(legs) not in (list,tuple) or not 1 <= len(legs) <= 256
            or adjustment not in ('none','ratio','difference') or not timestamp(lead_ms)):
        raise ValueError('Invalid futures chain.')
    bars, rolls, seen = [], [], set()
    start, expiry, factor, offset, previous = 0, -1, 1., 0., None
    for leg in legs:
        if (type(leg) is not dict or type(leg.get('symbol')) is not str or not 1 <= len(leg['symbol']) <= 256
                or leg['symbol'] in seen or not timestamp(leg.get('expiry_ms')) or leg['expiry_ms'] <= expiry):
            raise ValueError('Expected distinct contracts in increasing expiry order.')
        symbol, expiry = leg['symbol'], leg['expiry_ms']
        seen.add(symbol)
        end = leg.get('roll_ms', expiry-lead_ms)
        if not timestamp(end) or not start < end <= expiry:
            raise ValueError('Roll must advance and cannot follow expiry.')
        last, anchor, count = -1, None, 0
        for row in leg['bars']:
            _check(row)
            if row.time <= last:
                raise ValueError('Unordered futures leg.')
            last = row.time
            if row.time < start:
                if bars and row.time == bars[-1].time:
                    anchor = row.close
                continue
            if row.time >= end:
                break
            if count == 0 and bars:
                if adjustment != 'none' and anchor is None:
                    raise ValueError('Missing overlapping close for roll adjustment.')
                if adjustment == 'difference':
                    offset = bars[-1].close-anchor
                if adjustment == 'ratio':
                    factor = bars[-1].close/anchor
                rolls.append(dict(time_ms=start, first_ms=row.time, previous=previous, current=symbol,
                                  anchor_ms=bars[-1].time, incoming_close=anchor, factor=factor, offset=offset))
            adjusted = replace(row, **{k: getattr(row,k)*factor+offset for k in ('open','high','low','close')})
            _check(adjusted)
            bars.append(adjusted)
            count += 1
        if not count:
            raise ValueError('No bars in selected futures leg.')
        previous, start = symbol, end
    return dict(bars=tuple(bars), rolls=rolls, adjustment=adjustment)
