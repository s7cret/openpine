import tempfile
import threading
import time
import unittest
from pathlib import Path

from apps.ui.server import Server
from apps.openpine.bootstrap import local_services
from apps.openpine.event_hub import EventHub
from apps.openpine.history_service import HistoryJobs
from packages.contracts.market import InstrumentKey
from packages.contracts.model import HistoricalBar
from tools.acceptance_http import request_json


KEY=InstrumentKey.from_pine('BYBIT:BTCUSDT.LINEAR')


def stream(key,channel,stop):
    yield dict(time_ms=500,price='10',quantity='2',side='buy',trade_id='1')
    stop.wait(10)


class MarketCenterTests(unittest.TestCase):
    def test_atomic_batch_and_join(self):
        from packages.contracts.market import HistoryRequest
        request=HistoryRequest(KEY,'1',0,60000,source='auto').payload()
        with tempfile.TemporaryDirectory() as root, local_services(root) as manager, HistoryJobs(manager,start=False) as history:
            with self.assertRaises(ValueError):history.batch([request,dict(request,timeframe='invalid')])
            self.assertFalse(history.repository.tasks())
            a,b=history.batch([request,request])
            self.assertEqual(a['task_id'],b['task_id'])
            self.assertTrue(b['joined'])

    def test_persistent_session_restart_and_removal(self):
        with tempfile.TemporaryDirectory() as root:
            with local_services(root) as manager, HistoryJobs(manager,start=False) as history:
                hub=EventHub(history,factory=stream)
                client=hub.subscribe(KEY,'trades',persistent=True)['subscription']
                hub.close()
            with local_services(root) as manager, HistoryJobs(manager,start=False) as history:
                hub=EventHub(history,factory=stream)
                hub.restore()
                self.assertEqual(hub.status()[0]['subscriptions'],[client])
                self.assertEqual(hub.unsubscribe(client)['gaps'],1)
                hub.restore()
                self.assertFalse(hub.status())

    def test_http_stream_to_snapshot_and_economic_replay(self):
        with tempfile.TemporaryDirectory() as root, Server(('127.0.0.1',0),Path(root)/'api') as server:
            server.history.events_live.factory=stream
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            self.addCleanup(worker.join,5)
            def call(path,payload=None):
                return request_json(f'http://127.0.0.1:{server.server_port}',server.token,'/api/market/'+path,payload)
            try:
                self.assertEqual(len(call('providers')),38)
                self.assertEqual(call('scanner')['total'],0)
                self.assertEqual(len(call('instrument/matrix')),38)
                self.assertEqual(call('partition/summary')['blocks'],0)
                self.assertEqual(call('exchange/profile')['profile'],'openpine.isolated-exchange.1')
                self.assertEqual(call('instrument/catalog')['rows'],[])
                self.assertEqual(call('data/schedules'),[])
                self.assertFalse(call('data/schedule',dict(symbols=[KEY.pine_symbol],name='pause',enabled=False))['enabled'])
                self.assertEqual(call('data/members?name=pause'),[KEY.pine_symbol])
                self.assertEqual(call('data/delete',{'name':'pause'}),{'deleted':'pause'})
                self.assertEqual(call('data/coverage?symbol=BINANCE%3ABTCUSDT&timeframe=1&start=0&stop=60000')['counts']['not_fetched'],1)
                self.assertFalse(call('resolve?symbol=BINANCE%3ABTCUSDT')['known'])
                self.assertEqual(call('scanner/watch',dict(symbols=[KEY.pine_symbol]))['symbols'],[KEY.pine_symbol])
                self.assertEqual(call('scanner')['watch']['symbols'],[KEY.pine_symbol])
                params=dict(symbol=KEY.pine_symbol,channel='trades')
                subscription=call('streams',params)['subscription']
                end=time.monotonic()+8
                while time.monotonic()<end and not call('streams')[0]['written']:time.sleep(.05)
                self.assertEqual(call('streams/'+subscription+'/stop',{})['written'],1)
                event=call('events?symbol=BYBIT:BTCUSDT.LINEAR&channel=trades&start=0&stop=60000&format=event')[0]
                self.assertEqual(event['instrument_id'],KEY.key)
                self.assertGreater(event['received_time'],event['exchange_time'])
                query=dict(params,start=0,stop=60000,as_of=2**63-1,timeframe='1')
                self.assertEqual(call('events/aggregate',query)['bars'][0]['delta'],2)
                self.assertEqual(call('events/snapshot',query)['count'],1)
                self.assertEqual(len(call('events/policy',params)['protected']),1)
                store=server.history.event_store()
                store.save(KEY,'book',({'time_ms':1,'bids':[[9,2]],'asks':[[10,2]]},),2)
                store.save(KEY,'funding',({'time_ms':4,'rate':'0.01','price':'10'},),5)
                request=dict(query,orders=[dict(time_ms=3,quantity=1)])
                replay=call('events/replay',request)
                self.assertEqual(len(replay['result']['payments']),1)
                self.assertEqual(replay,call('events/replay',request))
                legs=[]
                for i in range(2):
                    ref=server.jobs.market.ingest(dict(context_id='f'+str(i),symbol='DERIBIT:BTC-TEST'+str(i)+'.FUTURES',
                        timeframe='1',bar_schema='openpine.historical-bars.2'),
                        [HistoricalBar(t,10.,10.,10.,10.,1.) for t in (0,60000)],dict(provider='test.1'))
                    legs.append(dict(snapshot_id=ref,expiry_ms=60000*(i+1)))
                series=call('events/continuous',dict(legs=legs,adjustment='difference'))
                self.assertEqual(len(series['rolls']),1)
            finally:server.shutdown()
