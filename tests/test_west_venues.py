import json
import unittest
from unittest.mock import Mock, MagicMock, patch
from threading import Event
from zlib import crc32

from packages.contracts.market import InstrumentKey, HistoryRequest
from packages.marketdata import coinbase_venue as coin, kraken_venue as kraken, upbit_venue as upbit
from packages.marketdata import deribit_venue as deribit
from packages.marketdata.stream import StreamDisconnected
from packages.marketdata.west import Depth
from packages.marketdata.transport import RequestControl

START = '1970-01-01T00:00:00'


def source(venue,market='spot',price='trade'):
    return venue.Adapter(InstrumentKey(venue.Adapter.exchange,market,venue.SAMPLE[market],price),Mock())


class PublicDataTests(unittest.TestCase):
    def test_coinbase_catalog_uses_stable_sort_cursor_and_expiry_filter(self):
        a = source(coin,'perpetual')
        def page(s,more):
            r = dict(product_type='FUTURE',product_id=s,price='2',volume_24h='1',
                     future_product_details=dict(contract_expiry_type='PERPETUAL'))
            return dict(products=[r],pagination=dict(has_next=more,next_cursor='second'))
        a.transport.side_effect = [page('BTC-PERP-INTX',True),page('ETH-PERP-INTX',False)]
        self.assertEqual([r['symbol'] for r in a.quotes()],['BTC-PERP-INTX','ETH-PERP-INTX'])
        params = a.transport.call_args.args[1]
        self.assertEqual(params['contract_expiry_type'],'PERPETUAL')
        self.assertEqual(params['cursor'],'second')
        self.assertIn('LIST_TIME',params['products_sort_order'])
        a.transport.side_effect = [page('X',True),page('X',False)]
        self.assertEqual(len(list(a.quotes())),1)
        a.transport.side_effect = [page('X',True),page('Y',True)]
        with self.assertRaises(ValueError):
            list(a.quotes())
        changed = page('X',False)
        changed['products'][0]['quote_currency_id'] = 'USD'
        a.transport.side_effect = [page('X',True),changed]
        with self.assertRaises(ValueError):
            list(a.quotes())

    def test_coinbase_finality_and_sequence(self):
        a = source(coin)
        def update(t,n):
            row = dict(product_id='BTC-USD',start=str(t),open='1',high='3',low='1',close='2',volume='0')
            frame = dict(channel='candles',sequence_num=n, timestamp='1970-01-01T00:05:01Z',
                         events=[dict(type='update',candles=[row])])
            return a.decode(frame,'5',302000)
        self.assertFalse(update(0,0)[0].closed)
        self.assertTrue(update(300,1)[0].closed)
        with self.assertRaises(StreamDisconnected):
            update(300,3)
        with self.assertRaises(ValueError):
            a.subscription('1')

    def test_coinbase_repair_is_aggressor_side(self):
        a = source(coin)
        row = dict(product_id='BTC-USD',time=START+'.002Z',trade_id='7',side='SELL',price='11',size='.004')
        a.transport.return_value = dict(trades=[row])
        socket = MagicMock()
        socket.__enter__.return_value = socket
        socket.recv.return_value = json.dumps(dict(sequence_num=0,channel='market_trades',events=[dict(trades=[row])]))
        with patch('packages.marketdata.registry.adapter',return_value=a):
            stream = coin.connection(a.instrument,'trades',Event(),True,Mock(return_value=socket))
            repaired = next(stream)
            self.assertEqual(repaired,next(stream))
            self.assertEqual((repaired['side'],repaired['time_ms']),('buy',2))
            stream.close()

    def test_kraken_spot_never_commits_last_candle(self):
        a = source(kraken)
        rows = [[t,'2','3','1','2','2','5',1] for t in (0,60,120)]
        def reply(result):
            return dict(error=[],result=dict(XXBTZUSD=result))
        a.transport.side_effect = [reply(dict(altname='XBTUSD',wsname='XBT/USD')),reply(rows)]
        self.assertEqual(a.subscription('1')[1]['params']['symbol'],['BTC/USD'])
        page, = a.pages(HistoryRequest(a.instrument,'1',0,180000),as_of=180000)
        self.assertEqual(len(page.bars),2)

    def test_kraken_index_and_reversed_depth(self):
        a = source(kraken,'futures','index')
        candle = dict(time=0,open='2',high='3',low='1',close='2',volume='0')
        a.transport.return_value = dict(more_candles=False,candles=[candle])
        page, = a.pages(HistoryRequest(a.instrument,'1',0,60000),as_of=60000)
        self.assertIsNone(page.bars[0].volume)
        self.assertEqual(a.transport.call_args.args[0],'/api/charts/v1/spot/PF_XBTUSD/1m')
        a.transport.return_value = dict(result='success',serverTime=START+'Z',
            orderBook=dict(bids=[[1,3],[2,4]],asks=[[3,1],[4,2]]))
        self.assertEqual(a.events('book')[0]['bids'][0],[2.,4.])

    def test_kraken_checksum_atomicity_and_gaps(self):
        depth = Depth()
        edits = [(0,'2.1','0.100'),(1,'3.0','0.22')]
        depth.update(edits,0,True,checksum=crc32(b'302221100'))
        with self.assertRaises(ValueError):
            depth.update([(1,'3.0','1')],1,False,checksum=2)
        with self.assertRaises(ValueError):
            depth.update([],2,False,seq=3)
        with self.assertRaises(ValueError):
            depth.update([(0,'4','1')],2,False)
        self.assertEqual(depth.update([],2,False)['asks'],[['3.0','0.22']])

    def test_upbit_sparse_history_and_wrong_subscription(self):
        a = source(upbit)
        row = dict(market='KRW-BTC',unit=1,candle_date_time_utc=START,opening_price=1,high_price=2,
                   low_price=1,trade_price=2,candle_acc_trade_volume=.1)
        a.transport.return_value = [row]
        page, = a.pages(HistoryRequest(a.instrument,'1',0,120000),as_of=120000)
        self.assertEqual(len(page.bars),1)
        self.assertEqual(a.transport.call_args.args[1]['to'],'1970-01-01T00:02:00+00:00')
        with self.assertRaises(ValueError):
            a.decode(dict(row,code='BTC-ETH',type='candle.1m',timestamp=2),'1',10)

    def test_upbit_requires_complete_tick_batch(self):
        a = source(upbit)
        a.transport.side_effect = [[dict(market='KRW-BTC')],[dict(market='KRW-BTC',timestamp=1)],[]]
        with self.assertRaises(ValueError):
            a.discover()

    def test_deribit_partitions_resume_and_verify_all_expiries(self):
        a = source(deribit,'option')
        row = dict(kind='option',instrument_name='BTC-26MAR27-40000-C',settlement_currency='BTC',
                   base_currency='BTC',quote_currency='BTC',is_active=True,tick_size=.0001,min_trade_amount=.1)
        attempts = []
        def request(path,params,control):
            result = 123
            if path.endswith('get_instruments'):
                currency = params['currency']
                attempts.append(currency)
                if currency=='ETH' and attempts.count('ETH')==1:
                    raise OSError('timeout')
                result = [row] if currency=='BTC' else []
            elif path.endswith('get_expirations'):
                result = {'option':['26MAR27']}
            return dict(jsonrpc='2.0',result=result)
        a.transport.side_effect = request
        control = RequestControl()
        control.wait = Mock()
        with self.assertRaises(OSError):
            a.discover(control)
        self.assertEqual(a.discover(control)[0].instrument.symbol,row['instrument_name'])
        self.assertEqual(attempts.count('BTC'),1)
        self.assertEqual(set(attempts),set(deribit.OPTION_CURRENCIES))
        row['instrument_name']='BTC-24SEP27-40000-P'
        with self.assertRaises(ValueError):
            a.discover(control)
