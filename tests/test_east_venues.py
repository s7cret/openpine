import gzip
import json
from threading import Event
import unittest
from unittest.mock import MagicMock, Mock, patch

from packages.contracts.market import HistoryRequest, InstrumentKey
from packages.marketdata import bitget_venue as bitget, gate_venue as gate, kucoin_venue as kucoin, htx_venue as htx
from packages.marketdata.east import Socket
from packages.marketdata.event_stream import stream
from packages.marketdata.stream import StreamDisconnected


def adapter(module, market='spot', kind='trade'):
    key = InstrumentKey(module.Adapter.exchange, market, module.SAMPLE[market], kind)
    return module.Adapter(key, Mock())


def bars(a, start=60000, end=120000):
    request = HistoryRequest(a.instrument, '1', start, end)
    return [r for p in a.pages(request, as_of=end) for r in p.bars]


class PublicMarkets(unittest.TestCase):
    def test_derivative_quotes_ignore_delisted_htx_rows_and_unknown_changes(self):
        a = adapter(htx,'inverse')
        a.transport.side_effect = [
            dict(status='ok',data=[dict(symbol='BTC',contract_code='BTC-USD',contract_status=1,price_tick=.1)]),
            dict(status='ok',ticks=[dict(contract_code='OLD-USD'),
                                    dict(contract_code='BTC-USD',open=None,close='4',vol=10,ts=123)])]
        self.assertEqual(list(a.quotes()),[dict(symbol='BTC-USD',last=4,volume=10,time_ms=123)])

    def test_bitget_long_ranges_respect_ninety_day_limit(self):
        a = adapter(bitget,'linear')
        a.transport.return_value = dict(code='00000',data=[])
        day = 86400000
        list(a.pages(HistoryRequest(a.instrument,'D',0,100*day),as_of=100*day))
        windows = [c.args[1] for c in a.transport.call_args_list]
        self.assertEqual([(r['startTime'],r['endTime']) for r in windows],[(0,89*day),(89*day,100*day)])
        self.assertEqual(a.limit,200)

    def test_bitget_history_and_contract_steps(self):
        a = adapter(bitget, 'linear', 'mark')
        a.transport.return_value = dict(code='00000', data=[['60000','4','6','1','5','0','0']])
        self.assertIsNone(bars(a)[0].volume)
        self.assertEqual(a.transport.call_args.args[0], '/api/v2/mix/market/history-mark-candles')
        with self.assertRaises(ValueError):
            a.subscription('1')
        a.transport.side_effect = [
            dict(code='00000', data=dict(serverTime='120000')),
            dict(code='00000', data=[dict(symbol='BTCUSDT', baseCoin='BTC', quoteCoin='USDT',
                 pricePlace='3', priceEndStep='5', symbolStatus='normal', sizeMultiplier='0.1')]),
            dict(code='00000', data=[])]
        self.assertEqual(a.metadata().tick_size, '0.005')

    def test_bitget_rollover_and_gap(self):
        a = adapter(bitget)
        def update(t):
            return a.decode(dict(action='update', arg=a.arg('candles','1'), ts=t+100,
                                 data=[[str(t),'4','6','1','5','2','10','10']]), '1', t+200)
        self.assertFalse(update(60000)[0].closed)
        self.assertEqual([o.closed for o in update(120000)], [True, False])
        with self.assertRaises(StreamDisconnected):
            update(240000)
        with self.assertRaises(ValueError):
            a.decode_event('book', dict(arg=a.arg('trades'), action='snapshot', data=[]))

    def test_gate_spot_base_volume_and_half_open_range(self):
        a = adapter(gate)
        a.transport.return_value = [['60','50','5','6','1','4','10','true'],
                                    ['120','50','5','6','1','4','10','false']]
        self.assertEqual(bars(a)[0].volume, 10)
        self.assertEqual(a.transport.call_args.args[1]['to'],119)
        a.transport.return_value *= 2
        with self.assertRaises(ValueError):
            bars(a)

    def test_gate_futures_trade_units_and_repair(self):
        a = adapter(gate,'linear')
        row = dict(id=14, contract='BTC_USDT', create_time_ms=1797312000.123, price='10', size='-0.1')
        a.transport.return_value = [row]
        socket = MagicMock()
        socket.__enter__.return_value = socket
        socket.recv.return_value = json.dumps(dict(channel='futures.trades', event='update',
            time_ms=1797312000124, result=[dict(row,create_time_ms=1797312000123)]))
        with patch('packages.marketdata.registry.adapter',return_value=a):
            feed = gate.connection(a.instrument,'trades',Event(),True,Mock(return_value=socket))
            recovered = next(feed)
            self.assertEqual((recovered['side'],recovered['quantity']),('sell','0.1'))
            self.assertEqual(next(feed),recovered)
            feed.close()
        socket.__exit__.assert_called_once()

    def test_gate_snapshots_and_liquidations(self):
        a = adapter(gate,'linear')
        data = dict(contract='BTC_USDT', id=2, asks=[dict(p='5',s='0.3')], bids=[dict(p='4',s=1)])
        frame = dict(channel='futures.order_book', event='all', result=data, time_ms=400)
        socket = MagicMock()
        socket.__enter__.return_value = socket
        socket.recv.return_value = json.dumps(frame)
        connector = Mock(return_value=socket)
        feed = stream(a.instrument,'book',Event(),connector=connector)
        self.assertEqual(next(feed)['ask'],'5.0')
        feed.close()
        self.assertEqual(connector.call_args.kwargs['additional_headers']['X-Gate-Size-Decimal'],'1')
        data['bids'][0]['p']='6'
        with self.assertRaises(ValueError):
            a.decode_event('book',frame)
        a.transport.return_value=[dict(contract='BTC_USDT',order_size='-1',order_price='2',time=5)]
        self.assertEqual(a.events('liquidations')[0]['side'],'sell')

    def test_kucoin_topic_and_native_units(self):
        for market in ('spot','linear','inverse'):
            a = adapter(kucoin,market)
            row = dict(symbol=a.symbol, candles=['60','4','5','6','1','10','2'],
                       time=61000000000 if a.spot else 61000)
            frame = dict(type='message',topic=a.topic('candles','1'),data=row)
            item, = a.decode(frame,'1',62000)
            self.assertEqual((item.exchange_event_time,item.close,item.volume),(61000,5,10 if a.spot else 2))
            row['symbol']='ETH'
            with self.assertRaises(ValueError):
                a.decode(frame,'1',62000)

    def test_kucoin_contract_filter_and_history(self):
        a = adapter(kucoin,'inverse')
        item = dict(baseCurrency='XBT',quoteCurrency='USD',status='Open',tickSize=0.1,lotSize=1)
        a.transport.side_effect = [dict(code='200000',data=120000),dict(code='200000',data=[
            dict(item,symbol='XBTUSDTM',isInverse=False),dict(item,symbol='XBTUSDM',isInverse=True)]),
            dict(code='200000',data=[[60000,4,6,1,5,10,2]])]
        self.assertEqual([r.instrument for r in a.discover()],[a.instrument])
        self.assertEqual(bars(a)[0].volume,10)
        self.assertEqual(a.transport.call_args.args[1]['to'],119999)

    def test_htx_range_and_heartbeat(self):
        socket = MagicMock()
        socket.__enter__.return_value = socket
        socket.recv.side_effect = [gzip.compress(b'{"ping":100}'),gzip.compress(b'{"ts":123}')]
        channel = Socket('htx','wss://api.htx.com/ws',dict(id='1'),Mock(return_value=socket))
        self.assertIsNone(channel.recv())
        self.assertEqual(json.loads(socket.send.call_args.args[0]),{'pong':100})
        self.assertEqual(channel.recv(),{'ts':123})
        channel.close()
        for market,kind,name in [('spot','trade','btcusdt.kline'),('inverse','index','BTC-USD.index'),
                                 ('linear','mark','BTC-USDT.mark_price')]:
            a = adapter(htx,market,kind)
            a.range_request = Mock(return_value=[dict(id=60,open=4,high=6,low=1,close=5,vol=20,amount=4)])
            self.assertEqual(bars(a)[0].volume,4 if a.spot else None)
            self.assertEqual(a.range_request.call_args.args[:2],('market.'+name+'.1min',{'from':60,'to':119}))

    def test_htx_scanner_and_tape(self):
        a = adapter(htx)
        a.transport.return_value = dict(status='ok',ts=100,data=[dict(symbol='btcusdt',open=4,close=5,amount=8)])
        self.assertEqual(next(a.quotes()),dict(symbol='BTCUSDT',last=5,change_pct=25,time_ms=100,volume=8))
        r = dict(ts=20,id=42,amount=4,price=5,direction='buy')
        frame = dict(ch='market.btcusdt.trade.detail',tick=dict(data=[r]))
        self.assertEqual(a.decode_event('trades',frame)[0]['trade_id'],'42')
        frame['ch']='market.ethusdt.trade.detail'
        with self.assertRaises(ValueError):
            a.decode_event('trades',frame)
