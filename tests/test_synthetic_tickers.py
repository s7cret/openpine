import unittest
from copy import deepcopy

from apps.openpine.launches import requirements_for
from packages.contracts import BarFrame, HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.contexts import MarketContext
from packages.contracts.synthetic_tickers import CandleView
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.session import Session
from packages.execution.synthetic_candles import SyntheticCandles
from packages.marketdata import data_identity, read_bars
from tools.conformance import context_inputs, run_cases
from tools.specification import ROOT
from tools import synthetic_tickers_fixtures as fixtures


class SyntheticTickerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.folder = ROOT / fixtures.DIRECTORY
        cls.data = read_bars(cls.folder / 'bars.json')
        cls.primary = MarketContext(cls.data.context_id, cls.data.symbol, cls.data.timeframe, 'uploaded-file.1')

    def test_independent_oracle_and_all_versions(self):
        report = run_cases(self.session, cases_path=fixtures.CASES)
        self.assertEqual(report['executed_programs'], 11)

    def test_checkpoint_retains_each_dynamic_view_and_same_time_observations(self):
        program = import_program(export_program(self.session.compile(fixtures.DYNAMIC)))
        kwargs = context_inputs(self.folder / 'dynamic-inputs.json')
        alternate = kwargs['context_sources']

        def driver():
            source = MemorySource(self.data)
            runtime = self.session.validate_program(program)
            contexts = self.session.context_scheduler(program, runtime, source, self.primary, alternate)
            return HistoricalDriver(runtime.prepare(program), source, contexts)

        baseline = driver()
        baseline.run()
        expected = baseline.finish(data_identity(self.data))
        for cut in (1, 3, 5, 7, 10):
            saved = []
            driver().run(pause_after=cut, checkpoint=lambda d: saved.append(loads(canonical(d.checkpoint()))))
            restored = driver()
            restored.restore(saved[0])
            restored.run()
            self.assertEqual(restored.finish(data_identity(self.data)), expected, cut)
            bad = deepcopy(saved[0])
            state = next(value for key, value in bad['groups'].items() if ':synthetic:' in key)
            state['synthetic']['count'] = -1
            with self.assertRaisesRegex(ValueError, 'synthetic candle checkpoint coordinates'):
                driver().restore(bad)
        requirements = requirements_for(program, 'artifact', primary_context=self.primary)
        self.assertEqual([(row['symbol'], row['timeframe']) for row in requirements['contexts']],
                         [('TEST:A','1'),('TEST:B','1')])
        configured = [request for row in requirements['contexts'] for request in row['requests']
                      if request.get('candle_type') == 'renko']
        self.assertEqual({request['synthetic_settings']['size'] for request in configured}, {2,4})
        self.assertTrue(all(not request['historical_future'] for request in configured))

    def test_synthetic_signal_keeps_market_order_prices(self):
        program = import_program(export_program(self.session.compile(fixtures.STRATEGY)))
        result = self.session.execute(program, data=self.data)
        fills = [row['value'] for row in result.simulation['events'] if row['kind'] == 'fill']
        self.assertEqual([(fill['bar_index'], fill['price']) for fill in fills], [(2, '15')])

    def test_worker_budget_counts_independent_readers_on_one_snapshot(self):
        from packages.contracts.lower_tf import io_policy

        plots = '\n'.join(
            f'plot(request.security(ticker.renko("TEST:A","Traditional",{size}),"1",close))'
            for size in (1,2,2,3,4,5,6,7)
        )
        program = self.session.compile('//@version=6\nindicator("Reader budget")\n' + plots)
        budget = io_policy(program,128,0,primary=self.primary)
        # Seven independent transforms, one primary reader, the result writer
        # and one temporary reader for cursor validation.
        self.assertEqual(budget['io_slots'], 10)
        self.assertLess(budget['per_io_mb'], 8)

    def test_renko_atr_warmup_and_wick_sources(self):
        def candles(view, rows):
            transform = SyntheticCandles(view)
            return [tuple((bar.open,bar.high,bar.low,bar.close) for bar in transform.advance(
                BarFrame('market', i, i*60000, c, o, h, l), visible_at=(i+1)*60000))
                    for i,(o,h,l,c) in enumerate(rows)]

        rows = [(10, 11, 9, 10), (10, 12, 8, 12), (12, 17, 11, 16)]
        self.assertEqual(candles(CandleView('renko','close','ATR',2,1,False), rows),
                         [(),(),((10.,14.5,10.,14.5),)])
        self.assertEqual(candles(CandleView('renko','close','PercentageLTP',10,1,False),
                                 [(10,10,10,10), (15,15,15,15)]),
                         [(),((10.,11.5,10.,11.5),(11.5,13.,11.5,13.),(13.,14.5,13.,14.5))])
        rows = [(10, 12, 4, 10), (10, 12, 7, 9), (10, 16, 6, 15)]
        self.assertEqual(candles(CandleView('renko','close','Traditional',2,1,True), rows),
                         [(),(),((10.,12.,10.,12.),(12.,14.,12.,14.))])
        self.assertEqual(candles(CandleView('renko','ohlc','Traditional',5,1,False),
                                 [(10,10,10,10), (10,16,4,15)]),
                         [(),((10.,10.,5.,5.),(10.,15.,10.,15.))])

    def test_renko_millisecond_open_and_resume(self):
        program = self.session.compile("""//@version=6
indicator("Renko millisecond boundary")
r=ticker.renko("TEST:A","Traditional",2)
plot(request.security(r,"1",time,lookahead=barmerge.lookahead_on))
plot(request.security(r,"1",close,lookahead=barmerge.lookahead_on,gaps=barmerge.gaps_on))
""")
        def driver():
            src = MemorySource(self.data)
            runtime = self.session.validate_program(program)
            contexts = self.session.context_scheduler(program, runtime, src, self.primary, ())
            return HistoricalDriver(runtime.prepare(program), src, contexts)
        base = driver()
        base.run()
        expected = base.finish(data_identity(self.data))
        # Close jumps from 13 to 16. The bricks 14 and 16 carry offsets 0
        # and 1. Close 15 on the next candle doesn't generate another brick.
        self.assertEqual(expected.outputs[0].values[:4], (None, 60000, 120000, 120001))
        self.assertEqual(expected.outputs[1].values[:4], (None, 12., 14., 16.))
        saved = []
        driver().run(pause_after=3, checkpoint=lambda d: saved.append(loads(canonical(d.checkpoint()))))
        restored = driver()
        restored.restore(saved[0])
        restored.run()
        self.assertEqual(restored.finish(data_identity(self.data)), expected)
        state = next(v for k,v in saved[0]['groups'].items() if ':synthetic:' in k)
        state['brick_offset'] = -1
        with self.assertRaisesRegex(ValueError, 'Renko millisecond'):
            driver().restore(saved[0])

    def test_renko_wicks_belong_to_first_brick_across_recovery(self):
        for sign in (-1, 1):
            view = CandleView('renko','close','Traditional',2.,1,True)
            c = SyntheticCandles(view)
            def step(i, price):
                x = sign * price
                return c.advance(BarFrame('m',i,i*60000,x,x,x,x),visible_at=(i+1)*60000)
            step(0, 10)
            step(1, 12)
            self.assertEqual(step(2, 9), [])
            state = c.state()
            c = SyntheticCandles(view)
            c.restore(state, 3, 120000)
            a,b = step(3, 16)
            self.assertEqual((a.low,a.high), (9.,14.) if sign>0 else (-14.,-9.))
            self.assertEqual((b.low,b.high), (14.,16.) if sign>0 else (-16.,-14.))

    def test_rejects_incomplete_and_excessive_input(self):
        transform = SyntheticCandles(CandleView('renko','close','Traditional',0.01,1,False))
        with self.assertRaisesRegex(OpenPineError, 'complete finite'):
            transform.advance(BarFrame('market',0,0,10,10,10), visible_at=60000)
        transform.advance(BarFrame('market',0,0,10,10,10,10), visible_at=60000)
        with self.assertRaisesRegex(OpenPineError, 'brick limit'):
            transform.advance(BarFrame('market',1,60000,100,10,100,10), visible_at=120000)


if __name__ == '__main__':
    unittest.main()
