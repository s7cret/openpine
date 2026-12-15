"""Common cumulative OHLC, trade and bounded depth handling for public venues."""
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
import json
import time
import zlib

from packages.contracts.market import CandleObservation
from packages.contracts.wire import loads
from ._asian import Windowed, stamp, number
from .timeframes import floor_open, next_open
from .transport import RequestControl


def now():
    return time.time_ns() // 1000000


def iso(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError('Missing UTC offset.')
    return stamp(int(dt.replace(microsecond=0).timestamp()) * 1000 + dt.microsecond // 1000)


def decimal(value, zero=False):
    number(str(value), zero=zero)
    return format(Decimal(str(value)), 'f')


def trade(t, uid, side, price, qty):
    if type(uid) not in (int, str) or not 1 <= len(str(uid)) <= 128 or side not in ('buy','sell'):
        raise ValueError('Invalid trade.')
    return dict(time_ms=stamp(t), trade_id=str(uid), side=side,
                price=number(str(price)), quantity=number(str(qty)))


def tape(row):
    return dict(row, kind='trade', aggregate=False, price=decimal(row['price']), quantity=decimal(row['quantity']))


class Venue(Windowed):
    widths = dict(trade=6, mark=6, index=6)
    previous = None

    def check_timeframe(self, timeframe, *, stream=False):
        super().check_timeframe(timeframe, stream=stream)
        if timeframe not in (self.live if stream else self.frames).get(self.instrument.market, ()):
            raise ValueError('Unsupported native interval.')

    def observe(self, tf, row, event, received):
        self.check_timeframe(tf, stream=True)
        t = stamp(row[0])
        if floor_open(t, tf) != t:
            raise ValueError('Misaligned update.')
        current = CandleObservation(self.instrument, tf, t, next_open(t, tf)-1, stamp(event), received,
                                    False, *(float(decimal(v, True)) for v in row[1:]))
        prev = self.previous
        if prev and t != prev.open_time:
            if t != prev.close_time+1:
                from .stream import StreamDisconnected
                raise StreamDisconnected('Noncontiguous candle update.')
            self.previous = current
            return replace(prev, exchange_event_time=event, received_at=received, closed=True), current
        self.previous = current
        return (current,)


class Depth:
    """Full image or absolute deltas. Only publish after validating the resulting image."""
    def __init__(self):
        self.image = ({}, {})
        self.last = None

    def update(self, edits, t, snapshot, seq=None, checksum=None):
        if not snapshot and self.last is None:
            raise ValueError('Missing book snapshot.')
        if seq is None:
            seq = (self.last or 0)+1
        if type(seq) is not int or seq < 0 or not snapshot and seq != self.last+1:
            raise ValueError('Depth sequence gap.')
        sides = ({}, {}) if snapshot else tuple(s.copy() for s in self.image)
        for side, p, q in edits:
            levels = sides[side]
            price, size = Decimal(decimal(p)), decimal(q, not snapshot)
            if snapshot and price in levels:
                raise ValueError('Duplicate price level.')
            if Decimal(size):
                levels[price] = size
            else:
                levels.pop(price, None)
        if any(not s or len(s)>50000 for s in sides) or max(sides[0]) >= min(sides[1]):
            raise ValueError('Invalid depth image.')
        bids, asks = ([[format(p, 'f'), side[p]] for p in sorted(side, reverse=i==0)[:50]]
                      for i,side in enumerate(sides))
        if checksum is not None:
            bids, asks = bids[:10], asks[:10]
            digits = ''.join(v.replace('.', '').lstrip('0') for pair in asks+bids for v in pair)
            if zlib.crc32(digits.encode()) != checksum:
                raise ValueError('Kraken book checksum mismatch.')
            sides = tuple({Decimal(p):q for p,q in levels} for levels in (bids, asks))
        event = dict(kind='book', time_ms=stamp(t), sequence=seq, previous=None if snapshot else self.last,
                     action='snapshot' if snapshot else 'update', bids=bids, asks=asks, bid=bids[0][0], ask=asks[0][0])
        self.last, self.image = seq, sides
        return event


def frames(source, channel, stop, resume, connector, url, request, *, exact=False):
    with connector(url, open_timeout=10, close_timeout=2, ping_interval=20, ping_timeout=15,
                   max_size=8*2**20, max_queue=32, compression='deflate') as socket:
        socket.send(json.dumps(request))
        if resume and channel=='trades':
            for item in source.events(channel, RequestControl(cancelled=stop.is_set,timeout=30)):
                yield None, tape(item)
        while not stop.is_set():
            try:
                raw = socket.recv(timeout=.5)
            except TimeoutError:
                continue
            frame = loads(raw, max_bytes=8*2**20)
            if exact:
                # Preserve Kraken's literal scale for its CRC after strict JSON validation.
                frame = json.loads(raw, parse_float=Decimal)
            if type(frame) is not dict or 'error' in frame:
                raise ValueError('Unexpected public feed message.')
            yield frame, None
