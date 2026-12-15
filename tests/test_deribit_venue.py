import gzip
import io
import unittest
from unittest.mock import Mock

from packages.contracts.market import HistoryRequest, InstrumentKey
from packages.marketdata.deribit_venue import Adapter, HOST
from packages.marketdata.registry import PublicHTTP
from packages.marketdata.stream import StreamDisconnected


def envelope(row):
    return {'jsonrpc': '2.0', 'result': row}


def future(name='BTC-PERPETUAL', period='perpetual'):
    return dict(instrument_name=name, kind='future', settlement_period=period,
                base_currency='BTC', quote_currency='USD', is_active=True,
                tick_size=0.5, min_trade_amount=10, expiration_timestamp=600000,
                instrument_type='reversed', settlement_currency='BTC', contract_size=10)


def option(side):
    return dict(future('BTC-26MAR27-40000-'+side[0].upper(),'day'), kind='option',
                quote_currency='BTC', tick_size=.0001, min_trade_amount=.1,
                strike=40000, option_type=side, contract_size=1)


class DeribitTests(unittest.TestCase):
    def setUp(self):
        self.http = Mock()
        self.key = InstrumentKey.from_pine('DERIBIT:BTC-PERPETUAL')
        self.adapter = Adapter(self.key, self.http)

    def test_deribit_bounded_gzip_and_invalid_envelope(self):
        stream = io.BytesIO(gzip.compress(b'{"jsonrpc":"2.0","result":75000}'))
        stream.headers = {'Content-Encoding':'gzip'}
        transport = PublicHTTP(HOST)
        transport.opener = Mock(return_value=stream)
        self.assertEqual(Adapter(self.key,transport).server_time(),75000)
        self.assertEqual(transport.opener.call_args.args[0].get_header('Accept-encoding'),'gzip')
        for raw in ({'jsonrpc':'2.0','error':{}},dict(envelope(1000),testnet=True)):
            self.http.return_value = raw
            with self.assertRaises(ValueError):
                self.adapter.server_time()

    def test_catalogue_separates_perpetual_and_dated_contracts(self):
        dated = future('BTC-26MAR27','week')
        self.http.side_effect = [envelope(180000),envelope([dated,future()]),envelope(dated)]
        row, = self.adapter.discover()
        self.assertEqual((row.instrument,row.quantity_step,row.tick_size,row.status),(self.key,'10','0.5','TRADING'))
        with self.assertRaises(ValueError):
            self.adapter.metadata()

    def test_pages_exclude_open_bars_and_preserve_no_data(self):
        req = HistoryRequest(self.key,'1',0,160000)
        data = dict(status='ok',ticks=[0,60000],open=[10,11],high=[12,13],low=[9,10],close=[11,12],volume=[2,1])
        self.http.return_value = envelope(data)
        page, = self.adapter.pages(req,as_of=165000)
        self.assertEqual([b.close for b in page.bars],[11,12])
        self.assertEqual(self.http.call_args.args[1]['end_timestamp'],119999)
        for ticks in ([0], [60000,0], [60000,60000], [0,120000]):
            self.http.return_value = envelope(dict(data,ticks=ticks))
            with self.assertRaises(ValueError):
                list(self.adapter.pages(req,as_of=165000))
        self.http.return_value = envelope({k:[] if k!='status' else 'no_data' for k in data})
        page, = self.adapter.pages(req,as_of=165000)
        self.assertEqual(page.bars, ())

    def test_websocket_seals_previous_only_on_adjacent_update(self):
        channel, = self.adapter.subscription('1')[1]['params']['channels']
        def frame(t):
            row=dict(tick=t, open=10, low=9, high=11, close=11, volume=10)
            return self.adapter.decode(dict(jsonrpc='2.0',method='subscription',
                                       params=dict(channel=channel,data=row)),'1',t+1000)
        first, = frame(0)
        self.assertFalse(first.closed)
        previous, current = frame(60000)
        self.assertEqual((previous.closed, previous.close_time, current.closed), (True,59999,False))
        self.assertEqual(previous.received_at,61000)
        with self.assertRaises(StreamDisconnected):
            frame(180000)

    def test_chain_expiration_and_greeks(self):
        call, put = option('call'),option('put')
        ref = Adapter(InstrumentKey('deribit','option',call['instrument_name']), self.http)
        def summary(o):
            return dict(instrument_name=o['instrument_name'],creation_timestamp=2000,
                        mark_price=.01, mark_iv=42, open_interest=300)
        greeks = dict(delta=.2, gamma=.01, vega=.1, theta=-.5, rho=.01)
        self.http.side_effect = [envelope(call),envelope([put,call]),envelope([summary(put),summary(call)]),
            envelope(dict(summary(call),timestamp=2100,greeks=greeks,underlying_price=44000)),
            envelope(call),envelope(2300)]
        chain = ref.events('chain')
        self.assertEqual([(r['right'], r['strike'],r['iv']) for r in chain],[('call',40000,.42),('put',40000,.42)])
        risk, = ref.events('options')
        self.assertEqual({k:risk[k] for k in greeks},greeks)
        expiry, = ref.events('expiry')
        self.assertEqual((expiry['expiry_ms'],expiry['inverse']), (600000,True))

    def test_trade_depth_and_hourly_funding(self):
        row = dict(instrument_name=self.key.symbol,timestamp=180000000)
        self.http.side_effect=[envelope(dict(row,bids=[[11,1]],asks=[[12,3]],change_id=5)),
                               envelope(dict(trades=[dict(row,direction='buy',trade_id='A',price=12,amount=1)])),
                               envelope(180000000),envelope([dict(row,interest_1h=-.0002,interest_8h=.1,index_price=11)])]
        self.assertEqual(self.adapter.events('book')[0]['bids'],[[11,1]])
        self.assertEqual(self.adapter.events('trades')[0]['side'],'buy')
        self.assertEqual(self.adapter.events('funding')[0]['rate'],-.0002)

    def test_expiry_chain_only_requests_the_pinned_date(self):
        call,put=option('call'),option('put')
        ref=Adapter(InstrumentKey('deribit','option',call['instrument_name']),self.http)
        other=dict(call,expiration_timestamp=900000,instrument_name='BTC-25JUN27-40000-C')
        def risk(row):
            return envelope(dict(row,greeks=dict(delta=.2,gamma=.01,vega=.02,theta=-.4,rho=.01),
                         timestamp=1000,mark_iv=50,mark_price=.1,underlying_price=42000,open_interest=4))
        self.http.side_effect=[envelope(call),envelope([put,other,call]),risk(put),risk(call)]
        result=ref.events('expiry_chain')
        self.assertEqual([(r['symbol'],r['iv']) for r in result],
                         [(call['instrument_name'],.5),(put['instrument_name'],.5)])

    def test_streams_require_depth_anchor_and_contiguous_trades(self):
        from packages.marketdata.deribit_stream import Decoder
        def apply(decoder, data):
            return decoder.decode(dict(jsonrpc='2.0',method='subscription',
                                  params=dict(channel=decoder.topic,data=data)))[0]
        depth=Decoder(self.key,'book')
        snapshot=dict(instrument_name=self.key.symbol,timestamp=100,change_id=5,type='snapshot',
                      bids=[['new',101,3]],asks=[['new',102,5]])
        edit=dict(snapshot,type='change',prev_change_id=5,change_id=8,bids=[['change',101,4]],asks=[])
        with self.assertRaises(ValueError):
            apply(depth,edit)
        self.assertEqual(apply(depth,snapshot)['bid'],'101')
        self.assertEqual(apply(depth,edit)['bids'],[['101','4']])
        with self.assertRaises(ValueError):
            apply(depth,edit)
        with self.assertRaises(ValueError):
            apply(depth,dict(edit,prev_change_id=8,change_id=9,bids=[['new',103,1]]))
        tape=Decoder(self.key,'trades')
        row=dict(instrument_name=self.key.symbol,timestamp=100,trade_seq=11,trade_id='A',
                 direction='buy',amount=1,price=102)
        self.assertEqual(apply(tape,[row])['quantity'],'1')
        with self.assertRaises(ValueError):
            apply(tape,[dict(row,trade_id='C',trade_seq=13)])
