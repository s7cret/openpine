"""Archived August fixed tickers and data-sensitive counterexamples."""
from dataclasses import replace
import unittest

from packages.contracts import BarFrame, HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.contexts import ContextBinding, MarketContext
from packages.contracts.synthetic_tickers import CandleView
from packages.execution.driver import MemorySource
from packages.execution.synthetic_candles import SyntheticCandles
from packages.contracts.wire import canonical, loads
from packages.marketdata import data_identity, read_bars
from packages.marketdata.providers import make_snapshot
from packages.runtime.footprint import aggregate
from tests.test_trading_data import SavedSession
from tools.pivots_fixtures import source
from tools.specification import ROOT


class HistoricalSymbols(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = SavedSession(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = read_bars(ROOT/'conformance/synthetic-tickers/bars.json')

    def test_variable_constructor_and_session_routes(self):
        for v in (1, 2):
            for session in ('regular', 'extended'):
                key = f'TEST:A~pine~{session}...'
                market = replace(self.data, context_id=session, symbol=key,
                                 bars=tuple(replace(b, close=b.high) for b in self.data.bars))
                context = MarketContext(session, key, '1', 'uploaded-file.1')
                snapshot = make_snapshot(market, {'provider': context.source, 'gap_policy': 'preserve'})
                routes = [(ContextBinding(context, snapshot.sha256), MemorySource(market))]
                program = self.s.compile(source(v, f'''plot(tickerid(syminfo.prefix,ticker)==tickerid?1:0)
plot(security(tickerid(syminfo.prefix,ticker,syminfo.session),"1",close))
plot(security(tickerid("TEST","A",session.{session}),"1",close))'''))
                with self.assertRaises(OpenPineError):
                    self.s.execute(program, data=self.data)
                out = self.s.execute(program, data=self.data, context_sources=routes).outputs
                self.assertEqual(out[0].values, (1,)*len(self.data.bars))
                self.assertEqual(out[1].values, tuple(b.close for b in self.data.bars))
                self.assertEqual(out[2].values, tuple(b.high for b in self.data.bars))

    def test_invalid_shapes_and_session(self):
        for v in (1, 2):
            for args in ('"TEST"', '"TEST","A",42', '"TEST","A","regular","splits"', '"TEST",close'):
                with self.subTest(v=v,args=args), self.assertRaises(OpenPineError):
                    self.s.compile(source(v, f'plot(tickerid({args})==tickerid?1:0)'))
            with self.assertRaises(OpenPineError):
                self.s.execute(self.s.compile(source(v, 'plot(tickerid("TEST","A","bad")==tickerid?1:0)')),
                               data=self.data)

    def test_linebreak_v2_source_position_and_aliases(self):
        body = '\n'.join(f'plot(security(linebreak(tickerid,"{field}",2),"1",close))'
                         for field in ('open','close','ohcl4','ohlc4','high','low','hl2','hlc3'))
        out = self.s.execute(self.s.compile(source(2, body)), data=self.data).outputs
        self.assertEqual(out[0].values[:8], (None,12.,15.,15.,15.,8.,7.,7.))
        self.assertEqual(out[1].values[:8], (None,13.,16.,16.,16.,9.,8.,8.))
        self.assertEqual(out[2].values, out[3].values)
        for args in ('tickerid,2','tickerid,2,"open"','tickerid,"open",1.5','tickerid,"bad",2','tickerid,"close",0'):
            with self.subTest(args=args), self.assertRaises(OpenPineError):
                self.s.execute(self.s.compile(source(2,f'plot(security(linebreak({args}),"1",close))')), data=self.data)

    def test_session_and_linebreak_restored_at_reversal(self):
        for v in (1, 2):
            program = self.s.compile(source(v, 'target=tickerid(syminfo.prefix,ticker,syminfo.session)\n'
                                                'plot(security(linebreak(target,"close",2),"1",close))'))

            def driver():
                return self.s.stream_driver(program,MemorySource(self.data),None)

            saved = []
            baseline = driver()
            baseline.run(pause_after=4, checkpoint=lambda d: saved.append(loads(canonical(d.checkpoint()))))
            restored = driver()
            restored.restore(saved[0])
            restored.run()
            self.assertEqual(restored.finish(data_identity(self.data)).outputs,
                             self.s.execute(program,data=self.data).outputs)

    def test_same_ohlc_distinct_swing_order(self):
        # Both tapes start and finish at 100 and hit the same high and low.
        for kind in ('pointfigure', 'kagi', 'renko'):
            paths = []
            for a,b in ((104,96),(96,104)):
                c = SyntheticCandles(CandleView(kind,'close','Traditional',1.,2,False))
                frame = BarFrame('test',0,0,100.,100.,100.,100.,1.)
                c.advance(frame,visible_at=60000)
                tape = [[60000,100,max(100,a),min(100,a),a,.25],
                        [80000,a,104,96,b,.5],[100000,b,max(100,b),min(100,b),100,.25]]
                result = c.advance(replace(frame,time=60000,high=104.,low=96.),visible_at=120000,lower=tape)
                self.assertTrue(all(bar.observation_time_ms==120000 for bar in result))
                paths.append([bar.close for bar in result])
            self.assertNotEqual(paths[0],paths[1],kind)
            self.assertEqual(paths[0],[200.-x for x in paths[1]],kind)

    def test_footprint_equal_volume_distinct_bins(self):
        coarse = aggregate([(9,11,11,8,0)],'1',1,70,300)
        fine = aggregate([(9,10,10,3,0),(10,11,11,5,0)],'1',1,70,300)
        self.assertEqual(coarse[0],fine[0])
        self.assertEqual([row[2] for row in coarse[1]],[0,0,8])
        self.assertEqual([row[2] for row in fine[1]],[0,3,5])
