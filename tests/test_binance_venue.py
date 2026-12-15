"""Offline Binance futures and options API protocol checks."""

import unittest

from packages.contracts.market import HistoryRequest, InstrumentKey
from packages.marketdata.binance_venue import Adapter


class BinanceVenueTests(unittest.TestCase):
    def setUp(self):
        self.payload = {}
        self.calls = []
        self.usd = InstrumentKey('binance', 'usdm', 'BTCUSDT')
        self.coin = InstrumentKey('binance', 'coinm', 'BTCUSD_PERP')
        self.option = InstrumentKey('binance', 'option', 'BTC-220815-50000-C')
        self.bar = [0, '10', '13', '9', '12', '3', 59999, '0', 5, '0', '0', '0']

    def transport(self, path, params, *, control):
        self.calls.append((path, params))
        return {'serverTime': 60001} if path.endswith('/time') else self.payload[path]

    def test_derivative_metadata(self):
        filters = [{'filterType': 'PRICE_FILTER', 'tickSize': '0.010'},
                   {'filterType': 'LOT_SIZE', 'stepSize': '1.0'}]
        self.payload['/dapi/v1/exchangeInfo'] = {'symbols': [
            dict(symbol=self.coin.symbol, baseAsset='BTC', quoteAsset='USD',
                 contractStatus='TRADING', filters=filters)]}
        meta = Adapter(self.coin, self.transport).metadata()
        self.assertEqual((meta.tick_size, meta.quantity_step, meta.base_asset), ('0.01', '1', 'BTC'))
        self.payload['/eapi/v1/exchangeInfo'] = {
            'optionContracts': [dict(underlying='BTCUSDT', baseAsset='BTC')],
            'optionSymbols': [dict(symbol=self.option.symbol, underlying='BTCUSDT', status='TRADING',
                                   quoteAsset='USDT', filters=[dict(filters[0], stepSize='0.1')])]}
        self.assertEqual(Adapter(self.option, self.transport).metadata().quantity_step, '0.1')

    def test_window_limit_and_closed_only(self):
        def transport(path, params, *, control):
            self.assertEqual(path, '/dapi/v1/klines')
            self.assertLessEqual(params['endTime'] - params['startTime'], 500 * 60000 - 1)
            return [self.bar] if params['startTime'] == 0 else []
        end = 501 * 60000 + 500
        request = HistoryRequest(self.coin, '1', 0, end)
        pages = list(Adapter(self.coin, transport).pages(request, as_of=end))
        self.assertEqual([(p.start_ms, p.stop_ms) for p in pages], [(0, 30000000), (30000000, 30060000)])
        self.assertEqual(pages[0].bars[0].volume, 3.0)
        self.assertEqual(pages[1].bars, ())

    def test_mark_index_and_duplicate(self):
        for kind, path, field, value in [('index', 'indexPriceKlines', 'pair', 'BTCUSD'),
                                         ('mark', 'markPriceKlines', 'symbol', 'BTCUSD_PERP')]:
            key = InstrumentKey('binance', 'coinm', 'BTCUSD_PERP', kind)
            adapter = Adapter(key, self.transport)
            request = HistoryRequest(key, '1', 0, 60000)
            self.payload['/dapi/v1/' + path] = [self.bar]
            page, = adapter.pages(request)
            self.assertEqual(self.calls[-1][1][field], value)
            self.assertIsNone(page.bars[0].volume)
            self.payload['/dapi/v1/' + path].append(self.bar)
            with self.assertRaises(ValueError):
                list(adapter.pages(request))
            with self.assertRaises(ValueError):
                adapter.subscription('1')

    def test_futures_stream(self):
        adapter = Adapter(self.usd, self.transport)
        self.assertEqual(adapter.subscription('1'), ('wss://fstream.binance.com/market/ws/btcusdt@kline_1m', None))
        raw = dict(e='kline', s='BTCUSDT', E=60001, k=dict(s='BTCUSDT', i='1m', t=0, T=59999, x=True,
                                                          o='10', h='13', l='9', c='12', v='3'))
        candle, = adapter.decode(raw, '1', 60003)
        self.assertEqual((candle.instrument, candle.close, candle.closed), (self.usd, 12, True))
        with self.assertRaises(ValueError):
            adapter.decode(dict(raw, s='ETHUSDT'), '1', 60003)

    def test_events(self):
        adapter = Adapter(self.usd, self.transport)
        self.payload.update({
            '/fapi/v1/trades': [dict(id=123, time=5, qty='3', price='77', isBuyerMaker=True)],
            '/fapi/v1/depth': dict(T=17, lastUpdateId=77, bids=[['99', '3']], asks=[['103', '1']]),
            '/fapi/v1/fundingRate': [dict(symbol='BTCUSDT', fundingTime=11, fundingRate='-0.01')],
            '/fapi/v1/openInterest': dict(symbol='BTCUSDT', time=17, openInterest='0.0'),
            '/fapi/v1/premiumIndex': dict(symbol='BTCUSDT', time=15, markPrice='55', indexPrice='56')})
        self.assertEqual(adapter.events('trades')[0]['side'], 'sell')
        self.assertEqual(adapter.events('book')[0]['sequence'], 77)
        self.assertEqual(adapter.events('funding')[0]['rate'], '-0.01')
        self.assertEqual(adapter.events('open_interest')[0]['open_interest'], '0')
        self.assertEqual(adapter.events('premium')[0]['mark'], '55')
        self.payload['/fapi/v1/depth']['asks'][0][0] = '98'
        with self.assertRaises(ValueError):
            adapter.events('book')
        self.payload['/fapi/v1/openInterest']['symbol'] = 'SOMETHING'
        with self.assertRaises(ValueError):
            adapter.events('open_interest')

    def test_option_analytics_and_trades(self):
        adapter = Adapter(self.option, self.transport)
        self.payload['/eapi/v1/mark'] = [dict(symbol=self.option.symbol, markPrice='3.2',
            markIV='0.5', delta='0.2', gamma='0', vega='1', theta='-0.3')]
        self.payload['/eapi/v1/trades'] = [dict(symbol=self.option.symbol, tradeId=9, time=50,
                                               qty='-1.2', price='3.3', side=-1)]
        self.payload['/eapi/v1/klines'] = [self.bar]
        self.assertEqual(adapter.events('options')[0]['theta'], '-0.3')
        self.assertEqual(adapter.events('trades')[0]['quantity'], '1.2')
        page, = adapter.pages(HistoryRequest(self.option, '1', 0, 60000))
        self.assertEqual(page.bars[0].close, 12.0)
        with self.assertRaises(ValueError):
            adapter.events('funding')
