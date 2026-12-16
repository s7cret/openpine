"""Cancellable public event subscriptions. A restart always produces a visible gap."""
from collections import OrderedDict
import json
import time
from urllib.parse import quote

from packages.contracts.market import InstrumentKey
from packages.contracts.wire import loads
from ._asian import stamp
from .binance_venue import PREFIX, WS
from .depth_stream import Depth, amount, sequence
from .registry import adapter
from .transport import RequestControl

_BOOK_TAPE = ('trades', 'book')
_DERIVATIVES = _BOOK_TAPE + ('premium', 'liquidations')
_BYBIT = {'trades': 'publicTrade', 'book': 'orderbook.50', 'liquidations': 'allLiquidation',
          'premium': 'tickers', 'open_interest': 'tickers'}
_OKX = {'trades': 'trades', 'book': 'books', 'premium': 'mark-price', 'funding': 'funding-rate',
        'liquidations': 'liquidation-orders', 'open_interest': 'open-interest'}


def channels(key):
    if type(key) is InstrumentKey and key.price_kind=='trade':
        from .registry import module
        provider=module(key.exchange)
        if hasattr(provider,'STREAMS'):return provider.STREAMS.get(key.market,())
    if type(key) is InstrumentKey and key.exchange=='deribit' and key.price_kind=='trade':
        return ('trades','book')
    if (type(key) is not InstrumentKey or key.price_kind != 'trade'
            or key.exchange not in ('binance', 'bybit', 'okx') or key.market == 'option'):
        return ()
    from .registry import live_frames
    extra=('candles_1',) if '1' in live_frames(key.exchange,key.market) else ()
    if key.market == 'spot':
        return _BOOK_TAPE+extra
    if key.exchange == 'binance':
        return _DERIVATIVES+extra
    return _DERIVATIVES + extra + ('open_interest',) + (('funding',) if key.market == 'swap' else ())


def subscription(key, channel):
    if key.exchange=='deribit':
        from .deribit_stream import subscription as derivative_subscription
        return derivative_subscription(key,channel)
    if channel not in channels(key):
        raise ValueError('Unsupported public event subscription.')
    if channel=='candles_1':return adapter(key).subscription('1')
    if key.exchange == 'binance':
        root = WS[key.market]
        if channel == 'book':
            root = root.replace('/market/ws/', '/public/ws/')
        name = {'trades': 'trade' if key.market == 'spot' else 'aggTrade',
                'book': 'depth@100ms', 'premium': 'markPrice@1s', 'liquidations': 'forceOrder'}[channel]
        return root + quote(key.symbol.lower(), safe='') + '@' + name, None
    if key.exchange == 'bybit':
        url = 'wss://stream.bybit.com/v5/public/' + key.market
        arg = _BYBIT[channel] + '.' + key.symbol
    else:
        url = 'wss://ws.okx.com/ws/v5/public'
        arg = {'channel': _OKX[channel]}
        if channel == 'liquidations':
            arg['instType'] = key.market.upper()
        else:
            arg['instId'] = key.symbol
    return url, dict(op='subscribe', args=[arg])


def _side(value):
    if type(value) is not str or value.lower() not in ('buy', 'sell'):
        raise ValueError('Invalid event side.')
    return value.lower()


def _trade(when, identifier, px, qty, side, aggregate=False):
    if type(identifier) is not str or not 1 <= len(identifier) <= 128:
        raise ValueError('Invalid trade ID.')
    return dict(kind='trade', time_ms=stamp(when), trade_id=identifier, price=amount(px),
                quantity=amount(qty), side=_side(side), aggregate=aggregate)


def _binance_trade(row, aggregate):
    if type(row['m']) is not bool:
        raise ValueError('Invalid maker flag.')
    return _trade(row['T'], str(sequence(row['a' if aggregate else 't'])), row['p'], row['q'],
                  'sell' if row['m'] else 'buy', aggregate)


def _liquidation(when, price, quantity, side, price_kind, **extra):
    return dict(kind='liquidation', time_ms=stamp(when), price=amount(price),
                quantity=amount(quantity), side=_side(side), price_kind=price_kind, **extra)


def _binance(key, channel, frame):
    if channel == 'liquidations':
        order = frame['o']
        if frame['e'] != 'forceOrder' or order['s'] != key.symbol:
            raise ValueError('Wrong liquidation order.')
        # Binance samples the most recent order per reporting interval.
        return _liquidation(order['T'], order['p'], order['q'], order['S'], 'order', sampled=True)
    if frame['s'] != key.symbol:
        raise ValueError('Wrong Binance symbol.')
    if channel == 'trades':
        aggregate = key.market != 'spot'
        if frame['e'] != ('aggTrade' if aggregate else 'trade'):
            raise ValueError('Wrong Binance trade stream.')
        return _binance_trade(frame, aggregate)
    if frame['e'] != 'markPriceUpdate':
        raise ValueError('Wrong mark price stream.')
    row = dict(kind='premium', time_ms=stamp(frame['E']), mark=amount(frame['p']), index=amount(frame['i']))
    if frame.get('r'):
        row.update(indicative_rate=amount(frame['r'], signed=True, zero=True), next_funding_ms=stamp(frame['T']))
    return row


class Decoder:
    def __init__(self, key, channel):
        self.key, self.channel = key, channel
        _, request = subscription(key, channel)
        self.topic = request['args'][0] if request else None
        self.depth = Depth(key)
        self.ticker = {}

    def decode(self, frame):
        if type(frame) is not dict:
            raise ValueError('Expected public event frame.')
        if self.key.exchange == 'bybit':
            if frame.get('op') in ('subscribe', 'ping') and frame.get('success') is True:
                return ()
            if frame.get('topic') != self.topic:
                raise ValueError('Unexpected Bybit topic.')
        if self.key.exchange == 'okx':
            if frame.get('arg') != self.topic:
                raise ValueError('Unexpected OKX channel.')
            if frame.get('event') == 'subscribe':
                return ()
        if self.channel == 'book':
            event = self.depth.apply(frame)
            return (event,) if event else ()
        if self.key.exchange == 'binance':
            return (_binance(self.key, self.channel, frame),)
        if self.key.exchange == 'bybit' and self.channel in ('premium', 'open_interest'):
            return self._ticker(frame)
        if type(frame['data']) is not list or len(frame['data']) > 2000:
            raise ValueError('Invalid event batch.')
        return tuple(self._rows(frame['data']))

    def _ticker(self, frame):
        data = frame['data']
        if data['symbol'] != self.key.symbol or frame['type'] not in ('snapshot', 'delta'):
            raise ValueError('Invalid ticker.')
        if frame['type'] == 'snapshot':
            self.ticker.clear()
        elif not self.ticker:
            raise ValueError('Missing ticker snapshot.')
        self.ticker.update(data)
        if self.channel == 'open_interest':
            if not data.get('openInterest'):
                return ()
            return (dict(kind='open_interest', time_ms=stamp(frame['ts']),
                         open_interest=amount(data['openInterest'], zero=True)),)
        if not any(k in data for k in ('markPrice', 'indexPrice', 'fundingRate', 'nextFundingTime')):
            return ()
        row = dict(kind='premium', time_ms=stamp(frame['ts']), mark=amount(self.ticker['markPrice']),
                   index=amount(self.ticker['indexPrice']))
        if self.ticker.get('fundingRate'):
            row.update(indicative_rate=amount(self.ticker['fundingRate'], zero=True, signed=True),
                       next_funding_ms=stamp(self.ticker['nextFundingTime']))
        return (row,)

    def _rows(self, rows):
        for row in rows:
            if self.key.exchange == 'bybit':
                if row['s'] != self.key.symbol:
                    raise ValueError('Wrong Bybit instrument.')
                if self.channel == 'trades':
                    yield _trade(row['T'], row['i'], row['p'], row['v'], row['S'])
                else:
                    # Bybit publishes the position direction, not the closing order direction.
                    position = 'long' if _side(row['S']) == 'buy' else 'short'
                    yield _liquidation(row['T'], row['p'], row['v'],
                                       'sell' if position == 'long' else 'buy', 'bankruptcy', position=position)
            elif self.channel == 'liquidations':
                if row['instId'] == self.key.symbol:
                    for part in row['details']:
                        yield _liquidation(part['ts'], part['bkPx'], part['sz'], part['side'], 'bankruptcy')
            elif row['instId'] != self.key.symbol:
                raise ValueError('Wrong OKX instrument.')
            elif self.channel == 'trades':
                yield _trade(row['ts'], row['tradeId'], row['px'], row['sz'], row['side'], True)
            elif self.channel == 'premium':
                yield dict(kind='premium', time_ms=stamp(row['ts']), mark=amount(row['markPx']))
            elif self.channel == 'open_interest':
                yield dict(kind='open_interest', time_ms=stamp(row['ts']), open_interest=amount(row['oi'], zero=True))
            else:
                yield dict(kind='funding', time_ms=stamp(row['ts']),
                           indicative_rate=amount(row['fundingRate'], signed=True, zero=True),
                           next_funding_ms=stamp(row['fundingTime']))


def repair(key, control):
    """Recent public REST overlap, with no completeness claim across a disconnect."""
    source = adapter(key)
    if key.exchange == 'binance' and key.market != 'spot':
        rows = source.transport(PREFIX[key.market] + 'aggTrades', {'symbol': key.symbol, 'limit': 100}, control=control)
        if type(rows) is not list or len(rows) > 100:
            raise ValueError('Invalid aggregate trade batch.')
        return tuple(_binance_trade(row, True) for row in rows)
    # OKX public trades WS aggregates executions, so REST prints cannot fill its gaps.
    if key.exchange == 'okx':
        return ()
    result = []
    for item in source.events('trades', control):
        result.append(_trade(item['time_ms'], item['trade_id'], format_decimal(item['price']),
                             format_decimal(item['quantity']), item['side']))
    return tuple(result)


def format_decimal(value):
    from decimal import Decimal
    return format(Decimal(str(value)), 'f')


def _frames(socket, key, stop):
    ping = time.monotonic()
    while not stop.is_set():
        if key.exchange != 'binance' and time.monotonic() - ping >= 15:
            socket.send('ping' if key.exchange == 'okx' else '{"op":"ping"}')
            ping = time.monotonic()
        try:
            raw = socket.recv(timeout=.5)
        except TimeoutError:
            continue
        if raw != 'pong':
            yield loads(raw, max_bytes=2**20)


def _connection(key, channel, stop, resume, connector):
    from .registry import module
    provider=module(key.exchange)
    if hasattr(provider,'connection'):
        yield from provider.connection(key,channel,stop,resume,connector)
        return
    if key.exchange=='deribit':
        from .deribit_stream import connection
        yield from connection(key,channel,stop,resume,connector)
        return
    url, request = subscription(key, channel)
    decoder = Decoder(key, channel) if channel!='candles_1' else None
    control = RequestControl(cancelled=stop.is_set, timeout=30)
    with connector(url, open_timeout=8, close_timeout=2, ping_interval=20, ping_timeout=15,
                   max_size=2**20, max_queue=32, compression=None) as socket:
        if request:
            socket.send(json.dumps(request))
        if resume and channel == 'trades':
            yield from repair(key, control)
        for frame in _frames(socket, key, stop):
            if key.exchange == 'binance' and channel == 'book' and decoder.depth.anchor is None:
                decoder.depth.seed(adapter(key).transport, control)
            if channel=='candles_1':
                from .multiplex import Target
                yield from Target(key,channel,control).rows(frame,control)
            else:yield from decoder.decode(frame)


def stream(key, channel, stop, *, connector=None):
    """Open one feed. Every reconnect resets depth and deduplicates recent tape IDs."""
    from .registry import module
    provider=module(key.exchange)
    if hasattr(provider,'stream'):
        if channel not in channels(key):raise ValueError('Unsupported stream.')
        yield from provider.stream(key,channel,stop)
        return
    from websockets.exceptions import WebSocketException
    from websockets.sync.client import connect
    if hasattr(provider,'connection'):
        if channel not in channels(key):raise ValueError('Unsupported stream.')
    else:subscription(key,channel)
    failures = 0
    seen = OrderedDict()
    resume = False
    last_id = None
    while not stop.is_set():
        started = time.monotonic()
        try:
            for event in _connection(key, channel, stop, resume, connector or connect):
                if stop.is_set():
                    return
                if channel == 'trades':
                    trade_id = event['trade_id']
                    signature = (event['time_ms'], event['side'], event['price'], event['quantity'])
                    if trade_id in seen:
                        if signature != seen[trade_id]:
                            # Pass possible revisions to the hub for decimal comparison and quarantine.
                            yield event
                        continue
                    if key.exchange == 'binance':
                        current = int(trade_id)
                        if last_id is not None:
                            if current <= last_id:
                                continue
                            if current > last_id + 1 and not resume:
                                raise ValueError('Binance trade gap.')
                        last_id = current
                    seen[trade_id] = signature
                    if len(seen) > 8192:
                        seen.popitem(last=False)
                resume = False
                yield event
            return
        except (OSError, WebSocketException, TimeoutError, ValueError, KeyError, TypeError, IndexError) as error:
            if stop.is_set():
                return
            failures = 1 if time.monotonic() - started > 60 else failures + 1
            yield dict(kind='gap', time_ms=time.time_ns() // 1000000, reason=str(error)[:256])
            if failures >= 8:
                raise OSError('Venue event reconnect budget exhausted.') from error
            resume = True
            if stop.wait(min(30, .5 * 2**(failures - 1))):
                return
