"""Exercise terminal catalog and gap repair without connecting to a venue."""
import tempfile
import unittest

from apps.openpine.bootstrap import local_manager
from apps.openpine.history_service import HistoryJobs
from apps.ui.instrument_routes import bounds, candles, search, post, ROUTE, DAY
from apps.ui.transfers import control, listing
from packages.contracts.market import InstrumentKey
from packages.marketdata.history import BinanceHistory
from packages.marketdata.okx_venue import Adapter
from test_marketdata import FakeExchange, KEY


class MarketSelectionTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        manager = self.enterContext(local_manager(directory,autostart=False))
        self.now = 2*DAY
        self.hole = self.now - 180000
        self.exchange = FakeExchange([t for t in range(DAY,self.now,60000) if t!=self.hole], self.now)
        self.history = self.enterContext(HistoryJobs(manager,provider=BinanceHistory(self.exchange),start=False))
        self.request = dict(symbol=KEY.pine_symbol,action='load',tf='1',days=1)

    def acquire(self):
        task = candles(self.history,self.request,self.now)
        self.history.process(task['task_id'])
        result = self.history.status(task['task_id'])
        self.assertEqual(result['status'],'succeeded',result)
        return result

    def test_exact_coverage_hole_repair_and_cached_open(self):
        state = self.acquire()
        self.assertEqual(state['coverage']['bars'],1439)
        params = dict(tf='1',days=1,status='gaps',q='btc usdt',venue='binance',market='spot')
        row, = search(self.history,params,self.now)['rows']
        self.assertEqual(search(self.history,dict(params,q='Биткоин spot'),self.now)['total'],1)
        self.assertEqual((row['count'],row['expected'],row['complete']),(1439,1440,False))
        self.exchange.times.append(self.hole)
        self.exchange.times.sort()
        filled = self.acquire()
        self.assertEqual(filled['ranges'], [[self.hole,self.hole+60000]])
        self.assertEqual((filled['bars'],filled['coverage']['bars']),(1,1440))
        self.assertFalse(search(self.history,params,self.now)['rows'])
        selected = candles(self.history,dict(self.request,action='open'),self.now)
        self.assertEqual(selected['snapshot_id'],filled['snapshot_id'])
        self.assertTrue(selected['coverage']['confirmed_complete'])
        self.assertEqual(self.acquire()['pages'],0)

    def test_pause_resume_and_cancel_are_distinct(self):
        task = candles(self.history,self.request,self.now)
        key = task['task_id']
        control(self.history,'pause',key)
        self.assertEqual(listing(self.history)['tasks'][0]['status'],'paused')
        self.history.repository.recover()
        self.assertEqual(self.history.process(key)['status'],'cancelled')
        control(self.history,'resume',key)
        self.assertEqual(listing(self.history)['tasks'][0]['status'],'queued')
        control(self.history,'cancel',key)
        self.assertEqual(listing(self.history)['tasks'][0]['status'],'cancelled')
        joined = candles(self.history,self.request,self.now)
        self.assertNotEqual(joined['task_id'],key)
        with self.assertRaises(ValueError):
            control(self.history,'resume',key)

    def test_repair_uses_pinned_holes_and_restart_reloads_whole_window(self):
        state = self.acquire()
        item, = listing(self.history)['tasks']
        self.assertEqual((item['confirmed'],item['expected'],item['gaps']),(1439,1440,1))
        self.exchange.times.append(self.hole)
        self.exchange.times.sort()
        repair = control(self.history,'gaps',state['task_id'])
        fixed = self.history.process(repair['task_id'])
        self.assertEqual(fixed['ranges'],[[self.hole,self.hole+60000]])
        self.assertEqual(fixed['coverage']['bars'],1440)
        restart = control(self.history,'restart',repair['task_id'])
        renewed = self.history.process(restart['task_id'])
        self.assertEqual(renewed['ranges'],[[DAY,self.now]])
        self.assertEqual(len(listing(self.history)['tasks']),3)

    def test_checkpoint_counts_and_resume_after_pause(self):
        self.history.checkpoint_rows = 5
        key = candles(self.history,self.request,self.now)['task_id']
        commit = self.history.repository.commit_page
        def partial(*args):
            commit(*args)
            control(self.history,'pause',key)
        self.history.repository.commit_page = partial
        self.history.process(key)
        item, = listing(self.history)['tasks']
        self.assertEqual(item['status'],'paused')
        self.assertEqual((item['confirmed'],item['expected']),(item['bars'],1440))
        self.assertGreater(item['bars'],0)
        self.history.repository.commit_page = commit
        control(self.history,'resume',key)
        finished = self.history.process(key)
        self.assertEqual((finished['status'],finished['bars'],finished['attempts']),('succeeded',1439,2))

    def test_watch_does_not_change_background_schedule(self):
        from types import SimpleNamespace
        schedule = self.history.scanner.configure([KEY.pine_symbol],interval=300)
        handler = SimpleNamespace(server=SimpleNamespace(history=self.history),send=lambda *_:None)
        post(handler,ROUTE,dict(action='favorite',symbol=KEY.pine_symbol,enabled=False))
        self.assertEqual(self.history.scanner.load('watch',None),schedule)
        self.assertFalse(search(self.history,dict(status='star',days=1),self.now)['rows'])
        post(handler,ROUTE,dict(action='favorite',symbol=KEY.pine_symbol,enabled=True))
        self.assertEqual(search(self.history,dict(status='star',days=1),self.now)['total'],1)
        self.assertEqual(self.exchange.calls,[])
        with self.assertRaises(ValueError):
            post(handler,ROUTE,dict(action='favorite',symbol=KEY.pine_symbol,enabled=1))
        with self.assertRaises(ValueError):
            bounds('60',True,self.now)


class OKXAnnouncementTests(unittest.TestCase):
    def test_preopen_placeholder_is_not_a_contract(self):
        key=InstrumentKey.from_pine('OKX:BTC-USDT')
        row=dict(instId=key.symbol,instType='SPOT',state='live',baseCcy='BTC',quoteCcy='USDT',
                 tickSz='0.1',lotSz='0.001')
        notice=dict(instId='NEW-USDT',instType='SPOT',state='preopen',listTime='2000',
                    baseCcy='',quoteCcy='',tickSz='',lotSz='')

        def transport(path,params,control=None):
            rows=[dict(ts='1000')] if path.endswith('/time') else [row,notice]
            return dict(code='0',data=rows)

        adapter=Adapter(key,transport)
        self.assertEqual([r.instrument for r in adapter.discover()],[key])
        for change in (dict(state='live'),dict(listTime='1000'),dict(lotSz='0.01')):
            old=notice.copy()
            notice.update(change)
            with self.assertRaises(ValueError):
                adapter.discover()
            notice.update(old)
