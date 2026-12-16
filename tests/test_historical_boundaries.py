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
        # The integer-only length signature still applies to v3 and v4.
        for v in (3, 4):
            for f in ('pivothigh', 'pivotlow'):
                with self.assertRaises(OpenPineError) as error:
                    self.run_body(v, f'plot({f}(close,1.5,1))')
                self.assertEqual(error.exception.diagnostic.code, 'NO_MATCHING_OVERLOAD')

    def test_pivot_plateau_and_fractional_truncation(self):
        for v in (1, 2):
            high, low = self.run_body(v, 'plot(pivothigh(high,1,1))\nplot(pivotlow(low,1,1))')
            self.assertEqual(high.values, (None,None,10.,None,None,None,8.,None))
            self.assertEqual(low.values, (None,None,None,None,2.,None,None,1.))
            for f in ('pivothigh', 'pivotlow'):
                a,b=self.run_body(v, f'plot({f}(close,1.5,1.99))\nplot({f}(close,1,1))')
                self.assertEqual(a.values,b.values)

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
            self.assertEqual([o.values for o in lines], [(i,)*8 for i in (1,0,1,0,1,0,1)])

    def test_stochastic_signed_rows_rectangles_and_tolerance(self):
        for v in (5,6):
            lines=self.run_body(v, '''
a=matrix.new<float>(2,2,1.5)
a.set(0,0,-0.5)
a.set(1,1,-0.5)
plot(a.is_stochastic()?1:0)
plot(matrix.new<float>(2,4,0.25).is_stochastic()?1:0)
plot(matrix.new<float>(2,1,1.0).is_stochastic()?1:0)
plot(matrix.new<float>(2,2,na).is_stochastic()?1:0)
plot(matrix.new<float>(1,1,1.+9.9e-11).is_stochastic()?1:0)
plot(matrix.new<float>(1,1,1.+1e-10).is_stochastic()?1:0)
plot(matrix.new<float>(1,1,1.-1.01e-10).is_stochastic()?1:0)
''')
            self.assertEqual([o.values for o in lines],[(i,)*8 for i in (1,1,1,0,1,0,0)])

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
            for shift in (0,3):
                outputs=self.run_body(v,f"""
a=matrix.new<float>()
a.add_row(0,array.from({shift}.,-1.))
a.add_row(1,array.from(1.,{shift}.))
d=a.eigenvalues()
q=a.eigenvectors()
plot(d.get(0))
plot(d.get(1))
plot(q.get(0,0))
plot(q.get(1,0))
plot(q.get(0,1))
plot(q.get(1,1))
""")
                self.assertEqual([o.values for o in outputs],[(x,)*8 for x in (shift,shift,-1,0,0,1)])

    def test_conjugate_pair_preserves_block_order(self):
        for v in (5,6):
            for tail in (1,7):
                outputs=self.run_body(v,f"""
a=matrix.new<float>()
a.add_row(0,array.from(3.,-2.,0.))
a.add_row(1,array.from(2.,3.,0.))
a.add_row(2,array.from(0.,0.,{tail}.))
d=a.eigenvalues()
plot(d.get(0))
plot(d.get(1))
plot(d.get(2))
""")
                self.assertEqual([o.values for o in outputs],[(x,)*8 for x in (3,3,tail)])

    def test_integral_result_boundaries(self):
        for v in (5, 6):
            lines = self.run_body(v, """
a=matrix.new<int>()
a.add_row(0,array.from(1,2))
a.add_row(1,array.from(3,4))
matrix<int> b=a.inv()
matrix<int> c=matrix.pinv(a)
array<int> d=a.eigenvalues()
matrix<int> e=matrix.eigenvectors(a)
matrix<int> h=b.copy()
h.set(0,0,9)
int z=h.get(1,0)
plot(z)
plot(z+1)
plot(b.get(0,0))
plot(c.get(1,1))
plot(d.get(0)+d.get(1))
plot(e.get(0,0)*e.get(0,0)+e.get(1,0)*e.get(1,0))
plot(a.get(0,0))
""")
            for line,expected in zip(lines,(1.5,2.5,-2.,-.5,5.,1.,1),strict=True):
                for actual in line.values:
                    self.assertAlmostEqual(actual,expected,places=12)

    def test_schur_columns_and_repeated_eigenspace(self):
        for version in (5, 6):
            for rows in (((1,2,3),(4,5,6),(1,0,9)), ((1,1,1),)*3):
                body = 'a=matrix.new<int>()\n'
                for i,row in enumerate(rows):
                    body += f'a.add_row({i},array.from{row})\n'
                body += 'w=a.eigenvalues()\nz=a.eigenvectors()\nplot(z.rank())\n'
                for j in range(3):
                    body += f'plot(w.get({j}))\n'
                    body += ''.join(f'plot(z.get({i},{j}))\n' for i in range(3))
                out = self.run_body(version, body)
                self.assertEqual(out[0].values, (3,)*8)
                for j in range(3):
                    for root,*col in zip(*(o.values for o in out[1+4*j:5+4*j]), strict=True):
                        for row,component in zip(rows,col,strict=True):
                            self.assertAlmostEqual(sum(a*b for a,b in zip(row,col)), root*component, places=10)
