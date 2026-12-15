"""Spot trade multiplexing. Each socket owns its wire subscriptions and decoders."""
import json
import threading
import time

from packages.contracts.wire import loads
from .event_stream import Decoder, repair, subscription
from .transport import RequestControl


def supported(key, channel):
    return (channel == 'trades' and key.market == 'spot'
            and key.exchange in ('binance', 'bybit', 'okx'))


class Admission:
    """Space connection attempts across all shards of a venue in this coordinator."""
    def __init__(self):
        self.lock = threading.Lock()
        self.next_open = {}

    def wait(self, exchange, stop):
        while not stop.is_set():
            with self.lock:
                now = time.monotonic()
                delay = self.next_open.get(exchange, 0) - now
                if delay <= 0:
                    self.next_open[exchange] = now + (1.1 if exchange == 'binance' else .5)
                    return True
            stop.wait(delay)
        return False


def request(exchange, operation, keys, number):
    if exchange == 'binance':
        return dict(method=operation.upper(), params=[k.symbol.lower()+'@trade' for k in keys], id=number)
    return dict(op=operation, args=[subscription(key, 'trades')[1]['args'][0] for key in keys])


def symbol(exchange, frame):
    if exchange == 'binance':
        if 'result' in frame and frame['result'] is None:
            return None
        return frame['s']
    if exchange == 'bybit':
        if frame.get('success') is True and frame.get('op') in ('ping', 'subscribe', 'unsubscribe'):
            return None
        return frame['topic'].removeprefix('publicTrade.')
    if frame.get('event') in ('subscribe', 'unsubscribe'):
        return None
    if 'event' in frame:
        raise ValueError('OKX subscription error.')
    return frame['arg']['instId']


class Pool:
    def __init__(self, exchange, connector, admission):
        self.exchange = exchange
        self.connector = connector
        self.admission = admission
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.members = {}
        self.reader = threading.Thread(target=self.run, name='spot-trades-'+exchange, daemon=True)

    def targets(self):
        with self.lock:
            return {k: v for k, v in self.members.items() if not v.stop.is_set()}

    def add(self, sink):
        with self.lock:
            if len(self.members) >= 50 or self.stop.is_set():
                return False
            self.members[sink.key.symbol] = sink
            if len(self.members) == 1:
                self.reader.start()
            return True

    def remove(self, sink):
        with self.lock:
            del self.members[sink.key.symbol]
            if self.members:
                return False
            self.stop.set()
        self.reader.join(15)
        if self.reader.is_alive():
            raise TimeoutError('Pooled stream did not stop.')
        return True

    def run(self):
        failures = 0
        while not self.stop.wait(.1):
            targets = self.targets()
            if not targets:
                continue
            if not self.admission.wait(self.exchange, self.stop):
                return
            started = time.monotonic()
            try:
                self.connection(next(iter(targets.values())).key, failures > 0)
            except Exception as error:
                if self.stop.is_set():
                    return
                failures = 1 if time.monotonic()-started > 60 else failures+1
                for sink in self.targets().values():
                    sink.push(dict(kind='gap', time_ms=time.time_ns()//1000000, reason=str(error)[:256]))
                if failures >= 8:
                    with self.lock:
                        self.stop.set()
                        for sink in self.members.values():
                            sink.fail(OSError('Venue event reconnect budget exhausted.'))
                    return
                self.stop.wait(min(30, .5 * 2**(failures-1)))

    def connection(self, key, resume):
        from websockets.sync.client import connect
        url = subscription(key, 'trades')[0]
        if self.exchange == 'binance':
            url = url.rsplit('/', 1)[0]
        with (self.connector or connect)(url, open_timeout=8, close_timeout=2, ping_interval=20,
                                        ping_timeout=15, max_size=2**20, max_queue=32, compression=None) as ws:
            active = {}
            pending = self.targets() if resume else {}
            control = RequestControl(cancelled=self.stop.is_set, timeout=10)
            count = 0
            next_send = 0
            ping = time.monotonic()
            while not self.stop.is_set():
                now = time.monotonic()
                if now >= next_send:
                    desired = self.targets()
                    if not desired:
                        return
                    removed = [name for name in active if desired.get(name) is not active[name][0]]
                    added = [name for name in desired if name not in active]
                    names = (removed or added)[:10 if self.exchange == 'bybit' else 50]
                    if names:
                        count += 1
                        if self.exchange == 'okx' and count > 480:
                            raise OSError('OKX subscription request limit.')
                        if removed:
                            keys = [active.pop(name)[0].key for name in names]
                        else:
                            keys = [desired[name].key for name in names]
                            for name, item in zip(names, keys):
                                active[name] = (desired[name], Decoder(item, 'trades'), None)
                        ws.send(json.dumps(request(self.exchange, 'unsubscribe' if removed else 'subscribe',
                                                   keys, count)))
                        next_send = now + .4
                        for name in names:
                            if not removed and pending.pop(name, None) is desired[name]:
                                try:
                                    for row in repair(desired[name].key, control):
                                        desired[name].push(row)
                                except Exception as error:
                                    desired[name].push(dict(kind='gap', time_ms=time.time_ns()//1000000,
                                                            reason='repair: '+str(error)[:200]))
                if self.exchange != 'binance' and now-ping >= 15:
                    ws.send('ping' if self.exchange == 'okx' else '{"op":"ping"}')
                    ping = now
                try:
                    raw = ws.recv(timeout=.1)
                except TimeoutError:
                    continue
                if raw == 'pong':
                    continue
                frame = loads(raw, max_bytes=2**20)
                name = symbol(self.exchange, frame)
                if name is None or name not in active:
                    continue
                sink, decoder, last = active[name]
                for row in decoder.decode(frame):
                    if self.exchange == 'binance':
                        current = int(row['trade_id'])
                        if last is not None and current > last+1:
                            raise ValueError('Binance trade gap.')
                        active[name] = sink, decoder, max(current, last or 0)
                    sink.push(row)
