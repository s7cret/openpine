from dataclasses import replace
from tempfile import TemporaryDirectory
import unittest
import time

from apps.openpine.bootstrap import local_manager
from apps.openpine.history_service import HistoryJobs
from apps.openpine.venue_tools import offline
from packages.contracts import HISTORICAL_PROFILE_ID
from packages.contracts.market import InstrumentKey
from packages.contracts.wire import canonical, loads
from packages.marketdata import data_identity
from packages.marketdata.providers import make_snapshot
from tests.test_trading_data import SavedSession
from tests.test_trading_strategy import market

CODE = """//@version=6
strategy("Perpetual",initial_capital=1000,default_qty_type=strategy.fixed,default_qty_value=1)
if bar_index==0
    strategy.entry("L",strategy.long)
if bar_index==1
    strategy.close("L")
if strategy.equity < 1000
    strategy.entry("S",strategy.short)
plot(strategy.equity)
plot(strategy.position_size)
"""


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.session = SavedSession(profile_id=HISTORICAL_PROFILE_ID)
        self.program = self.session.compile(CODE)
        root = self.enterContext(TemporaryDirectory())
        manager = self.enterContext(local_manager(root))
        self.history = self.enterContext(HistoryJobs(manager, start=False))
        self.market = manager.market

    def prepare(self, inverse=True):
        key = InstrumentKey('bybit', 'inverse' if inverse else 'linear', 'BTCUSD' if inverse else 'BTCUSDT')
        self.data = replace(market([100,100,200,200,200]), symbol=key.pine_symbol)
        base = self.market.save(make_snapshot(self.data, dict(provider='uploaded-file.1')))
        self.history.event_store().save(key, 'funding', (
            dict(time_ms=60000, rate='0.1', price='100'),
            dict(time_ms=120000, rate='1', price='100')), 180000)
        args = dict(snapshot_id=base, symbol=key.pine_symbol, inverse=inverse, multiplier=1, as_of=300000)
        self.args = args
        self.ref = offline(self.history,'contract',args)['snapshot_id']
        self.assertNotEqual(base, self.ref)
        self.assertNotIn('derivative_contract',self.market.manifest(base)['provenance'])

    def driver(self, program=None):
        return self.session.stream_driver(program or self.program,self.market.source(self.ref),None)

    def test_inverse_equity_feedback_after_late_receipt_and_resume(self):
        self.prepare()
        full = self.driver()
        full.run()
        expected = full.finish(data_identity(self.data))
        self.assertEqual(expected.outputs[0].values, (1000.,1000.,1000.005,999.995,999.995))
        self.assertEqual(expected.outputs[1].values, (0.,1.,0.,0.,-1.))
        self.assertEqual(expected.simulation['statistics']['funding'], '-0.01')
        saved = []
        self.driver().run(pause_after=3, checkpoint=lambda d:saved.append(loads(canonical(d.checkpoint()))))
        resumed = self.driver()
        resumed.restore(saved[0])
        resumed.run()
        self.assertEqual(resumed.finish(data_identity(self.data)), expected)
        saved[0]['simulation']['broker']['pending_rates'] = {}
        with self.assertRaises(ValueError):
            self.driver().restore(saved[0])

    def test_linear_and_incompatible_profiles(self):
        self.prepare(False)
        driver = self.driver()
        driver.run()
        self.assertEqual(driver.finish(data_identity(self.data)).outputs[0].values, (1000,1000,1100,1000,1000))
        for overrides in [dict(inverse=True), dict(as_of=299999), dict(multiplier=0)]:
            with self.assertRaises(ValueError):
                offline(self.history,'contract',dict(self.args,**overrides))
        with self.assertRaisesRegex(ValueError, 'fixed-size'):
            self.driver(self.session.compile(CODE.replace('initial_capital=1000', 'initial_capital=1000,pyramiding=2')))

    def test_worker_persists_unposted_funding(self):
        self.prepare()
        manager = self.history.manager
        code = manager.freeze_input(dict(source=CODE, source_name='inverse.pine'))
        job = manager.submit(dict(schema_version='openpine.job-request.2', input_ref=code,
                                  snapshot_id=self.ref, timeout_seconds=60), pause_after=3)['job_id']
        for target in ('paused','succeeded'):
            if target == 'succeeded':
                manager.resume(job)
            deadline = time.monotonic()+120
            while time.monotonic() < deadline:
                state = manager.get(job)
                if state['status'] in (target,'failed','timed_out','cancelled'):
                    break
                time.sleep(.05)
            self.assertEqual(state['status'], target, state)
        self.assertEqual(state['resumed_from_bar'], 3)
        result = manager.result(job)['result']
        self.assertEqual(result['outputs'][1]['values'], [0,1,0,0,-1])
        self.assertEqual(result['simulation']['statistics']['funding'], '-0.01')
        self.assertEqual(result['simulation']['execution_model']['profile'], 'openpine.fixed-contract.1')
