"""Exercise the actual pooled wire loop with scripted venue frames."""
from contextlib import contextmanager
import json
from queue import Empty, Queue
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from apps.openpine.event_hub import EventHub
from packages.contracts.market import InstrumentKey
from packages.marketdata.pool import supported


class Wire:
    def __init__(self):
        self.commands = Queue()
        self.frames = Queue()
        self.opens = []

    @contextmanager
    def connect(self, url, **options):
        self.opens.append(url)
        yield self

    def send(self, data):
        self.commands.put(json.loads(data))

    def recv(self, timeout):
        try:
            frame = self.frames.get(timeout=timeout)
        except Empty:
            raise TimeoutError from None
        if isinstance(frame, Exception):
            raise frame
        return json.dumps(frame)


class PoolTests(unittest.TestCase):
    def setUp(self):
        self.rows = []
        self.wire = Wire()
        db = SimpleNamespace(execute=lambda *args: ())
        history = SimpleNamespace(event_store=lambda: self, manager=SimpleNamespace(db=db))
        self.hub = EventHub(history, connector=self.wire.connect)
        self.addCleanup(self.hub.close)

    def save(self, key, channel, rows, stamp):
        self.rows.extend((key.symbol, row) for row in rows)
        return dict(inserted=len(rows), duplicates=0)

    def wait(self, count):
        deadline = time.monotonic()+5
        while len(self.rows) < count and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertEqual(len(self.rows), count, self.hub.status())

    def subscribe(self, venue, name):
        key = InstrumentKey(venue, 'spot', name)
        return self.hub.subscribe(key, 'trades')['subscription']

    def test_binance_shared_reconnect_and_retire(self):
        first = self.subscribe('binance', 'BTCUSDT')
        second = self.subscribe('binance', 'BTCUSDT')
        self.subscribe('binance', 'ETHUSDT')
        command = self.wire.commands.get(timeout=3)
        self.assertEqual(command['params'], ['btcusdt@trade', 'ethusdt@trade'])
        self.assertEqual(self.wire.opens, ['wss://stream.binance.com:9443/ws'])
        event = dict(s='BTCUSDT', e='trade', T=1, t=1, m=True, p='12', q='2')
        self.wire.frames.put(dict(id=1, result=None))
        self.wire.frames.put(event)
        self.wait(1)
        with patch('packages.marketdata.pool.repair', return_value=()) as repair:
            self.wire.frames.put(dict(event, t=3))
            self.assertEqual(self.wire.commands.get(timeout=5), command)
            self.wire.frames.put(dict(event, s='ETHUSDT'))
            self.wait(4)
            self.assertEqual(repair.call_count, 2)
        self.assertEqual([x['gaps'] for x in self.hub.status()], [1, 1])
        self.assertEqual(self.rows[-1][0], 'ETHUSDT')
        self.hub.unsubscribe(first)
        self.assertTrue(self.wire.commands.empty())
        self.hub.unsubscribe(second)
        self.assertEqual(self.wire.commands.get(timeout=3)['method'], 'UNSUBSCRIBE')
        self.assertEqual(len(self.wire.opens), 2)

    def test_bybit_chunks_and_routing(self):
        for i in range(11):
            self.subscribe('bybit', 'TEST'+str(i))
        for size in (10, 1):
            self.assertEqual(len(self.wire.commands.get(timeout=3)['args']), size)
        self.wire.frames.put(dict(topic='publicTrade.TEST10',
                                  data=[dict(s='TEST10', T=1, i='1', p='3', v='2', S='Buy')]))
        self.wait(1)
        self.assertEqual(self.rows[0][0], 'TEST10')
        self.assertEqual(len(self.wire.opens), 1)

    def test_okx_routing_and_limits(self):
        self.subscribe('okx', 'BTC-USDT')
        self.subscribe('okx', 'ETH-USDT')
        arg = self.wire.commands.get(timeout=3)['args'][1]
        self.assertEqual(arg, dict(channel='trades', instId='ETH-USDT'))
        self.wire.frames.put(dict(event='subscribe', arg=arg))
        self.wire.frames.put(dict(arg=arg, data=[dict(instId='ETH-USDT', ts='1', tradeId='1',
                                                      px='2', sz='1', side='sell')]))
        self.wait(1)
        self.assertEqual(self.rows[0][0], 'ETH-USDT')
        self.assertFalse(supported(InstrumentKey('okx', 'spot', 'ETH-USDT'), 'book'))
        for _ in range(4998):
            self.subscribe('okx', 'BTC-USDT')
        with self.assertRaises(ValueError):
            self.subscribe('okx', 'BTC-USDT')

    def test_queue_overflow_fails_only_one_member(self):
        started = threading.Event()
        release = threading.Event()
        original = self.save

        def slow(*args):
            started.set()
            release.wait(5)
            return original(*args)

        self.save = slow
        self.subscribe('binance', 'BTCUSDT')
        self.subscribe('binance', 'ETHUSDT')
        event = dict(s='BTCUSDT', e='trade', T=1, t=1, m=True, p='12', q='2')
        self.wire.frames.put(event)
        self.assertTrue(started.wait(5))
        for i in range(2, 260):
            self.wire.frames.put(dict(event, t=i))
        self.wire.frames.put(dict(event, s='ETHUSDT'))
        deadline = time.monotonic()+4
        while not self.hub.status()[1]['queued'] and time.monotonic()<deadline:
            time.sleep(.01)
        release.set()
        self.wait(258)
        first, second = self.hub.status()
        self.assertEqual((first['status'], first['high_water']), ('failed', 256))
        self.assertEqual(second['written'], 1)
