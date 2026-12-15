"""Shared validation and bounded snapshots for public market feeds."""
from dataclasses import replace
from decimal import Decimal
import gzip
import io
import json
import time

from packages.contracts.market import CandleObservation, InstrumentMetadata, positive_decimal, symbol_text, asset_text
from packages.contracts.wire import loads
from ._asian import Windowed, book, number, stamp, trade
from .timeframes import floor_open, next_open
from .transport import RequestControl

MARKETS = ('spot', 'linear', 'inverse')
BASIC = ('trades', 'book')
DERIV = BASIC + ('funding', 'open_interest', 'premium')


def step(places, units=1):
    if not 0 <= int(places) <= 32:
        raise ValueError('Invalid decimal precision.')
    return format(Decimal(str(units)).scaleb(-int(places)), 'f')


def quote(symbol, last, bid=None, ask=None, change=None, volume=None, when=None, *, funding=None, oi=None):
    row = dict(symbol=symbol)
    for k, v in [('last',last), ('bid', bid), ('ask', ask), ('change_pct', change), ('volume', volume),
                 ('funding',funding), ('open_interest',oi)]:
        if v not in (None, '', '--'):
            row[k] = float(v)
    if when is not None:
        row['time_ms'] = stamp(when)
    return row


def percent(ratio):
    return None if ratio in (None, '', '--') else 100*float(ratio)


def print_row(when, identifier, price, size, side):
    if type(identifier) not in (int, str):
        raise ValueError('Invalid trade identifier.')
    return trade(dict(t=when, i=str(identifier), p=str(price), q=str(size), s=side), 'i', 'p', 'q', 's', 't')


def depth(row, when, seq=None):
    def levels(key):
        if type(row[key]) is not list or len(row[key]) > 2000:
            raise ValueError('Invalid depth.')
        return [[str(p), str(q)] for p, q in row[key][:50]]
    image = book(dict(ts=when, b=levels('bids'), a=levels('asks')), 'b', 'a')
    if not image['bids'] or not image['asks'] or image['bids'][0][0] >= image['asks'][0][0]:
        raise ValueError('Empty or crossed depth.')
    return dict(image, update_id=int(seq if seq is not None else when))


def premium(when, mark, index):
    return dict(time_ms=stamp(when), mark=number(str(mark)), index=number(str(index)))


def interest(when, size):
    return dict(time_ms=stamp(when), open_interest=number(str(size), zero=True))


def candles(rows, start, end):
    return sorted(([stamp(t), *(str(v) for v in values)] for t, *values in rows
                   if start <= stamp(t) < end), key=lambda r: r[0], reverse=True)


class Venue(Windowed):
    widths = dict(trade=6, mark=6, index=6)
    limit = 200
    previous = None

    @property
    def spot(self):
        return self.instrument.market == 'spot'

    @property
    def symbol(self):
        return self.instrument.symbol

    def check_timeframe(self, timeframe, *, stream=False):
        key = self.instrument
        if (timeframe not in self.intervals or key.price_kind not in self.kinds[key.market]
                or stream and key.price_kind != 'trade'):
            raise ValueError('Unsupported public candle feed.')

    def discover(self, control=None, *, single=False):
        control = control or RequestControl()
        observed = self.server_time(control)
        result = {}
        rows = self.single(control) if single else self.catalog(control)
        for symbol, base, quote_asset, status, tick, size in rows:
            control.check()
            if not symbol_text(symbol) or not asset_text(base.upper()) or not asset_text(quote_asset.upper()):
                continue
            key = replace(self.instrument, symbol=symbol)
            if key in result:
                raise ValueError('Duplicate instrument.')
            result[key] = InstrumentMetadata(key, base.upper(), quote_asset.upper(), status.upper(),
                                             positive_decimal(str(tick)), positive_decimal(str(size)), observed)
        return tuple(result.values())

    def single(self, control):
        return self.catalog(control)

    def metadata(self, control=None):
        row, = (m for m in self.discover(control, single=True) if m.instrument == self.instrument)
        return row

    def observation(self, tf, row, when, received, closed=False):
        self.check_timeframe(tf, stream=True)
        opened = stamp(row[0])
        if floor_open(opened, tf) != opened or len(row) != 6:
            raise ValueError('Invalid cumulative candle.')
        return CandleObservation(self.instrument, tf, opened, next_open(opened, tf)-1, stamp(when), received,
                                 closed, *(number(str(n), zero=i == 4) for i, n in enumerate(row[1:])))

    def subscription(self, timeframe):
        self.check_timeframe(timeframe, stream=True)
        return self.subscribe('candles', timeframe)

    def decode(self, payload, timeframe, received_at):
        """Cumulative channels without a close flag roll over on a contiguous opening."""
        from .stream import StreamDisconnected
        self.check_timeframe(timeframe, stream=True)
        result = []
        for current in self.observations(payload, timeframe, received_at):
            prev = self.previous
            if prev and current.open_time != prev.open_time:
                if current.open_time != prev.close_time+1 or prev.timeframe != timeframe:
                    raise StreamDisconnected('Noncontiguous public candle stream.')
                if not prev.closed:
                    result.append(replace(prev, closed=True, exchange_event_time=current.exchange_event_time,
                                          received_at=received_at))
            self.previous = current
            result.append(current)
        return tuple(result)

    def socket(self, timeframe, connector=None):
        return Socket(self.exchange, *self.subscription(timeframe), connector)


class Socket:
    """One public subscription. Keep application heartbeats separate from data."""
    def __init__(self, venue, url, request, connector=None):
        from websockets.sync.client import connect
        self.venue = venue
        options = {}
        if venue == 'gate' and url.startswith('wss://fx-ws.gateio.ws/'):
            options['additional_headers'] = {'X-Gate-Size-Decimal':'1'}
        self.context = (connector or connect)(url, open_timeout=8, close_timeout=2, ping_interval=20,
                                              ping_timeout=15, max_size=2**20, max_queue=32,
                                              compression=None, **options)
        self.socket = self.context.__enter__()
        self.sent = time.monotonic()
        try:
            self.socket.send(json.dumps(request))
        except Exception:
            self.close()
            raise

    def recv(self, timeout=.5):
        from websockets.exceptions import ConnectionClosed
        from .stream import StreamDisconnected
        try:
            return self.receive(timeout)
        except ConnectionClosed as error:
            raise StreamDisconnected('Venue closed the public stream.') from error

    def receive(self, timeout):
        if self.venue in ('kucoin', 'bitget') and time.monotonic() - self.sent >= 9:
            self.socket.send('ping' if self.venue == 'bitget' else '{"id":"2","type":"ping"}')
            self.sent = time.monotonic()
        try:
            raw = self.socket.recv(timeout=timeout)
        except TimeoutError:
            return None
        if raw == 'pong':
            return None
        if self.venue == 'htx' and isinstance(raw, bytes):
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as gz:
                raw = gz.read(2**20 + 1)
        frame = loads(raw, max_bytes=2**20)
        if type(frame) is not dict:
            raise ValueError('Expected public feed message.')
        if self.venue == 'htx' and 'ping' in frame:
            self.socket.send(json.dumps(dict(pong=stamp(frame['ping']))))
            return None
        return frame

    def close(self):
        self.context.__exit__(None, None, None)


def event_values(row):
    """Keep live decimal fields in the same fixed-point encoding as existing streams."""
    def decimal(value):
        return format(Decimal(str(value)), 'f')
    result = {}
    for k, v in row.items():
        if k in ('asks', 'bids'):
            result[k] = [[decimal(p), decimal(q)] for p,q in v]
        else:
            result[k] = decimal(v) if type(v) is float else v
    return result


def connection(key, channel, stop, resume, connector):
    from .registry import adapter
    source = adapter(key)
    sock = Socket(key.exchange, *source.subscribe(channel), connector)
    try:
        if resume and channel == 'trades':
            for row in source.events(channel, RequestControl(cancelled=stop.is_set, timeout=30)):
                yield dict(event_values(row), kind='trade', aggregate=False)
        while not stop.is_set():
            frame = sock.recv()
            if frame is None:
                continue
            for row in source.decode_event(channel, frame):
                row = event_values(row)
                if channel == 'trades':
                    yield dict(row, kind='trade', aggregate=False)
                elif channel == 'book':
                    yield dict(row, kind='book', sequence=row['update_id'], previous=None,
                               action='snapshot', bid=row['bids'][0][0], ask=row['asks'][0][0])
                else:
                    yield dict(row, kind=channel)
    finally:
        sock.close()
