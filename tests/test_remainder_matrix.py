"""Reproduce the v5/v6 guide examples and distinguish unresolved contracts."""
from math import isclose, sqrt
import unittest

from tests import test_all_coll as collections


class MatrixReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        collections.Collections.setUpClass()
        cls.session = collections.Collections.session
        cls.data = collections.Collections.data

    program = collections.Collections.program
    check = collections.Collections.check
    reject = collections.Collections.reject

    def test_insert_fresh_integer_vectors_into_float_matrix(self):
        for version in (5, 6):
            self.check(version, """
m=matrix.new<float>()
m.add_row(0,array.from(5,6,7))
matrix.add_row(m,1,array.from(9,10,11))
m.add_row(array_id=array.from(1,2,3),row=0)
m.add_col(array_id=array.from(4,8,12))
matrix.add_row(m,array_id=array.from(13,14,15,16))
for [i,row] in m
    for [j,value] in row
        if value!=4*i+j+1
            runtime.error("Unexpected cell")
plot(m.get(3,3))
plot(m.get(1,0))
""", [('last',16.), ('shifted',5.)])
            self.reject(version, 'm=matrix.new<float>(1,2)\nm.add_col(0,array.from(1,2))',
                        'MATRIX_ARRAY_SIZE')
            self.reject(version, 'm=matrix.new<float>()\na=array.from(1,2)\nm.add_row(0,a)',
                        'METHOD_NO_MATCH')
            self.reject(version, 'm=matrix.new<float>()\nm.add_row(1.5,array.from(1,2))',
                        'METHOD_NO_MATCH')

    def test_insert_preserves_exact_user_overload(self):
        for version in (5, 6):
            self.check(version, """
method add_row(matrix<float> m, int i, array<int> a) => a.get(i)
m=matrix.new<float>()
plot(m.add_row(0,array.from(7,8)))
plot(m.rows())
""", [('user',7), ('unmodified',0)])

    def test_insert_default_vector_vs_explicit_array(self):
        for version in (5, 6):
            for row, col in [('matrix.add_row(m,0)', 'm.add_col()'), ('m.add_row(0)', 'matrix.add_col(m)')]:
                self.check(version, f"""
m=matrix.new<int>(1,1,7)
{row}
{col}
plot(m.rows())
plot(m.columns())
plot(na(m.get(0,0))?1:0)
plot(m.get(1,0))
plot(na(m.get(1,1))?1:0)
matrix.add_col(m,array_id=array.from(9,10))
plot(m.get(1,2))
""", list(enumerate((2,2,1,7,1,10))))

    def test_small_isolated_block_preserves_roots_and_complex_diagnostic(self):
        for version in (5, 6):
            for b,c,d,expected in [
                ('2e-200','1e-200','1e-200',(-1e-200,2e-200,1.)),
                ('1.','1e-200','1e-100',((1-sqrt(5))*5e-101,(1+sqrt(5))*5e-101,1.)),
                ('1.','-1e-200','1e-100',None),
            ]:
                body = f"""
m=matrix.new<float>()
m.add_row(0,array.from(0.,{b},0.))
m.add_row(1,array.from({c},{d},0.))
m.add_row(2,array.from(0.,0.,1.))
"""
                if expected is None:
                    self.reject(version, body+'m.eigenvalues()', 'MATRIX_COMPLEX')
                    self.reject(version, body+'matrix.eigenvectors(m)', 'MATRIX_COMPLEX')
                    continue
                p = self.program(version,body+'v=m.eigenvalues()\nplot(v.get(0))\nplot(v.get(1))\nplot(v.get(2))')
                for line,target in zip(self.session.execute(p,data=self.data).outputs, expected, strict=True):
                    for actual in line.values:
                        self.assertTrue(isclose(actual,target,rel_tol=1e-14),(version,actual,target))

    def test_archived_integer_examples_and_contextual_float_results(self):
        for version in (5, 6):
            body = """
m=matrix.new<int>()
m.add_row(0,array.from(1,2))
m.add_row(1,array.from(3,4))
matrix<float> a=m.inv()
matrix<float> b=matrix.pinv(m)
plot(a.get(1,0))
plot(b.get(1,1))
s=m.mult(2)
matrix<float> u=s.eigenvectors()
v=matrix.new<float>()
v.add_col(array_id=s.eigenvalues())
plot(v.get(0,0))
plot(v.get(1,0))
plot(u.get(0,0)*2+u.get(1,0)*4-v.get(0,0)*u.get(0,0))
"""
            lines = self.session.execute(self.program(version,body),data=self.data).outputs
            for line,target in zip(lines,(1.5,-0.5,5-sqrt(33),5+sqrt(33),0.),strict=True):
                self.assertEqual(line.value_type.base,'float')
                for actual in line.values:
                    self.assertTrue(isclose(actual,target,abs_tol=1e-14),(version,actual,target))
            for call in ('m.inv()', 'matrix.pinv(m)', 's.eigenvalues()', 'matrix.eigenvectors(s)'):
                self.reject(version, body+'x='+call, 'MATRIX_FRACTIONAL')

    def test_numeric_bool_qualifiers(self):
        for version in (5,6):
            p = self.program(version, """
i=input.int(0)
f=input.float(-0.5)
a=bool(i)
b=bool(f)
c=bool(timeframe.multiplier)
d=bool(float(timeframe.multiplier))
e=bool(1)
g=bool(close)
plot(a?1:0)
plot(b?1:0)
""")
            self.assertEqual([(x.value_type.base,x.value_type.qualifier) for x in p.bindings[2:]],
                             [('bool',q) for q in ('input','input','simple','simple','const','series')])
            lines = self.session.execute(p,data=self.data).outputs
            self.assertEqual([x.values for x in lines],[(0,)*4,(1,)*4])
