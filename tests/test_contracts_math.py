"""Independent arithmetic checks of v5/v6 casts and matrix contracts."""
from fractions import Fraction
from itertools import combinations, permutations
import unittest

from tests import test_all_coll as collections


def determinant(rows):
    if not rows:
        return 1
    return sum((-1)**i * x * determinant([r[:i]+r[i+1:] for r in rows[1:]])
               for i, x in enumerate(rows[0]))


def minor_rank(rows):
    for width in range(min(len(rows), len(rows[0])), 0, -1):
        for selected in combinations(rows, width):
            for cols in combinations(range(len(rows[0])), width):
                if determinant([[r[j] for j in cols] for r in selected]):
                    return width
    return 0


def matrix(name, rows, kind='int'):
    statements = [f'{name}=matrix.new<{kind}>()']
    for row in rows:
        values = ','.join(str(float(x) if kind == 'float' else x) for x in row)
        statements.append(f'{name}.add_row(array_id=array.from({values}))')
    return '\n'.join(statements)+'\n'


class MathContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        collections.Collections.setUpClass()
        cls.session = collections.Collections.session
        cls.data = collections.Collections.data

    program = collections.Collections.program
    check = collections.Collections.check
    reject = collections.Collections.reject

    def test_numeric_rank_of_exactly_dependent_rows(self):
        rows = [[4,-3,0], [1,-1,-5], [13,-9,15]]
        self.assertEqual(minor_rank(rows), 2)
        for v in (5,6):
            body = ''
            expected = []
            for i, order in enumerate(permutations(range(3))):
                for name, sample in [(f'r{i}', [rows[j] for j in order]),
                                     (f'c{i}', [[row[j] for j in order] for row in rows])]:
                    body += matrix(name, sample, 'float')
                    body += f'plot(matrix.rank({name}))\nplot({name}.transpose().rank())\n'
                    expected.extend([(name, 2), (name+' transposed', 2)])
            self.check(v, body, expected)

    def test_constant_matrix_rank_against_minors_and_inverse(self):
        for v in (5,6):
            for kind in ('int','float'):
                body = ''
                expected = []
                for i, rows in enumerate(([[7]], [[0]], [[0]*3]*2, [[7]*3]*2,
                                          [[-2]*2]*3, [[1,2,3],[2,4,6],[3,6,9]],
                                          [[3,2,3],[4,6,6],[7,4,9]])):
                    body += matrix(f'm{i}',rows,kind)
                    body += f'plot(m{i}.rank())\n'
                    expected.append((i,minor_rank(rows)))
                body += 'plot(m0.det())\nmatrix<float> x=m0.inv()\nplot(x.get(0,0))'
                expected += [('det',7 if kind=='int' else 7.), ('inverse',float(Fraction(1,7)))]
                self.check(v,body,expected)

    def test_exact_inverse_and_rectangular_pseudoinverse(self):
        rows = [[3,5],[2,3]]
        d = determinant(rows)
        expected = [Fraction(x,d) for x in (3,-5,-2,3)]
        self.assertTrue(all(x.denominator==1 for x in expected))
        for v in (5,6):
            body = matrix('a',rows)+matrix('b',[[3,0,5],[2,0,3]])
            body += 'matrix<int> i=matrix.inv(a)\nmatrix<int> p=b.pinv()\n'
            for name,height in (('i',2),('p',3)):
                for r in range(height):
                    for c in range(2):
                        body += f'plot({name}.get({r},{c}))\n'
            values = expected+expected[:2]+[0,0]+expected[2:]
            self.check(v,body,list(enumerate(map(float,values))))
            for operation, sample, numerators, denominator in (
                ('inv', [[2,3],[4,5]], (5,-3,-4,2), -2),
                # Rank-one A has A+ = transpose(A) / sum(A_ij^2).
                ('pinv', [[2,4],[1,2]], (2,1,4,2), 25)):
                exact = [Fraction(n,denominator) for n in numerators]
                self.assertTrue(any(x.denominator>1 for x in exact))
                source = matrix('a',sample)
                plots = ''.join(f'plot(b.get({i//2},{i%2}))\n' for i in range(4))
                p = self.program(v,source+f'matrix<int> b=matrix.{operation}(a)\n'+plots)
                outputs = self.session.execute(p,data=self.data).outputs
                for output, value in zip(outputs,exact,strict=True):
                    for actual in output.values:
                        self.assertAlmostEqual(actual,float(value),places=13)

    def test_integer_eigenpairs_and_nonintegral_roots(self):
        # The characteristic polynomial is (x+2)(x-3)(x-5).
        rows = [[0,0,-30],[1,0,1],[0,1,6]]
        for v in (5,6):
            body = matrix('a',rows)+"""
array<int> r=matrix.eigenvalues(a)
matrix<int> u=a.eigenvectors()
plot(u.rank())
"""
            for i in range(3):
                body += f'plot(r.get({i}))\n'
                for j in range(3):
                    body += f'plot(u.get({j},{i}))\n'
            lines = self.session.execute(self.program(v,body),data=self.data).outputs
            self.assertEqual(lines[0].values,(3,)*4)
            for i, root in enumerate((-2,3,5)):
                self.assertTrue(all(abs(x-root)<1e-12 for x in lines[1+4*i].values))
                for vector in zip(*(line.values for line in lines[2+4*i:5+4*i]),strict=True):
                    self.assertTrue(any(vector))
                    for row, x in zip(rows,vector,strict=True):
                        self.assertAlmostEqual(sum(a*b for a,b in zip(row,vector,strict=True)), root*x, places=10)
            for expr in ('a.eigenvalues()', 'matrix.eigenvectors(a)'):
                # Polynomial x^2-2 has no integral root.
                index = '0' if 'values' in expr else '0,0'
                result = self.program(v, matrix('a',[[0,2],[1,0]])+f'x={expr}\nplot(x.get({index}))')
                value = self.session.execute(result,data=self.data).outputs[0].values[0]
                self.assertAlmostEqual(value, 2**.5 if index=='0' else (2/3)**.5)

    def test_bool_cast_keeps_numeric_qualifiers_through_ir(self):
        for v in (5,6):
            p = self.program(v,"""
i=input.int(-2)
j=input.float(0.0)
a=bool(x=i)
b=bool(x=j)
c=bool(x=timeframe.multiplier)
d=bool(x=float(timeframe.multiplier))
e=bool(0)
f=bool(-0.25)
g=bool(bar_index)
h=bool(float(bar_index))
plot(a?1:0)
plot(b?1:0)
plot(e?1:0)
plot(f?1:0)
plot(g?1:0)
plot(h?1:0)
""")
            self.assertEqual([(b.value_type.base,b.value_type.qualifier) for b in p.bindings[2:]],
                             [('bool',q) for q in ('input','simple','const','series') for _ in range(2)])
            lines = self.session.execute(p,data=self.data).outputs
            self.assertEqual([x.values for x in lines],[(1,)*4,(0,)*4,(0,)*4,(1,)*4,(0,1,1,1),(0,1,1,1)])
