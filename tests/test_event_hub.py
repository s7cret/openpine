import tempfile
import threading
import time
import unittest
from contextlib import contextmanager

from apps.openpine.bootstrap import local_services
from apps.openpine.history_service import HistoryJobs
from apps.openpine.event_hub import EventHub
from apps.openpine.venue_tools import offline
from packages.contracts.market import InstrumentKey
from packages.marketdata.tape import aggregate

KEY=InstrumentKey.from_pine('BYBIT:BTCUSDT')
ROWS=tuple(dict(time_ms=500,trade_id=str(i),price=str(i),quantity='1',side=s)
           for i,s in [(11,'sell'),(9,'buy'),(10,'buy')])


class EventHubTests(unittest.TestCase):
    def test_numeric_ties_cvd_gaps_and_visibility(self):
        rows=[*ROWS,ROWS[0],dict(ROWS[0],trade_id='20',received_at=90000)]
        bars,prints,d=aggregate(rows,'1',as_of=60000)
        self.assertEqual((d,bars[0]['open'],bars[0]['close'],bars[0]['delta'],bars[0]['vwap']),(1,9,11,1,10))
        self.assertEqual(prints[0][1][0],[500,9,1,'buy'])
        self.assertFalse(aggregate(rows,'1',as_of=59999)[0])
        with self.assertRaises(ValueError):aggregate([*ROWS,dict(ROWS[0],price=1)],'1',as_of=60000)
        with self.assertRaises(ValueError):aggregate([dict(time_ms=500,kind='gap')],'1',as_of=60000)

    def test_shared_stream_quarantine_and_pinned_pine_snapshot(self):
        def factory(key,channel,stop):
            yield from ROWS
            yield ROWS[0]
            yield dict(ROWS[0],price='0')
            stop.wait(10)
        with tempfile.TemporaryDirectory() as root:
            with local_services(root) as manager, HistoryJobs(manager,start=False) as history:
                hub=EventHub(history,factory=factory,capacity=1)
                try:
                    first,second=[hub.subscribe(KEY,'trades') for _ in range(2)]
                    self.assertEqual(hub.status()[0]['subscribers'],2)
                    with self.assertRaises(ValueError):hub.subscribe(KEY,'book')
                    hub.unsubscribe(first['subscription'])
                    deadline=time.monotonic()+8
                    while hub.status()[0]['written']<3 and time.monotonic()<deadline:time.sleep(.02)
                    result=hub.unsubscribe(second['subscription'])
                    self.assertEqual((result['written'],result['duplicates'],result['rejected']),(3,1,1),result)
                finally:hub.close()
                store=history.event_store()
                self.assertEqual(len(store.read(KEY,'quarantine_trades',0,2**63-1)),1)
                args=dict(symbol=KEY.pine_symbol,timeframe='1',start=0,stop=60000,as_of=2**63-1)
                ref=offline(history,'snapshot',args)['snapshot_id']
                self.assertEqual(store.policy(KEY,'trades')['protected'][0]['reference'],ref)
            with local_services(root) as manager, HistoryJobs(manager,start=False) as history:
                self.assertEqual(offline(history,'compare',dict(args,snapshot_id=ref))['matched'],1)
                self.assertEqual(manager.market.manifest(ref)['provenance']['trade_prints'][0][1][-1][1],11)

    def test_hundred_physical_streams_share_consumers(self):
        def factory(key,channel,stop):
            stop.wait(20)
            yield from ()
        class Service:
            def event_store(self):return None
        hub=EventHub(Service(),factory=factory)
        try:
            for i in range(100):
                for _ in range(2):hub.subscribe(InstrumentKey('binance','spot','TEST'+str(i)),'trades')
            self.assertEqual(len(hub.status()),100)
            self.assertTrue(all(f['subscribers']==2 and f['high_water']<=256 for f in hub.status()))
            with self.assertRaises(ValueError):hub.subscribe(KEY,'trades')
        finally:hub.close()
        self.assertFalse(hub.status())
