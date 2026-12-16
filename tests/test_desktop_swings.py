"""Independent swing labels, confirmation and grid checks on synthetic prices."""
import unittest

from packages.contracts import BarFrame
from packages.contracts.synthetic_tickers import CandleView
from packages.contracts.wire import canonical, loads
from packages.execution.synthetic_candles import SyntheticCandles


class SwingTests(unittest.TestCase):
    def play(self, view, candles):
        engine = SyntheticCandles(view)
        observed = []
        for i, (high, low, close) in enumerate(candles):
            frame = BarFrame('test', i, i*60000, close, close, high, low, 1.)
            for b in engine.advance(frame, visible_at=frame.time+60000):
                observed.append((b.open, b.close, b.time, b.observation_time_ms))
            state = loads(canonical(engine.state()))
            engine = SyntheticCandles(view)
            engine.restore(state, i+1, frame.time)
            if state['count']:
                for key in ('swing_start', 'completed_start'):
                    with self.assertRaises(ValueError):
                        SyntheticCandles(view).restore({**state, key: frame.time+1}, i+1, frame.time)
        return observed

    def test_kagi_label_is_earlier_than_reversal_confirmation(self):
        view = CandleView('kagi','close','Traditional',3.,1,False)
        bars = [(x,x,x) for x in (100,103,109,107,106,98,101)]
        self.assertEqual(self.play(view,bars),[(100,109,0,300000),(109,98,240000,420000)])

    def test_pointfigure_grid_and_continuation_precedence(self):
        view = CandleView('pointfigure','hl','Traditional',2.,3,False)
        # Both thresholds are hit on bars 2 and 4. Continuation wins
        # on each side, even if the opposing move is much larger.
        bars = [(100.1,99.9,100.), (104,101,103), (106,90,91), (107,99,104),
                (120,98,104), (104,97,101)]
        self.assertEqual(self.play(view,bars),[(100,106,0,240000),(104,98,180000,360000)])

    def test_fractional_boxes_and_equal_close(self):
        view = CandleView('pointfigure','close','Traditional',2.5,2,False)
        bars = [(x,x,x) for x in (100.15,105,105,100,95,100)]
        self.assertEqual(self.play(view,bars),[(100,105,0,240000),(102.5,95,180000,360000)])

    def test_security_labels_and_availability_across_versions(self):
        from packages.contracts import HISTORICAL_PROFILE_ID
        from packages.execution.artifacts import export_program, import_program
        from packages.execution.session import Session
        from packages.marketdata import read_bars
        from tools.specification import ROOT

        session = Session(profile_id=HISTORICAL_PROFILE_ID)
        data = read_bars(ROOT / 'conformance/synthetic-tickers/bars.json')
        for v in range(1,7):
            constructor = 'ticker.' if v >= 5 else ''
            request = 'request.security' if v >= 5 else 'security'
            title = 'indicator' if v >= 5 else 'study'
            src = ',"close"' if v <= 3 else ''
            gap = 'true' if v < 3 else 'gaps=barmerge.gaps_on'
            code = f'''//@version={v}
{title}("Synthetic labels")
k={constructor}kagi("TEST:A"{src},3)
p={constructor}pointfigure("TEST:A","close","Traditional",2,2)
plot({request}(k,"1",time,{gap}))
plot({request}(p,"1",time,{gap}))
'''
            program = import_program(export_program(session.compile(code)))
            lines = session.execute(program, data=data).outputs
            for line in lines:
                self.assertEqual(line.values, (None, None, None, None, 0, None, None,
                                               240000, None, 420000, None, 540000))
