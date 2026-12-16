"""Cold L2 playback, event visibility and connection isolation."""
import json
import tempfile
import unittest

from apps.openpine.bootstrap import local_services
from apps.openpine.history_service import HistoryJobs
from apps.openpine import depth_center
from packages.contracts.market import InstrumentKey
from packages.marketdata.depth_stream import checksum
from packages.marketdata.historical_depth import edits,quote,replay
from packages.marketdata.multiplex import Protocol
from packages.marketdata.pool import supported
from packages.marketdata.registry import matrix

KEY=InstrumentKey('okx','spot','BTC-USDT')
IMAGE=dict(kind='book',time_ms=50,action='snapshot',sequence=8,previous=None,
           bids=[['99','2'],['98','1']],asks=[['101','1'],['103','1']])
DELTA=dict(kind='book',time_ms=60,action='delta',sequence=9,previous=8,
           bids=[['99','0'],['100','1']],asks=[])


class DepthTests(unittest.TestCase):
    def test_receipt_cut_delta_deletion_and_liquidity(self):
        rows=[dict(DELTA,received_at=90),dict(IMAGE,received_at=70)]
        self.assertEqual(quote(rows,89)['bid'],'99')
        top=quote(rows,90,2)
        self.assertEqual((top['bid'],top['spread'],top['imbalance']),('100','1','0'))
        self.assertEqual((top['buy_vwap'],top['sell_vwap']),('102','99'))
        self.assertIsNone(quote(rows,90,3)['buy_vwap'])
        frames=replay(rows,'book',90,4,10)['frames']
        self.assertEqual([r['at_ms'] for r in frames],[0,5])
        self.assertEqual(replay(rows,'book',90,4,1,1)['frames'],frames[1:])
        self.assertEqual(frames[1]['event']['bids'],[['100','1'],['98','1']])

    def test_gap_requires_anchor_and_never_blends_images(self):
        rows=[IMAGE,dict(time_ms=55,kind='gap')]
        with self.assertRaises(ValueError):quote(rows,55)
        with self.assertRaises(ValueError):quote(rows+[DELTA],60)
        rows.append(dict(IMAGE,time_ms=65))
        self.assertEqual(quote(rows,70)['sequence'],8)
        with self.assertRaises(ValueError):replay(rows,'book',70,1,5)

    def test_checksum_links_and_crossed_depth(self):
        new=dict(DELTA,action='update',bids=[['100','2']],asks=[['101','1']])
        new.update(changes=edits(IMAGE,new),checksum=checksum(new['bids'],new['asks']))
        self.assertEqual(quote([IMAGE,new],100)['spread'],'1')
        scaled=dict(new,bids=[['100.00','2.1']],previous=9,sequence=10,time_ms=65,checksum=0)
        scaled['changes']=edits(new,scaled)
        self.assertEqual(quote([IMAGE,new,scaled],100)['bid'],'100.00')
        for bad in (dict(new,changes={'bids':[],'asks':[]}),dict(new,previous=7),
                    dict(new,checksum=1),dict(DELTA,bids=[['102','2']])):
            with self.assertRaises(ValueError):quote([IMAGE,bad],100)
        with self.assertRaises(ValueError):quote([DELTA],100)

    def test_cold_simulator_and_pine_snapshot(self):
        with tempfile.TemporaryDirectory() as root:
            with local_services(root) as m, HistoryJobs(m,start=False) as history:
                store=history.event_store()
                store.save(KEY,'book',(IMAGE,DELTA),90)
                trades=tuple(dict(kind='trade',time_ms=50,trade_id=str(i),price=str(i+100),
                                  quantity='1',side='buy') for i in (10,2))
                store.save(KEY,'trades',trades,100)
            with local_services(root) as m, HistoryJobs(m,start=False) as history:
                args=dict(symbol=KEY.pine_symbol,start=0,stop=60000,as_of=60000)
                self.assertEqual(depth_center.get(history,'book',args)['bid'],'100')
                frames=depth_center.get(history,'replay',dict(args,channel='trades'))['frames']
                self.assertEqual([r['event']['trade_id'] for r in frames],['2','10'])
                s=depth_center.post(history,'snapshot',dict(args,timeframe='1'))
                bar,=m.market.source(s['snapshot_id']).rows()
                self.assertEqual((bar.open,bar.close),(102.,110.))
                result=depth_center.post(history,'simulate',dict(args,orders=[dict(time_ms=120,quantity=2)]))
                self.assertEqual([f['price'] for f in result['fills']],['101','103'])
                with self.assertRaises(ValueError):
                    depth_center.post(history,'simulate',dict(args,orders=[dict(time_ms=70,quantity=2)]))

    def test_market_wide_liquidations_only_subscribe_once(self):
        from types import SimpleNamespace
        commands=[]
        ws=SimpleNamespace(send=commands.append)
        protocol=Protocol(InstrumentKey('okx','swap','BTC-USDT-SWAP'),'liquidations')
        for number,name in enumerate(('ETH-USDT-SWAP','BTC-USDT-SWAP')):
            target=SimpleNamespace(key=InstrumentKey('okx','swap',name),name=name)
            protocol.send(ws,[target],number,False,{name:target})
        self.assertEqual(len(commands),1)
        payload=dict(arg=json.loads(commands[0])['args'][0],data=[dict(instId=x,details=[])
                          for x in ('ETH-USDT-SWAP','BTC-USDT-SWAP')])
        self.assertEqual([name for name,row in protocol.packets(ws,json.dumps(payload))],
                         ['ETH-USDT-SWAP','BTC-USDT-SWAP'])

    def test_cryptocurrency_routes_use_full_instrument_identity(self):
        examples=[
            ('bitget','spot','BTCUSDT',dict(arg=dict(instId='BTCUSDT'))),
            ('deribit','option','BTC-26MAR27-10000-C',dict(params=dict(channel='trades.BTC-26MAR27-10000-C.100ms'))),
            ('gate','spot','BTC_USDT',dict(event='update',result=dict(currency_pair='BTC_USDT'))),
            ('kucoin','linear','XBTUSDTM',dict(topic='/contractMarket/execution:XBTUSDTM')),
            ('upbit','spot','KRW-BTC',dict(code='KRW-BTC')),
            ('kraken','futures','PF_XBTUSD',dict(product_id='PF_XBTUSD',feed='trade')),
            ('bybit','linear','ETHUSDT',dict(topic='publicTrade.ETHUSDT'))]
        for venue,market,symbol,frame in examples:
            with self.subTest(venue=venue):
                router=Protocol(InstrumentKey(venue,market,symbol),'trades')
                self.assertEqual([s for s,_ in router.packets(None,json.dumps(frame))],[symbol])

    def test_manifest_and_coinbase_ack_sequence(self):
        profiles=matrix()
        self.assertEqual(len({p['exchange'] for p in profiles if p['pooled']}),11)
        self.assertTrue(supported(InstrumentKey('bybit','linear','BTCUSDT'),'book'))
        p=Protocol(InstrumentKey('coinbase','spot','BTC-USD'),'trades')
        def send(i,c='market_trades'):
            return list(p.packets(None,json.dumps(dict(channel=c,sequence_num=i,events=[]))))
        send(0)
        send(1,'subscriptions')
        send(2)
        with self.assertRaises(ValueError):send(4)
