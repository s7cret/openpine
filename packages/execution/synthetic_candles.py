"""Sequential, causal synthetic candles from confirmed market OHLC."""

from collections import deque
from dataclasses import replace
from decimal import Decimal, ROUND_HALF_UP, localcontext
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
        self.minima, self.maxima = deque(), deque()
        self.wick_high = None
        self.wick_low = None
        self.count = 0
        self.last_time = None
        self.swings = view.kind in ('kagi', 'pointfigure')
        self.swing_start = self.completed_start = None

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

    def remember(self, low, high):
        if not self.recent.maxlen:
            raise ValueError('Unexpected synthetic history.')
        if len(self.recent) == self.recent.maxlen:
            left, right = self.recent[0]
            if left == self.minima[0]:
                self.minima.popleft()
            if right == self.maxima[0]:
                self.maxima.popleft()
        while self.minima and self.minima[-1] > low:
            self.minima.pop()
        while self.maxima and self.maxima[-1] < high:
            self.maxima.pop()
        self.minima.append(low)
        self.maxima.append(high)
        self.recent.append((low, high))

    def linebreak(self, price):
        if price == self.tip:
            return ()
        direction = 1 if price > self.tip else -1
        if self.direction and direction != self.direction:
            outside = price > self.maxima[0] if direction == 1 else price < self.minima[0]
            if not outside:
                return ()
            opening = self.origin
        else:
            opening = self.tip
        self.origin, self.tip, self.direction = opening, price, direction
        self.remember(min(opening, price), max(opening, price))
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
        if len(points) == 2 and self.direction:
            # HL tests continuation first. A gap through the reversal threshold
            # must extend to the opposite extreme, not the nearer edge.
            near, far = points
            points = (near,) if (near-self.tip)*self.direction >= amount else (far,)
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

    def projection(self):
        """Unconfirmed swing for inspection only. Never advance the confirmed cursor."""
        if self.view.kind in ('pointfigure','kagi') and self.direction:
            return float(self.origin),float(self.tip)
        return None

    def advance(self, frame, *, visible_at, prints=None, lower=None):
        # Local precision keeps box arithmetic independent of process context.
        with localcontext() as context:
            context.prec = 50
            if self.ha == 'before':
                from .heikin_ashi import candle
                frame, self.ha_pair = candle(frame, self.ha_pair)
            opening, high, low, close = prices(frame)
            distance = self.distance(high, low, close)
            # Legacy swing constructors accept several scalar spellings,
            # but only HL changes the P&F input. Keep the requested identity.
            source = self.view.source
            if self.view.kind == 'kagi' or self.view.kind == 'pointfigure' and source != 'hl':
                source = 'close'
            points = samples(source, opening, high, low, close, self.direction)
            detailed = (prints and self.ha != 'before' and self.view.kind in ('renko','pointfigure')
                        and self.view.source in ('ohlc','hl'))
            groups = None
            if detailed:
                points = tuple(Decimal(str(row[1])) for row in prints)
            elif lower and self.ha != 'before' and self.view.kind in ('renko','pointfigure','kagi'):
                # Preserve the parent clock and ATR. An HL child can either
                # continue or reverse a column, never two operations at once.
                def child_samples():
                    for row in lower:
                        values = (Decimal(str(x)) for x in row[1:5])
                        yield samples(source, *values, self.direction)
                groups = child_samples()
                points = next(groups)
                detailed = True
            # A fixed-size Renko wick spans samples since the previous brick.
            # Keep each OHLC leg separate, just as for lower bars or prints.
            fixed_wicks = (self.view.kind == 'renko' and self.view.style == 'Traditional'
                           and self.view.wicks)
            if self.view.wicks and not detailed and not fixed_wicks:
                top, bottom = (high, low) if self.view.source == 'ohlc' else (points[-1], points[-1])
                self.wick_high = max(top, self.wick_high) if self.wick_high is not None else top
                self.wick_low = min(bottom, self.wick_low) if self.wick_low is not None else bottom
            if self.tip is None:
                first = points[0]
                if self.view.kind in ('renko','pointfigure') and self.view.style == 'Traditional':
                    # Fixed boxes live on a zero-based grid. Choose the closest
                    # boundary for the initial observation, including negative prices.
                    first = (first / distance).to_integral_value(rounding=ROUND_HALF_UP) * distance
                if self.swings:
                    self.swing_start = frame.time
                self.origin = self.tip = first
                if not detailed:
                    return ()
            if not distance:
                return ()
            tails = {}
            if detailed or fixed_wicks:
                segments = []
                from itertools import chain
                parts = (points,) if groups is None else chain((points,), groups)
                if self.view.kind == 'pointfigure' and groups is None:
                    parts = ((price,) for price in points)
                if self.view.kind == 'renko':
                    parts = ((price,) for price in chain.from_iterable(parts))
                for part in parts:
                    price = part[0]
                    if self.view.wicks:
                        self.wick_high = max(price,self.wick_high) if self.wick_high is not None else price
                        self.wick_low = min(price,self.wick_low) if self.wick_low is not None else price
                    new = (tuple(self.renko(price,distance,MAX_BRICKS_PER_CANDLE-len(segments)))
                           if self.view.kind == 'renko' else self.swing(part,distance))
                    if new and self.view.wicks:
                        tails[len(segments)] = self.wick_low,self.wick_high
                        self.wick_low = self.wick_high = None
                    segments.extend(new)
                    if len(segments)>MAX_BRICKS_PER_CANDLE:
                        fail('SYNTHETIC_EVENT_LIMIT','Too many confirmed swing events.')
            elif self.view.kind == 'linebreak':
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
                if index in tails:
                    # Ignore counter-moves confined to the preceding body.
                    # Only the first brick of a multi-box move owns its wick.
                    low_mark, high_mark = tails[index]
                    if right > left:
                        if not fixed_wicks or left - low_mark >= distance:
                            floor = min(floor, low_mark)
                    elif not fixed_wicks or high_mark - left >= distance:
                        ceiling = max(ceiling, high_mark)
                elif not detailed and not fixed_wicks and self.view.wicks and index == len(segments) - 1:
                    if right > left:
                        floor = min(floor, self.wick_low)
                    else:
                        ceiling = max(ceiling, self.wick_high)
                    self.wick_high, self.wick_low = None, None
                # A reversal closes the old swing and starts the next. Its
                # label belongs to the old opening, but consumers cannot see
                # its final price until the reversing frame has closed.
                stamp = frame.time
                if self.swings:
                    stamp = self.completed_start = self.swing_start
                    self.swing_start = frame.time
                result.append(replace(frame, time=stamp, bar_index=self.count, open=float(left), high=float(ceiling),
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
        swing = {'swing_start': self.swing_start, 'completed_start': self.completed_start} if self.swings else {}
        return {**swing, **({'ha_pair': self.ha_pair} if self.ha else {}),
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

        if self.swings:
            start, completed = payload['swing_start'], payload['completed_start']
            if ((not cursor and start is not None)
                    or cursor and (type(start) is not int or not 0 <= start <= source_time)
                    or not payload['count'] and completed is not None
                    or payload['count'] and (type(completed) is not int or start != payload['last_time']
                                            or not 0 <= completed <= start)):
                raise ValueError('Invalid synthetic candle checkpoint coordinates.')
            self.swing_start, self.completed_start = start, completed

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
        self.recent.clear()
        self.minima.clear()
        self.maxima.clear()
        if self.view.kind == 'linebreak' and len(payload['recent']) != min(self.count,self.recent.maxlen):
            raise ValueError('Incomplete Line Break history.')
        for pair in payload['recent']:
            if type(pair) is not list or len(pair) != 2:
                raise ValueError('Invalid synthetic line range.')
            low, high = map(number, pair)
            if low > high:
                raise ValueError('Invalid synthetic line range.')
            self.remember(low, high)
