"""Protocol fixtures for the public event tape; no live endpoint required."""
from contextlib import contextmanager
import json
from unittest import TestCase
from unittest.mock import Mock, patch

from packages.contracts.market import InstrumentKey
from packages.marketdata.event_stream import Decoder, channels, stream, repair
from packages.marketdata.depth_stream import Depth

SPOT = InstrumentKey.from_pine('BINANCE:BTCUSDT')
PERP = InstrumentKey.from_pine('BINANCE:BTCUSDT.USDM')
BYBIT = InstrumentKey.from_pine('BYBIT:BTCUSDT.LINEAR')
OKX = InstrumentKey.from_pine('OKX:BTC-USDT-SWAP.SWAP')
SNAP = dict(lastUpdateId=5, bids=[['9', '3']], asks=[['11', '2']])


def bybit(update, kind='delta', bids=None):
    return dict(topic='orderbook.50.BTCUSDT', ts=123, type=kind, data=dict(
        s='BTCUSDT', u=update, seq=300 + update * 100, b=bids or [['9', '3']], a=[['11', '2']]))


def okx(previous, current, bids, asks, checksum=0):
    return dict(arg=dict(channel='books', instId=OKX.symbol),
                action='snapshot' if previous == -1 else 'update',
                data=[dict(bids=bids, asks=asks, ts='123', checksum=checksum, seqId=current, prevSeqId=previous)])


class DepthTests(TestCase):
    def test_spot_bridge_and_after_gap_require_fresh_snapshot(self):
        depth = Depth(SPOT)
        depth.seed(Mock(return_value=SNAP), None)
        frame = dict(e='depthUpdate', s=SPOT.symbol, E=100, b=[['10', '1']], a=[], U=4, u=5)
        self.assertIsNone(depth.apply(frame))
        self.assertEqual(depth.apply(dict(frame, U=5, u=7))['bid'], '10')
        self.assertEqual(depth.apply(dict(frame, U=8, u=9, b=[['10', '0']]))['bid'], '9')
        with self.assertRaisesRegex(ValueError, 'gap'):
            depth.apply(dict(frame, U=11, u=12))
        with self.assertRaisesRegex(ValueError, 'snapshot'):
            depth.apply(dict(frame, U=10, u=12))

    def test_futures_link_not_increment(self):
        depth = Depth(PERP)
        depth.seed(Mock(return_value=SNAP), None)
        frame = dict(e='depthUpdate', s=SPOT.symbol, E=100, b=[], a=[], U=3, u=5)
        self.assertEqual(depth.apply(frame)['sequence'], 5)
        self.assertEqual(depth.apply(dict(frame, pu=5, U=30, u=60))['previous'], 5)
        with self.assertRaisesRegex(ValueError, 'gap'):
            depth.apply(dict(frame, pu=6, U=61, u=90))

    def test_bybit_cross_sequence_can_jump_and_u_one_resets(self):
        decoder = Decoder(BYBIT, 'book')
        decoder.decode(bybit(42, 'snapshot', [['10', '9']]))
        self.assertEqual(decoder.decode(bybit(43))[0]['bid'], '10')
        self.assertEqual(decoder.decode(bybit(43)), ())
        self.assertEqual(decoder.decode(bybit(1))[0]['bid'], '9')
        with self.assertRaisesRegex(ValueError, 'gap'):
            decoder.decode(bybit(3))

    def test_okx_crc_zero_heartbeat_and_linked_maintenance_reset(self):
        depth = Decoder(OKX, 'book')
        frame = okx(-1, 150, SNAP['bids'], SNAP['asks'], 445392797)
        depth.decode(frame)
        self.assertFalse(depth.decode(okx(150, 150, [], [])))
        self.assertEqual(depth.decode(okx(150, 10, [['10', '1']], []))[0]['bid'], '10')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            depth.decode(okx(10, 11, [], [], 17))
        with self.assertRaisesRegex(ValueError, 'gap'):
            depth.decode(okx(11, 12, [], []))

    def test_invalid_images_are_quarantined(self):
        for bids in ([], [['11', '3']], [['9', '-1']], [['NaN', '1']], [['9', '1'], ['9.0', '1']]):
            with self.assertRaises(ValueError):
                Decoder(OKX, 'book').decode(okx(-1, 150, bids, SNAP['asks']))


class StreamTests(TestCase):
    def test_only_supported_venue_profiles(self):
        for key in ('MOEX:SBER', 'BYBIT:BTCUSDT.LINEAR.MARK', 'BINANCE:BTCUSDT.OPTION'):
            self.assertFalse(channels(InstrumentKey.from_pine(key)))
        self.assertFalse('funding' in channels(SPOT))
        self.assertIn('open_interest', channels(OKX))
        with self.assertRaisesRegex(ValueError, 'topic'):
            Decoder(BYBIT, 'trades').decode(dict(topic='publicTrade.ETHUSDT', data=[]))

    def test_liquidation_side_and_symbol_scope(self):
        by = Decoder(BYBIT, 'liquidations')
        event, = by.decode(dict(topic='allLiquidation.BTCUSDT',
                                data=[dict(s='BTCUSDT', T=100, S='Buy', v='10', p='3')]))
        self.assertEqual((event['side'], event['position']), ('sell', 'long'))
        ok = Decoder(OKX, 'liquidations')
        data = [dict(instId='ETH-USDT-SWAP'), dict(instId=OKX.symbol,
                details=[dict(side='buy', ts='100', bkPx='3', sz='1')])]
        event, = ok.decode(dict(arg=dict(channel='liquidation-orders', instType='SWAP'), data=data))
        self.assertEqual(event['quantity'], '1')
        order = dict(s=PERP.symbol, q='1', S='BUY', T=100, p='3')
        self.assertTrue(Decoder(PERP, 'liquidations').decode(dict(e='forceOrder', o=order))[0]['sampled'])

    def test_derivative_indicator_updates_keep_partial_snapshot(self):
        decoder = Decoder(BYBIT, 'premium')
        msg = dict(topic='tickers.BTCUSDT', ts=10, type='snapshot',
                   data=dict(symbol='BTCUSDT', markPrice='2', indexPrice='3'))
        decoder.decode(msg)
        new, = decoder.decode(dict(msg, type='delta', data=dict(symbol='BTCUSDT', markPrice='4')))
        self.assertEqual((new['mark'], new['index']), ('4', '3'))
        event, = Decoder(OKX, 'funding').decode(dict(arg=dict(channel='funding-rate', instId=OKX.symbol),
                 data=[dict(instId=OKX.symbol, ts='30', fundingTime='1000', fundingRate='-0.01')]))
        self.assertEqual((event['time_ms'], event['next_funding_ms']), (30, 1000))

    def test_gap_reconnect_replaces_old_book(self):
        batches = iter([[bybit(5, 'snapshot'), bybit(7)],
                        [bybit(40, 'snapshot', [['10', '2']])]])
        @contextmanager
        def connect(url, **settings):
            sock = Mock()
            sock.recv.side_effect = [json.dumps(msg) for msg in next(batches)]
            yield sock
        stop = Mock()
        stop.is_set.return_value = stop.wait.return_value = False
        feed = stream(BYBIT, 'book', stop, connector=connect)
        self.assertEqual(next(feed)['sequence'], 5)
        self.assertEqual(next(feed)['kind'], 'gap')
        self.assertEqual(next(feed)['bid'], '10')
        feed.close()

    def test_repair_deduplicates_trade_overlap(self):
        def trade(i):
            return dict(e='aggTrade', s=PERP.symbol, T=100, m=True, a=i, p='10', q='2')
        stop = Mock()
        stop.is_set.return_value = stop.wait.return_value = False
        batches = iter([[trade(1), trade(3)], [trade(3), trade(4)]])
        @contextmanager
        def connect(url, **settings):
            sock = Mock()
            sock.recv.side_effect = [json.dumps(msg) for msg in next(batches)]
            yield sock
        with patch('packages.marketdata.event_stream.adapter') as adapter:
            adapter.return_value.transport.return_value = [trade(1), trade(2), trade(3)]
            feed = stream(PERP, 'trades', stop, connector=connect)
            self.assertEqual(next(feed)['trade_id'], '1')
            self.assertEqual(next(feed)['kind'], 'gap')
            self.assertEqual([next(feed)['trade_id'] for _ in range(3)], ['2', '3', '4'])
            feed.close()
            self.assertEqual(repair(OKX, None), ())

    def test_bounded_retries_and_stop(self):
        stop = Mock()
        stop.is_set.return_value = stop.wait.return_value = False
        feed = stream(SPOT, 'book', stop, connector=Mock(side_effect=OSError('disconnected')))
        for _ in range(8):
            self.assertEqual(next(feed)['kind'], 'gap')
        with self.assertRaises(OSError):
            next(feed)
        stop.wait.return_value = True
        self.assertEqual(len(list(stream(SPOT, 'book', stop, connector=Mock(side_effect=OSError())))), 1)
