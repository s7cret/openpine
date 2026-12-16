"""Public chart arguments and independent short-window controls for Pine v1–v2."""
import unittest
from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from packages.marketdata import read_bars
from tools.pivots_fixtures import source
from tools.specification import ROOT


class EarlyHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = read_bars(ROOT / 'conformance/pivots/bars.json')

    def outputs(self, version, body):
        saved = export_program(self.session.compile(source(version, body)))
        return self.session.execute(import_program(saved), data=self.data).outputs

    def test_public_plot_example_preserves_unshifted_values(self):
        for v in (1, 2):
            line, = self.outputs(v, 'plot(high+low,title="Title",color=#00ffaa,linewidth=2,'
                                 'style=area,transp=70,offset=15,trackprice=true)')
            self.assertEqual(line.values, tuple(b.high + b.low for b in self.data.bars))
            self.assertEqual((line.title, line.linewidth, line.style, line.colors),
                             ('Title', 2, 'area', ('#00FFAA4D',) * 8))
            self.assertEqual((line.offset, line.trackprice), (15, True))

    def test_public_editable_slot_and_offset_on_plot_handles(self):
        for v in (1, 2):
            a, b, band, c = self.outputs(v, '''a=plot(close,"A",blue,circles,2,true,0,0,-1,true,false)
b=plot(close,"B",blue,circles,2,offset=-1,join=true,trackprice=true,editable=false)
fill(a,b)
plot(close,"C",blue,2,circles,true,0,0,-1,true,false)''')
            self.assertEqual(band.references, (a.output_id, b.output_id))
            for line in (a, b, c):
                self.assertEqual((line.style, line.linewidth, line.offset), ('circles', 2, -1))
                self.assertEqual((line.join, line.trackprice, line.editable), (True, True, False))

    def test_public_offset_keeps_restrictions(self):
        for v in (1, 2):
            for args in ('show_last=1', 'dataoffset=-1', 'offset=1,offset=2',
                         'offset=bar_index', 'offset=1.5', 'offset=1,editable=close>open',
                         '"A",blue,line,1,false,0,0,1,false,-1,false'):
                with self.subTest(v=v, args=args), self.assertRaises(OpenPineError):
                    self.session.compile(source(v, 'plot(close,' + args + ')'))

    def test_asymmetric_legs_compare_only_confirmed_neighbours(self):
        bars = self.data.bars
        for v in (1, 2):
            for fn, field, sign in (('pivothigh', 'high', 1), ('pivotlow', 'low', -1)):
                for left, right in ((2, 1), (0, 2), (2, 0), (0, 0)):
                    args = f'{left},{right}'
                    direct, explicit = self.outputs(v, f'plot({fn}({args}))\nplot({fn}({field},{args}))')
                    values = [getattr(bar, field) for bar in bars]
                    expected = [None] * (left + right)
                    for i in range(left, len(values) - right):
                        window = values[i-left:i+right+1]
                        extreme = max(window, key=lambda x: sign * x)
                        expected.append(extreme if values[i] == extreme and extreme not in window[left+1:] else None)
                    self.assertEqual(direct.values, tuple(expected))
                    self.assertEqual(explicit.values, tuple(expected))

    def test_compatibility_extensions_over_all_moving_windows(self):
        bars = self.data.bars
        for n in (1, 2, 3):
            flow, williams = self.outputs(2, f'plot(mfi(close,{n}))\nplot(wpr({n}))')
            for i, bar in enumerate(bars):
                if i < n:
                    self.assertIsNone(flow.values[i])
                else:
                    pairs = list(zip(bars[i-n:i], bars[i-n+1:i+1], strict=True))
                    up = sum(b.close*b.volume for a, b in pairs if a.close < b.close)
                    down = sum(b.close*b.volume for a, b in pairs if a.close > b.close)
                    self.assertEqual(flow.values[i], 100*up/(up+down) if up+down else None)
                # Williams uses the available prefix, the same range as Stoch.
                sample = bars[max(0, i+1-n):i+1]
                high = max(b.high for b in sample)
                low = min(b.low for b in sample)
                self.assertAlmostEqual(williams.values[i], 100*(bar.close-high)/(high-low))

    def test_v2_input_offset_places_the_confirmed_low(self):
        for size in (1, 20):
            line, = self.outputs(2, f"""left=input({size})
right=input({size})
swing=pivotlow(close,left,right)
plot(swing,style=cross,linewidth=8,color=#00FF00,offset=-right)""")
            self.assertEqual((line.style, line.linewidth, line.offset), ('cross', 8, -size))
            self.assertEqual(line.values, (None, None, None, None, 3., None, None, 2.)
                             if size == 1 else (None,) * 8)
