"""Early synthetic constructors and the information lost by OHLC aggregation."""
from dataclasses import replace
from decimal import Decimal
import unittest

from packages.contracts import BarFrame, HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.synthetic_tickers import CandleView, invoke, split_ticker
from packages.contracts.wire import canonical, loads
from packages.execution.synthetic_candles import SyntheticCandles
from packages.marketdata import read_bars
from packages.runtime.footprint import aggregate
from tests.test_trading_data import SavedSession
from tools.pivots_fixtures import source
from tools.specification import ROOT


class ArchiveChartTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = SavedSession(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = read_bars(ROOT / 'conformance/synthetic-tickers/bars.json')

    def request(self, v, call):
        code = source(v, f'plot(security({call},"1",close))')
        return self.session.execute(self.session.compile(code), data=self.data).outputs[0].values

    def test_archive_constructors_separate_sources_and_styles(self):
        for v in (1, 2):
            for call in ('kagi(tickerid,"hl",2)', 'renko(tickerid,"ohlc","Traditional",1)',
                         'pointfigure(tickerid,"hlc3","ATR",2,2)',
                         'renko(tickerid,"close","PercentageLTP",1)',
                         'pointfigure(tickerid,"hl","PercentageLTP",1,2)',
                         'kagi(tickerid,2)', 'renko(tickerid,"ATR",2)',
                         'pointfigure(tickerid,"hl","ATR",2,1.5)',
                         'renko(tickerid,"close","ATR",1.5)'):
                with self.subTest(version=v, call=call), self.assertRaises(OpenPineError):
                    self.request(v, call)

    def test_source_controls_the_turning_price_after_ir_roundtrip(self):
        for kind, tail in [('kagi', '3'), ('renko', '"Traditional",2'),
                           ('pointfigure', '"Traditional",2,2')]:
            fields = ('open', 'high', 'low', 'close')
            if kind != 'pointfigure':
                fields += ('hl2', 'hlc3', 'ohcl4', 'ohlc4')
            observed = {field: self.request(2, f'{kind}(tickerid,"{field}",{tail})')
                        for field in fields}
            if kind in ('kagi', 'pointfigure'):
                self.assertTrue(all(values == observed['close'] for values in observed.values()))
            else:
                self.assertNotEqual(observed['open'], observed['close'])
            if kind != 'pointfigure':
                self.assertEqual(observed['ohlc4'], observed['ohcl4'])
            else:
                self.assertTrue(any(x is not None for x in self.request(
                    2, 'pointfigure(tickerid,"hl","Traditional",2,2)')))

    def test_modern_source_and_percentage_remain_available(self):
        ticker = invoke('synthetic.renko.modern.2', ('TEST:A','PercentageLTP',1,False,'OHLC'))
        self.assertEqual(split_ticker(ticker), ('TEST:A', CandleView('renko','ohlc','PercentageLTP',1.,1,False)))


class OrderAndVolumeTests(unittest.TestCase):
    frame = BarFrame('test', 0, 0, 100., 100., 100., 100., 1.)

    def test_tick_chronology_survives_checkpoint_without_early_publication(self):
        for kind, source_name in [('renko','ohlc'), ('pointfigure','hl')]:
            view = CandleView(kind, source_name, 'Traditional', 1., 2, False)
            engine = SyntheticCandles(view)
            engine.advance(self.frame, visible_at=60000)
            frozen = canonical(engine.state())
            outputs = []
            for sequence in ((100,104,96,100), (100,96,104,100)):
                restored = SyntheticCandles(view)
                restored.restore(loads(frozen), 1, 0)
                tape = [(60000 + i, price, .25) for i,price in enumerate(sequence)]
                frame = replace(self.frame, time=60000, high=104., low=96.)
                bars = restored.advance(frame, visible_at=120000, prints=tape)
                self.assertEqual({bar.observation_time_ms for bar in bars}, {120000})
                outputs.append([(bar.open, bar.close) for bar in bars])
            self.assertEqual(outputs[0], [(200-a,200-b) for a,b in outputs[1]])
            if kind == 'pointfigure':
                self.assertEqual(outputs[0], [(100,104),(103,96)])
            else:
                self.assertEqual([b for a,b in outputs[0]], [101,102,103,104,102,101,100,99,98,97,96,98,99,100])

    def test_kagi_exact_reversal_publishes_only_finished_segment(self):
        engine = SyntheticCandles(CandleView('kagi','close','Traditional',2.5,1,False))
        for i, price in enumerate((100., 102.5, 105., 102.75, 102.5)):
            frame = replace(self.frame, time=i*60000, open=price, low=price, high=price, close=price)
            bars = engine.advance(frame, visible_at=frame.time+60000)
            if i < 4:
                self.assertFalse(bars)
            if i == 3:
                self.assertEqual(engine.projection(), (100,105))
                saved = canonical(engine.state())
                engine = SyntheticCandles(engine.view)
                engine.restore(loads(saved), i+1, frame.time)
        self.assertEqual([(b.open,b.close,b.observation_time_ms) for b in bars], [(100,105,300000)])
        self.assertEqual(engine.projection(), (105,102.5))

    def test_atr_warmup_and_gap_use_previous_close_once_per_parent(self):
        engine = SyntheticCandles(CandleView('renko','close','ATR',2.,1,False))
        for i, (low, high, close, atr) in enumerate(((99,101,100,2),(103,106,105,4),(104,107,105,3.5))):
            frame = replace(self.frame, time=i*60000, low=low, high=high, open=low, close=close)
            engine.advance(frame, visible_at=frame.time+60000,
                           lower=[[frame.time, low, high, low, close, 1]])
            self.assertEqual(engine.atr, Decimal(str(atr)))
            self.assertEqual(engine.atr_count, min(i+1, 2))

    def test_same_ohlcv_and_delta_can_have_different_control_prices(self):
        # Both sets start and end at 10, cover 9..11 and trade 8 buys and 2 sells.
        def profile(a,b):
            return aggregate([(10,10,10,1,0),(9,9,9,a,0),(11,11,11,b,0),
                              (10,10,10,2,1)],'1',1,70,300)
        left, right = profile(6,1), profile(1,6)
        for result, price in ((left,9),(right,11)):
            totals, rows, poc, *_ = result
            self.assertEqual(totals, (8,2,10,6))
            self.assertEqual(rows[poc][4], price)
            self.assertEqual(sum(r[2] for r in rows), 10)
            self.assertEqual(sum(r[3] for r in rows), 6)
