"""One queue per venue, one canonical row per market/price combination."""
import tempfile
import threading
import unittest
from dataclasses import asdict
from unittest.mock import patch

from apps.openpine.bootstrap import local_services
from apps.openpine.history_service import HistoryJobs
from packages.contracts.market import InstrumentKey
from packages.marketdata.registry import matrix, validate


class RegistryTests(unittest.TestCase):
    def test_roundtrip_profiles_and_channel_rejections(self):
        names=set()
        profiles=matrix()
        self.assertEqual(len(profiles),38)
        self.assertEqual(len({p["exchange"] for p in profiles}),12)
        for profile in profiles:
            for price in profile['price_kinds']:
                key=InstrumentKey(profile['exchange'],profile['market'],'BTC-261225-0.7-C',price)
                self.assertEqual(InstrumentKey.from_pine(key.pine_symbol),key)
                self.assertNotIn(key.pine_symbol,names)
                names.add(key.pine_symbol)
                validate(key,'1')
                if not profile['archive'] or price!='trade':
                    with self.assertRaises(ValueError):validate(key,'1','archive')
                if not profile['live_trade'] or price!='trade':
                    with self.assertRaises(ValueError):validate(key,'1',live=True)
        for bad in ('BINANCE:BTC.USDT','MOEX:SBER.MARK','OKX:../bad','BYBIT:A.B','BYBIT:A..1'):
            with self.assertRaises(ValueError):InstrumentKey.from_pine(bad)

    def test_three_simultaneous_event_jobs_and_offline_ranges(self):
        barrier=threading.Barrier(3,timeout=10)
        class Feed:
            def __init__(self,key):
                self.key=key
            def events(self,channel,control):
                barrier.wait()
                return ({'time_ms':10,'venue':self.key.exchange},)
        keys=[InstrumentKey(e,'spot','BTCUSDT') for e in ('binance','bybit','okx')]
        with tempfile.TemporaryDirectory() as root, local_services(root) as manager:
            with patch('packages.marketdata.registry.adapter',Feed), HistoryJobs(manager) as jobs:
                tasks=[jobs.events(asdict(k),'trades') for k in keys]
                for task in tasks:
                    result=jobs.wait(task['task_id'],30)
                    self.assertEqual(result['status'],'succeeded',result)
            with HistoryJobs(manager,start=False) as jobs:
                for key in keys:
                    rows=jobs.event_store().read(key,'trades',10,11)
                    self.assertEqual([r['venue'] for r in rows],[key.exchange])
                    self.assertFalse(jobs.event_store().read(key,'trades',10,11,as_of=10))
