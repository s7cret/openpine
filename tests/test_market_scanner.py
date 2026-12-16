import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from apps.openpine.bootstrap import local_services
from apps.openpine.history_service import HistoryJobs
from packages.contracts.market import MARKETS,InstrumentKey
from packages.marketdata.quotes import collect
from packages.marketdata.registry import adapter
from packages.marketdata.transport import RequestControl


class ScannerTests(unittest.TestCase):
    def test_manifest_has_no_transport_dependency(self):
        from packages.marketdata.registry import matrix
        with patch('packages.marketdata.registry.transport',side_effect=AssertionError('offline')):
            profiles=matrix()
        self.assertEqual(len({r['manifest_sha256'] for r in profiles}),38)
        self.assertTrue(all(r['weight_per_minute']>0 for r in profiles))

    def test_twelve_workers_watchlist_restart_and_quality(self):
        barrier=threading.Barrier(12,timeout=15)
        def quotes(key,control):
            barrier.wait()
            yield dict(symbol=key.symbol,last=200 if key.exchange=='bybit' else 100,
                       volume=0,bid=99,ask=101,time_ms=time.time_ns()//1000000)
        with tempfile.TemporaryDirectory() as root:
            with local_services(root) as manager, HistoryJobs(manager) as h, patch('packages.marketdata.quotes.records',quotes):
                tasks=h.scanner.refresh([e+'.'+m[0] for e,m in MARKETS.items()])
                for t in tasks:
                    state=h.wait(t['task_id'],30)
                    self.assertEqual(state['status'],'succeeded',state)
                self.assertEqual(h.scanner.view()['total'],12)
                hits=h.scanner.view(resolve='BINANCE:BTCUSDT',sort='last')
                self.assertGreaterEqual(hits['total'],3)
                self.assertEqual(hits['rows'][0]['flags'],['outlier'])
                self.assertNotIn('COINBASE:BTC-USD',[r['symbol'] for r in hits['rows']])
                self.assertTrue(all(r['task_id'] and r['volume']==0 for r in hits['rows']))
                h.scanner.configure(['BINANCE:BTCUSDT'])
                self.assertEqual(h.scanner.view(watch='1')['total'],1)
            with local_services(root) as manager, HistoryJobs(manager,start=False) as h:
                self.assertEqual(h.scanner.view(watch='1')['total'],1)
                h.scanner.configure(['BINANCE:BTCUSDT'],interval=60,bars=5,timeframe='15')
                h.scanner.tick()
                h.scanner.next_check=0
                h.scanner.tick()
                tasks=h.repository.tasks('queued')
                self.assertEqual(len(tasks),1)
                payload=h.repository.request(tasks[0]['task_id'])
                self.assertEqual(payload['end_ms']-payload['start_ms'],5*900000)
                self.assertEqual(payload['end_ms']%900000,0)
                self.assertFalse(payload['refresh'])
                self.assertEqual(payload['sync']['tail'],2)
                with self.assertRaises(ValueError):h.scanner.refresh(['okx.spot','bad.spot'])
                self.assertEqual(len(h.repository.tasks('queued')),1)

    def test_dated_resolution_never_crosses_quote_or_instrument_class(self):
        from packages.contracts.market import InstrumentMetadata
        with tempfile.TemporaryDirectory() as root, local_services(root) as manager, HistoryJobs(manager,start=False) as history:
            for name in ('BINANCE:BTCUSDT','GATE:BTC_USDT','BYBIT:BTCUSDT.LINEAR','COINBASE:BTC-USD'):
                k=InstrumentKey.from_pine(name)
                history.repository.upsert_instrument(InstrumentMetadata(k,'BTC','USD' if k.exchange=='coinbase' else 'USDT',
                                                                       'TRADING','0.01','1',100))
            history.repository.bind_alias('BINANCE:XBTUSDT',InstrumentKey.from_pine('BINANCE:BTCUSDT'),200)
            self.assertFalse(history.scanner.resolve('BINANCE:XBTUSDT',199)['known'])
            self.assertEqual(history.scanner.resolve('BINANCE:XBTUSDT',200)['alternatives'],['GATE:BTC_USDT'])

    def test_quotes_crossed_unknown_duplicate(self):
        key=InstrumentKey.from_pine('BINANCE:BTCUSDT')
        row=dict(symbol='BTCUSDT',last=10,ask=9,bid=11)
        with patch('packages.marketdata.quotes.records',return_value=[row,row]):
            with self.assertRaises(ValueError):collect(key,None)
        with patch('packages.marketdata.quotes.records',return_value=[row]):
            batch=collect(key,None)
        self.assertIsNone(batch['rows'][0]['volume'])
        self.assertIsNone(batch['rows'][0]['funding'])

    def test_iss_corporate_dates(self):
        client=adapter(InstrumentKey.from_pine('MOEX:TRNFP'))
        client.transport=lambda *a,**kw:{'splits':dict(columns=['tradedate','secid','before','after'],
            data=[['2024-02-21','TRNFP',1,100],['2024-02-21','OTHER',1,2]])}
        split,=client.events('splits',RequestControl())
        self.assertEqual(split['after'],100)
        bond=adapter(InstrumentKey.from_pine('MOEX:SU26238RMFS4.BONDS'))
        bond.transport=lambda *a,**kw:{'coupons':dict(columns=['coupondate','secid','faceunit','value'],
            data=[['2028-02-21','SU26238RMFS4','RUB',None]])}
        coupon,=bond.events('coupons',RequestControl())
        self.assertTrue(coupon['scheduled'])
        self.assertIsNone(coupon['value'])
