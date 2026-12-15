"""Offline contract cases for OKX V5 and Bybit V5 public feeds."""

import unittest

from packages.contracts.market import HistoryRequest, InstrumentKey
from packages.marketdata import bybit_venue, okx_venue
from packages.marketdata.transport import RequestControl


def bybit(rows, market='linear', symbol='BTCUSDT', **fields):
    return {'retCode': 0, 'result': dict(category=market, symbol=symbol, list=rows, **fields)}


def okx(rows):
    return {'code': '0', 'data': rows}


class Replay:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = []

    def __call__(self, path, params, *, control):
        self.calls.append((path, params))
        return next(self.responses)


BYBIT = InstrumentKey('bybit', 'linear', 'BTCUSDT')
OKX = InstrumentKey('okx', 'swap', 'BTC-USDT-SWAP')
BY_ROW = ['0', '10', '13', '9', '12', '30', '317']
OK_ROW = [*BY_ROW, '317', '1']


class VenueTests(unittest.TestCase):
    def test_reverse_bounded_windows_and_resume(self):
        second = 500 * 60000
        replay = Replay(bybit([['60000', *BY_ROW[1:]], BY_ROW]), bybit([[str(second), *BY_ROW[1:]]]))
        adapter = bybit_venue.Adapter(BYBIT, replay)
        request = HistoryRequest(BYBIT, '1', 0, second + 60000)
        first = next(adapter.pages(request, as_of=request.end_ms))
        self.assertEqual([x.time for x in first.bars], [0, 60000])
        self.assertEqual(first.stop_ms, second)
        rest, = adapter.pages(request, start=first.stop_ms, as_of=request.end_ms)
        self.assertEqual(rest.bars[0].time, second)
        self.assertEqual(replay.calls[0][1]['end'], second - 1)
        self.assertEqual(replay.calls[1][1]['start'], second)

    def test_okx_exclusive_bounds_and_unconfirmed(self):
        replay = Replay(okx([['120000', *OK_ROW[1:-1], '0'], ['60000', *OK_ROW[1:]]]))
        adapter = okx_venue.Adapter(OKX, replay)
        page, = adapter.pages(HistoryRequest(OKX, '1', 1, 180000), as_of=180000)
        self.assertEqual([x.time for x in page.bars], [60000])
        self.assertEqual(replay.calls[0][1], dict(before=0, after=180000, bar='1m', limit=100,
                                                  instId=OKX.symbol))
        self.assertEqual(adapter.subscription('D')[1]['args'][0]['channel'], 'candle1Dutc')

    def test_index_and_mark_have_no_volume(self):
        index = InstrumentKey('okx', 'swap', OKX.symbol, 'index')
        replay = Replay(okx([[*OK_ROW[:5], '1']]))
        adapter = okx_venue.Adapter(index, replay)
        page, = adapter.pages(HistoryRequest(index, '1', 0, 60000), as_of=60000)
        self.assertIsNone(page.bars[0].volume)
        self.assertEqual(replay.calls[0][1]['instId'], 'BTC-USDT')
        self.assertEqual(replay.calls[0][0], '/api/v5/market/history-index-candles')
        key = InstrumentKey('bybit', 'linear', BYBIT.symbol, 'mark')
        adapter = bybit_venue.Adapter(key, Replay(bybit([BY_ROW[:5]])))
        page, = adapter.pages(HistoryRequest(key, '1', 0, 60000), as_of=60000)
        self.assertIsNone(page.bars[0].volume)
        with self.assertRaises(ValueError):
            adapter.subscription('1')

    def test_invalid_pages_fail_and_cancel_before_io(self):
        request = HistoryRequest(BYBIT, '1', 0, 60000)
        for response in (bybit([BY_ROW, BY_ROW]), bybit([['1', *BY_ROW[1:]]]),
                         bybit([['0', 'NaN', *BY_ROW[2:]]]), bybit([], symbol='X'),
                         {'retCode': 1}, bybit([BY_ROW[:-1]])):
            with self.subTest(response=response), self.assertRaises(ValueError):
                list(bybit_venue.Adapter(BYBIT, Replay(response)).pages(request, as_of=60000))
        with self.assertRaises(InterruptedError):
            list(bybit_venue.Adapter(BYBIT, Replay()).pages(request, as_of=60000,
                                                           control=RequestControl(cancelled=lambda: True)))

    def test_discovery_and_cursor(self):
        row = dict(symbol='BTCUSDT', status='Trading', baseCoin='BTC', quoteCoin='USDT',
                   lotSizeFilter={'qtyStep': '0.010'}, priceFilter={'tickSize': '0.10'})
        clock = {'retCode': 0, 'result': {'timeNano': '123000000'}}
        first = bybit([row], nextPageCursor='abc')
        replay = Replay(clock, first, bybit([dict(row, symbol='ETHUSDT', baseCoin='ETH')]))
        a, b = bybit_venue.Adapter(BYBIT, replay).discover()
        self.assertEqual((a.observed_at, a.tick_size, b.base_asset), (123, '0.1', 'ETH'))
        self.assertEqual(replay.calls[-1][1]['cursor'], 'abc')
        with self.assertRaises(ValueError):
            bybit_venue.Adapter(BYBIT, Replay(clock, first, bybit([], nextPageCursor='abc'))).discover()
        swap = dict(instId=OKX.symbol, instType='SWAP', uly='BTC-USDT', state='live',
                    tickSz='0.1', lotSz='1')
        metadata = okx_venue.Adapter(OKX, Replay(okx([dict(ts='45')]), okx([swap]))).metadata()
        self.assertEqual((metadata.base_asset, metadata.quote_asset, metadata.status), ('BTC', 'USDT', 'LIVE'))

    def test_websocket_routing_and_finality(self):
        adapter = bybit_venue.Adapter(BYBIT, Replay())
        row = dict(start=0, end=59999, interval='1', confirm=True, open='10', high='13', low='9',
                   close='12', volume='30')
        msg = dict(type='snapshot', ts=60001, topic='kline.1.BTCUSDT', data=[row])
        bar, = adapter.decode(msg, '1', 60002)
        self.assertTrue(bar.closed)
        self.assertEqual(bar.exchange_event_time, 60001)
        with self.assertRaises(ValueError):
            adapter.decode(msg, '5', 60002)
        adapter = okx_venue.Adapter(OKX, Replay())
        arg = adapter.subscription('1')[1]['args'][0]
        self.assertEqual(adapter.decode(dict(event='subscribe', arg=arg), '1', 10), ())
        bar, = adapter.decode(dict(arg=arg, data=[OK_ROW]), '1', 60003)
        self.assertEqual(bar.close, 12.0)
        with self.assertRaises(ValueError):
            adapter.decode(dict(arg=arg, data=[OK_ROW]), '1', 1000)

    def test_public_snapshots_and_cross_symbol_rejection(self):
        depth = dict(ts=45, s=BYBIT.symbol, u=91, b=[['2', '4']], a=[['3', '4']])
        replay = Replay({'retCode': 0, 'result': depth},
                        bybit([dict(fundingRate='-0.01', fundingRateTimestamp='44')]),
                        bybit([dict(timestamp='12', openInterest='30')]))
        adapter = bybit_venue.Adapter(BYBIT, replay)
        self.assertEqual(adapter.events('book')[0]['asks'], [[3.0, 4.0]])
        self.assertEqual(adapter.events('funding')[0]['rate'], -0.01)
        self.assertEqual(adapter.events('open_interest')[0]['open_interest'], 30)
        row = dict(instId=OKX.symbol, ts='444', tradeId='1', px='30', sz='1', side='buy')
        adapter = okx_venue.Adapter(OKX, Replay(okx([row]), okx([dict(row, instId='ETH-USDT')])))
        self.assertEqual(adapter.events('trades')[0]['time_ms'], 444)
        with self.assertRaises(ValueError):
            adapter.events('trades')


    def test_option_underlying_and_linear_family_are_distinct(self):
        option = InstrumentKey('okx', 'option', 'SOL-USD_UM-261215-48-C')
        row = dict(instId=option.symbol, instType='OPTION', uly='SOL-USD', instFamily='SOL-USD_UM',
                   state='live', tickSz='0.1', lotSz='1')
        clock = okx([dict(ts='15')])
        greeks = dict(instId=option.symbol, ts='16', markVol='0.4',
                      gammaBS='0.02', deltaBS='0.5', vegaBS='1', thetaBS='-0.01')
        replay = Replay(clock, okx([['SOL-USD']]), okx([row]), clock, okx([row]), okx([greeks]))
        adapter = okx_venue.Adapter(option, replay)
        metadata, = adapter.discover()
        self.assertEqual(adapter.metadata(), metadata)
        self.assertEqual(replay.calls[2][1]['uly'], 'SOL-USD')
        self.assertEqual(replay.calls[4][1]['instFamily'], 'SOL-USD_UM')
        self.assertEqual(adapter.events('options')[0]['theta'], -0.01)

    def test_bybit_option_only_has_mark_history(self):
        symbol = 'BTC-24SEP27-35000-P-USDT'
        primary = InstrumentKey('bybit', 'option', symbol)
        unsupported = bybit_venue.Adapter(primary, Replay())
        with self.assertRaises(ValueError):
            unsupported.subscription('1')
        key = InstrumentKey('bybit', 'option', symbol, 'mark')
        replay = Replay(bybit([BY_ROW[:5]], 'option', symbol))
        adapter = bybit_venue.Adapter(key, replay)
        page, = adapter.pages(HistoryRequest(key, '1', 0, 60000), as_of=60000)
        self.assertIsNone(page.bars[0].volume)
        self.assertEqual(replay.calls[0][0], '/v5/market/mark-price-kline')
