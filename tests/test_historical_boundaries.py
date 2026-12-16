"""Controls for the 24 unresolved scalar and matrix IDs, not external observations."""
import unittest
from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from packages.marketdata import read_bars
from tools.pivots_fixtures import source
from tools.specification import ROOT


class BoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = read_bars(ROOT / 'conformance/pivots/bars.json')

    def run_body(self, version, body):
        program = import_program(export_program(self.session.compile(source(version, body))))
        return self.session.execute(program, data=self.data).outputs

    def test_extensions_do_not_establish_v2_availability(self):
        flow, williams = self.run_body(2, 'plot(mfi(close,2))\nplot(wpr(2))')
        # Up at 9 and down at 8, both with volume 2. Range is [7,10].
        self.assertAlmostEqual(flow.values[2], 100 * 9 / 17)
        self.assertAlmostEqual(williams.values[2], -200 / 3)

    def test_pivot_plateau_and_fractional_rejection(self):
        for v in (1, 2):
            high, low = self.run_body(v, 'plot(pivothigh(high,1,1))\nplot(pivotlow(low,1,1))')
            self.assertEqual(high.values, (None,None,10.,None,None,None,None,None))
            self.assertEqual(low.values, (None,None,None,None,2.,None,None,1.))
            for f in ('pivothigh', 'pivotlow'):
                with self.assertRaises(OpenPineError):
                    self.run_body(v, f'plot({f}(close,1.5,1))')

    def test_numeric_bool_control_and_matrix_axis(self):
        for v in (5, 6):
            lines = self.run_body(v, """
i=input.int(1)
f=input.float(0.0)
plot(bool(i)?1:0)
plot(bool(f)?1:0)
a=matrix.new<float>(2,2,0.)
a.set(0,0,1.)
a.set(1,0,0.25)
a.set(1,1,0.75)
plot(a.is_stochastic()?1:0)
plot(a.transpose().is_stochastic()?1:0)
plot(matrix.new<int>(2,3,7).rank())
plot(matrix.new<int>(2,3,0).rank())
a.set(1,1,0.75000000000001)
plot(a.is_stochastic()?1:0)
""")
            self.assertEqual([o.values for o in lines], [(i,)*8 for i in (1,0,1,0,1,0,0)])

    def test_non_diagonal_basis_and_complex_pair(self):
        for v in (5, 6):
            lines = self.run_body(v, """
a=matrix.new<float>()
a.add_row(0,array.from(3.,1.))
a.add_row(1,array.from(0.,2.))
w=a.eigenvalues()
q=a.eigenvectors()
plot(q.rank())
plot(math.abs((3.-w.get(0))*q.get(0,0)+q.get(1,0)))
plot(math.abs((3.-w.get(1))*q.get(0,1)+q.get(1,1)))
""")
            self.assertEqual(lines[0].values, (2,)*8)
            for line in lines[1:]:
                self.assertLess(max(line.values), 1e-12)
            for name in ('eigenvalues', 'eigenvectors'):
                with self.assertRaises(OpenPineError) as caught:
                    self.run_body(v, f"""
a=matrix.new<float>()
a.add_row(0,array.from(0.,-1.))
a.add_row(1,array.from(1.,0.))
x=a.{name}()
plot(close)
""")
                self.assertEqual(caught.exception.diagnostic.code, 'MATRIX_COMPLEX')

    def test_integral_result_boundaries(self):
        for v in (5, 6):
            for name in ('inv', 'pinv', 'eigenvalues', 'eigenvectors'):
                with self.assertRaises(OpenPineError) as caught:
                    self.run_body(v, f"""
a=matrix.new<int>()
a.add_row(0,array.from(1,2))
a.add_row(1,array.from(3,4))
x=a.{name}()
plot(close)
""")
                self.assertEqual(caught.exception.diagnostic.code, 'MATRIX_FRACTIONAL')
