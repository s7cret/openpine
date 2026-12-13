"""Sequential, causal synthetic candles from confirmed market OHLC."""

from collections import deque
from dataclasses import replace
from decimal import Decimal, localcontext
from math import isfinite

from packages.contracts import Diagnostic, OpenPineError

MAX_BRICKS_PER_CANDLE = 4096


def fail(code, reason):
    raise OpenPineError(Diagnostic('INPUT_INVALID', code, reason))


def prices(frame):
    values = frame.open, frame.high, frame.low, frame.close
    if not all(type(value) in (int, float) and isfinite(value) for value in values):
        fail('SYNTHETIC_OHLC', 'Synthetic candles require complete finite market OHLC.')
    return tuple(Decimal(str(value)) for value in values)


def samples(source, opening, high, low, close, direction):
    if source == 'ohlc':
        # A pinned OHLC bar has no tick chronology. Use one declared path.
        return (opening, low, high, close) if close >= opening else (opening, high, low, close)
    if source == 'hl':
        # Point & Figure attempts continuation before considering reversal.
        return (high, low) if direction >= 0 else (low, high)
    return ({'open': opening, 'high': high, 'low': low, 'close': close,
             'hl2': (high + low) / 2, 'hlc3': (high + low + close) / 3,
             'ohlc4': (opening + high + low + close) / 4}[source],)


class SyntheticCandles:
    def __init__(self, view):
        self.ha = getattr(view, 'ha', None)
        self.ha_pair = None
        self.view = view
        self.size = Decimal(str(view.size))
        self.previous_close = None
        self.atr = None
        self.atr_count = 0
        self.origin = None
        self.tip = None
        self.direction = 0
        self.recent = deque(maxlen=view.reversal if view.kind == 'linebreak' else 0)
        self.wick_high = None
        self.wick_low = None
        self.count = 0
        self.last_time = None

    def distance(self, high, low, close):
        if self.view.style == 'Traditional':
            return self.size
        if self.view.style == 'PercentageLTP':
            return abs(close) * self.size / 100
        length = int(self.size)
        tr = high - low if self.previous_close is None else max(
            high - low, abs(high - self.previous_close), abs(low - self.previous_close))
        self.previous_close = close
        if self.atr_count < length:
            self.atr = (self.atr or 0) + tr
            self.atr_count += 1
            if self.atr_count < length:
                return None
            self.atr /= length
        else:
            self.atr = (self.atr * (length - 1) + tr) / length
        return self.atr

    def linebreak(self, price):
        if price == self.tip:
            return ()
        direction = 1 if price > self.tip else -1
        if self.direction and direction != self.direction:
            outside = price > max(h for _, h in self.recent) if direction == 1 else (
                price < min(l for l, _ in self.recent))
            if not outside:
                return ()
            opening = self.origin
        else:
            opening = self.tip
        self.origin, self.tip, self.direction = opening, price, direction
        self.recent.append((min(opening, price), max(opening, price)))
        return ((opening, price),)

    def renko(self, price, size, limit):
        change = price - self.tip
        if not change:
            return
        direction = 1 if change > 0 else -1
        reversing = self.direction != 0 and direction != self.direction
        if abs(change) >= size * (limit + int(reversing) + 1):
            fail('SYNTHETIC_EVENT_LIMIT', 'A market candle exceeds the synthetic brick limit.')
        steps = abs(change) // size
        for offset in range(int(reversing), int(steps)):
            opening = self.tip + (direction * size if reversing and offset == 1 else 0)
            self.origin, self.tip = opening, opening + direction * size
            self.direction = direction
            yield opening, self.tip

    def swing(self, points, amount):
        if self.view.kind == 'kagi':
            price = points[0]
            change = price - self.tip
            if not change:
                return ()
            direction = 1 if change > 0 else -1
            if not self.direction:
                if abs(change) >= amount:
                    self.tip, self.direction = price, direction
            elif direction == self.direction:
                self.tip = price
            elif abs(change) >= amount:
                completed = (self.origin, self.tip)
                self.origin, self.tip, self.direction = self.tip, price, direction
                return (completed,)
            return ()
        for price in points:
            change = price - self.tip
            if not change:
                continue
            direction = 1 if change > 0 else -1
            if abs(change) >= amount * (10 ** 18):
                fail('SYNTHETIC_EVENT_LIMIT', 'A market candle exceeds the Point & Figure box limit.')
            steps = abs(change) // amount
            if not self.direction or direction == self.direction:
                if steps:
                    self.tip += direction * steps * amount
                    self.direction = direction
                    return ()
            elif steps >= self.view.reversal:
                completed = (self.origin, self.tip)
                self.origin = self.tip + direction * amount
                self.tip += direction * steps * amount
                self.direction = direction
                return (completed,)
        return ()

    def advance(self, frame, *, visible_at):
        # Local precision keeps box arithmetic independent of process context.
        with localcontext() as context:
            context.prec = 50
            if self.ha == 'before':
                from .heikin_ashi import candle
                frame, self.ha_pair = candle(frame, self.ha_pair)
            opening, high, low, close = prices(frame)
            distance = self.distance(high, low, close)
            points = samples(self.view.source, opening, high, low, close, self.direction)
            if self.view.wicks:
                top, bottom = (high, low) if self.view.source == 'ohlc' else (points[-1], points[-1])
                self.wick_high = max(top, self.wick_high) if self.wick_high is not None else top
                self.wick_low = min(bottom, self.wick_low) if self.wick_low is not None else bottom
            if self.tip is None:
                self.origin = self.tip = points[0]
                return ()
            if not distance:
                return ()
            if self.view.kind == 'linebreak':
                segments = self.linebreak(points[0])
            elif self.view.kind == 'renko':
                segments = []
                for price in points:
                    segments.extend(self.renko(price, distance, MAX_BRICKS_PER_CANDLE - len(segments)))
            else:
                segments = self.swing(points, distance)
            result = []
            for index, (left, right) in enumerate(segments):
                ceiling, floor = max(left, right), min(left, right)
                if self.view.wicks and index == len(segments) - 1:
                    if right > left:
                        floor = min(floor, self.wick_low)
                    else:
                        ceiling = max(ceiling, self.wick_high)
                    self.wick_high, self.wick_low = None, None
                result.append(replace(frame, bar_index=self.count, open=float(left), high=float(ceiling),
                                      low=float(floor), close=float(right), volume=None,
                                      observation_time_ms=visible_at))
                if self.ha == 'after':
                    from .heikin_ashi import candle
                    result[-1], self.ha_pair = candle(result[-1], self.ha_pair)
                self.count += 1
                self.last_time = frame.time
            return result

    def state(self):
        numeric = ('previous_close', 'atr', 'origin', 'tip', 'wick_high', 'wick_low')
        return {**({'ha_pair': self.ha_pair} if self.ha else {}),
                **{key: str(value) if (value := getattr(self, key)) is not None else None for key in numeric},
                'atr_count': self.atr_count, 'direction': self.direction, 'count': self.count,
                'last_time': self.last_time, 'recent': [[str(l), str(h)] for l, h in self.recent]}

    def restore(self, payload, cursor, source_time):
        if not isinstance(payload, dict) or payload.keys() != self.state().keys():
            raise ValueError('Invalid synthetic candle checkpoint fields.')
        if (type(payload['count']) is not int or not 0 <= payload['count'] <= MAX_BRICKS_PER_CANDLE * cursor
                or type(payload['atr_count']) is not int or not 0 <= payload['atr_count'] <= min(cursor, 5000)
                or type(payload['direction']) is not int or payload['direction'] not in (-1, 0, 1)
                or (payload['count'] == 0) != (payload['last_time'] is None)
                or payload['last_time'] is not None and (type(payload['last_time']) is not int
                                                        or not 0 <= payload['last_time'] <= source_time)
                or type(payload['recent']) is not list or len(payload['recent']) > self.recent.maxlen):
            raise ValueError('Invalid synthetic candle checkpoint coordinates.')

        if self.ha:
            from .heikin_ashi import restore_pair
            self.ha_pair = restore_pair(payload['ha_pair'], cursor if self.ha == 'before' else payload['count'])

        def number(text):
            if not isinstance(text, str) or len(text) > 90:
                raise ValueError('Invalid synthetic candle checkpoint price.')
            from decimal import InvalidOperation
            try:
                value = Decimal(text)
            except InvalidOperation as error:
                raise ValueError('Invalid synthetic candle checkpoint price.') from error
            if not value.is_finite() or not isfinite(float(value)):
                raise ValueError('Invalid synthetic candle checkpoint price.')
            return value

        for key in ('previous_close', 'atr', 'origin', 'tip', 'wick_high', 'wick_low'):
            setattr(self, key, number(payload[key]) if payload[key] is not None else None)
        for key in ('atr_count', 'direction', 'count', 'last_time'):
            setattr(self, key, payload[key])
        for pair in payload['recent']:
            if type(pair) is not list or len(pair) != 2:
                raise ValueError('Invalid synthetic line range.')
            low, high = map(number, pair)
            if low > high:
                raise ValueError('Invalid synthetic line range.')
            self.recent.append((low, high))
