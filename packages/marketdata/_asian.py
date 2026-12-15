"""UTC windowing for reverse-sorted public candle APIs (Bybit and OKX)."""

from math import isfinite

from packages.contracts.calendar import MAX_TIME
from packages.contracts.market import HistoryRequest, InstrumentKey
from packages.contracts.model import HistoricalBar
from packages.contracts.wire import digest
from .history import HistoryPage
from .timeframes import INTERVALS, first_open, floor_open, next_open
from .transport import RequestControl

TIMEFRAMES = tuple(tf for tf in INTERVALS if tf != '480')


def stamp(value):
    if type(value) is str and value.isascii() and value.isdecimal() and len(value) <= 15:
        value = int(value)
    if type(value) is not int or not 0 <= value < MAX_TIME:
        raise ValueError('Invalid venue timestamp.')
    return value


def number(value, *, zero=False):
    if type(value) is not str or not 1 <= len(value) <= 64:
        raise ValueError('Expected venue decimal string.')
    amount = float(value)
    if not isfinite(amount) or amount < 0 or (not zero and amount == 0):
        raise ValueError('Invalid venue amount.')
    return amount


def trade(row, identifier, price, quantity, side, timestamp):
    if type(row) is not dict or row.get(side) not in ('Buy', 'Sell', 'buy', 'sell'):
        raise ValueError('Invalid trade.')
    if type(row.get(identifier)) is not str or not row[identifier]:
        raise ValueError('Missing trade ID.')
    return dict(time_ms=stamp(row.get(timestamp)), trade_id=row[identifier],
                price=number(row.get(price)), quantity=number(row.get(quantity)), side=row[side].lower())


def book(row, bids, asks):
    def levels(key, direction):
        rows = row.get(key)
        if type(rows) is not list or len(rows) > 50:
            raise ValueError('Invalid order book.')
        result = []
        for level in rows:
            if type(level) is not list or len(level) < 2:
                raise ValueError('Malformed price level.')
            price, size = map(number, level[:2])
            if result and direction * (price - result[-1][0]) <= 0:
                raise ValueError('Unsorted order book.')
            result.append([price, size])
        return result
    return dict(time_ms=stamp(row.get('ts')), bids=levels(bids, -1), asks=levels(asks, 1))


class Windowed:
    def __init__(self, instrument, transport):
        if (type(instrument) is not InstrumentKey or instrument.exchange != self.exchange
                or instrument.market not in self.kinds):
            raise ValueError('Instrument does not belong to this venue.')
        self.instrument, self.transport = instrument, transport

    def check_timeframe(self, timeframe, *, stream=False):
        if (timeframe not in TIMEFRAMES or self.instrument.price_kind not in self.kinds[self.instrument.market]
                or stream and self.instrument.price_kind != 'trade'):
            raise ValueError('Unsupported timeframe, market or price channel.')

    def pages(self, request, *, start=None, stop=None, as_of=None, control=None):
        if type(request) is not HistoryRequest or request.instrument != self.instrument or request.source != 'rest':
            raise ValueError('Mismatched market request.')
        tf = request.timeframe
        self.check_timeframe(tf)
        control = control or RequestControl()
        now = self.server_time(control) if as_of is None else stamp(as_of)
        if request.end_ms > now:
            raise ValueError('History cannot extend beyond exchange time.')
        cursor = request.start_ms if start is None else start
        end = request.end_ms if stop is None else stop
        if not request.start_ms <= cursor <= end <= request.end_ms:
            raise ValueError('Invalid history window.')
        end = min(end, floor_open(now, tf))
        while cursor < end:
            control.check()
            # Bound each window by the maximum possible number of opening times.
            # An empty or sparse page must still advance; gaps remain explicit.
            boundary = first_open(cursor, tf)
            for _ in range(self.limit):
                if boundary >= end:
                    break
                boundary = next_open(boundary, tf)
            boundary = min(end, boundary)
            rows = self.fetch(tf, cursor, boundary, control)
            if type(rows) is not list or len(rows) > self.limit:
                raise ValueError('Invalid candle page.')
            bars, previous = [], cursor - 1
            for row in reversed(rows):
                if type(row) is not list or len(row) != self.widths[self.instrument.price_kind]:
                    raise ValueError('Unexpected candle shape.')
                opened = stamp(row[0])
                if not previous < opened < boundary or opened != floor_open(opened, tf):
                    raise ValueError('Duplicate, unordered or out-of-range candle.')
                previous = opened
                if self.exchange == 'okx':
                    if row[-1] == '0':
                        continue
                    if row[-1] != '1':
                        raise ValueError('Invalid OKX candle confirmation.')
                op, high, low, close = map(number, row[1:5])
                if high < max(op, close) or low > min(op, close):
                    raise ValueError('Invalid OHLC range.')
                volume = number(row[5], zero=True) if self.instrument.price_kind == 'trade' else None
                bars.append(HistoricalBar(opened, close, op, high, low, volume))
            yield HistoryPage(cursor, boundary, tuple(bars), digest(rows))
            cursor = boundary


def signed(value):
    if type(value) is not str:
        raise ValueError('Expected signed decimal string.')
    return (-1 if value.startswith('-') else 1) * number(value.removeprefix('-'), zero=True)


def entries(rows, limit=100):
    if type(rows) is not list or len(rows) > limit or any(type(row) is not dict for row in rows):
        raise ValueError('Invalid event or instrument list.')
    return rows
