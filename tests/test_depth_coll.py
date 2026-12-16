"""Second pass over every one of the 122 remaining collection rows."""

from collections import Counter
from itertools import batched
import unittest

from packages.contracts import OpenPineError
from packages.contracts.wire import canonical, loads
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.realtime import ReplayEngine
from tools.depth_batch import family
from tools.depth_coll import gap

import test_trading_collections as probes
from test_observed_broker import CONTEXT, Sink, tape


class CollectionDepthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        probes.TradingCollectionTests.setUpClass()
        cls.session = probes.TradingCollectionTests.session
        cls.data = probes.TradingCollectionTests.data

    # Compile, export and import the same IR before every execution.
    program = probes.TradingCollectionTests.program
    check = probes.TradingCollectionTests.check
    reject = probes.TradingCollectionTests.reject

    def test_selected_contracts(self):
        counts = Counter()
        for v in (4, 5, 6):
            rows = [r for r in self.session.snapshot.references[v]['entries'] if family(v, r) == 'coll']
            for batch in batched(rows, 16):
                body = '' if v == 4 else 'type Item\n    int key\n'
                expected = []
                for i, row in enumerate(batch):
                    namespace, op = row['name'].split('.', 1)
                    counts[namespace] += 1
                    reason = gap(v, row)
                    self.assertTrue(reason is None or reason.strip())
                    probe = {'array':probes.array_probe, 'matrix':probes.matrix_probe, 'map':probes.map_probe}[namespace]
                    code, value = probe(v, op, row['result_type_spellings'][0], int(row['entry_id'].split(':')[-1]))
                    setup, _, expr = code.replace('@', str(i)).rpartition('\n')
                    body += f'{setup}\nplot({expr})\n'
                    expected.append((row['entry_id'], value))
                self.check(v, body, expected)
        self.assertEqual(counts, {'array':63, 'map':2, 'matrix':57})

    def test_unused_drawing_parameters_survive_ir_admission(self):
        for v in (5, 6):
            self.check(v, """
countLines(matrix<line> m) => m.rows()
countLabels(array<label> a) => a.size()
countBoxes(map<int,box> d) => d.size()
plot(1)
""", [('unchanged', 1)])

    def test_explicit_numeric_results_are_fresh(self):
        for v in (5, 6):
            self.check(v, """
a=matrix.new<int>(1,1,2)
matrix<float> b=a.inv()
matrix<float> c=a.pinv()
matrix<float> d=a.pow(-2)
matrix<float> e=a.mult(2)
matrix<float> f=a.sum(a)
matrix<float> g=a.diff(a)
array<float> h=a.mult(array.from(2))
array<float> i=a.eigenvalues()
matrix<float> j=a.eigenvectors()
array<float> k=array.from(1,2,3)
plot(a.get(0,0))
plot(b.get(0,0))
plot(c.get(0,0))
plot(d.get(0,0))
plot(e.get(0,0))
plot(f.get(0,0))
plot(g.get(0,0))
plot(h.get(0))
plot(i.get(0))
plot(j.get(0,0))
plot(k.get(2))
""", list(enumerate([2, .5, .5, .25, 4., 4., 0., 4., 2., 1., 3.])))
            self.check(v, """
a=matrix.new<int>(1,2,1)
a.set(0,1,2)
matrix<float> b=a.pinv()
plot(math.abs(b.get(0,0) - 0.2) < 1e-14 ? 1 : 0)
plot(math.abs(b.get(1,0) - 0.4) < 1e-14 ? 1 : 0)
plot(a.sum(0.5).get(0,0))
plot(a.diff(0.5).get(0,1))
plot(a.mult(2.5).get(0,1))
plot(a.mult(matrix.new<float>(2,1,1.5)).get(0,0))
plot(a.get(0,1))
""", list(enumerate([1, 1, 1.5, 1.5, 5., 4.5, 2])))
            self.reject(v, 'a=matrix.new<int>(1,1,1)\nmatrix<float> b=a', 'ASSIGNMENT_TYPE')
            self.reject(v, 'a=matrix.new<int>(1,1,1)\nmatrix<float> b=a.copy()', 'ASSIGNMENT_TYPE')
            self.reject(v, 'matrix<float> b=matrix.new<int>(2,2,1).inv()', 'MATRIX_SINGULAR')
            self.check(v,'plot(matrix.new<int>(1,1,2).inv().get(0,0))',[(0,0.5)])

    def test_integer_inverse_preserves_distinct_large_coefficients(self):
        for v in (5, 6):
            self.check(v, """
n=9007199254740992
a=matrix.new<int>()
a.add_row(array_id=array.from(n,n+1))
a.add_row(array_id=array.from(n+1,n+2))
matrix<float> b=a.inv()
plot(b.get(0,0))
plot(b.get(1,1))
q=matrix.new<int>()
q.add_row(array_id=array.from(1,2))
q.add_row(array_id=array.from(3,4))
matrix<float> x=q.inv()
plot(x.get(0,0))
plot(x.get(1,0))
plot(x.get(1,1))
""", list(enumerate([-9007199254740994.,-9007199254740992.,-2.,1.5,-.5])))

    def test_rank_scaling_and_signed_truncation(self):
        for v in (5, 6):
            self.check(v, """
m=matrix.new<float>(2,2,0.)
m.set(0,0,1e100)
m.set(1,1,1e-100)
plot(m.rank())
m.set(0,1,1e100)
plot(m.rank())
m.set(1,0,1e-100)
plot(m.rank())
x=array.from(-9007199254740995,-9007199254740992)
q=matrix.new<int>()
q.add_row(array_id=x)
plot(x.avg())
plot(x.median())
plot(q.avg())
plot(q.median())
""", list(enumerate([2,2,1]+[-9007199254740993]*4)))

    def test_typed_missing_and_drawing_aliases_in_functions(self):
        for v in (5, 6):
            self.check(v, """
type Item
    int code
array<int> a=array.from(na,na)
array<line> b=array.from(na,na,na)
array<Item> c=array.from(na,na)
array<string> d=array.from(na,na)
plot(a.indexof(na))
plot(b.lastindexof(na))
plot(c.includes(na) ? 1 : 0)
plot(d.lastindexof(na))
plot(array.new_linefill().size())
plot(array.new_linefill(3).indexof(na))
""", list(enumerate([0,2,1,1,0,0])))
            self.check(v, """
count(array<line> x, map<int,line> y, matrix<line> z) =>
    alias=x
    alias.push(na)
    z.set(0,0,x.get(0))
    y.put(0,z.get(0,0))
    alias.size()+y.size()+z.rows()
copyIds(array<line> x) =>
    result=array.new<line>()
    result.concat(x)
    result
a=array.from(line.new(0,1,1,2))
d=map.new<int,line>()
m=matrix.new<line>(1,1)
plot(count(a,d,m))
plot(a.size())
plot(copyIds(a).size())
plot(line.get_y1(d.get(0)))
line.set_y1(m.get(0,0),5.)
plot(line.get_y1(a.first()))
""", list(enumerate([4,2,2,1.,5.])))
            self.reject(v, 'f(array<line> x) => x.size()\nplot(f(line.all))', 'FUNCTION_ARGUMENT_TYPE')
            self.reject(v, 'varip a=array.new<line>()', 'DRAWING_ARRAY_SCOPE')
            self.reject(v, 'varip m=matrix.new<label>()', 'MATRIX_DRAWING_SCOPE')
            self.reject(v, 'varip d=map.new<int,box>()', 'MAP_DRAWING_SCOPE')

    def test_closed_selectors_and_missing_buckets(self):
        self.check(6, """
type T
    int k
    int alt
a=array.from(T.new(2,1),T.new(1,2))
s=not false and (3/2 > 1) ? "a"+"lt" : "k"
a.sort(sort_field=s)
plot(a.get(0).k)
plot(a.sort_indices(sort_field=math.abs(-1)).get(1))
plot(a.binary_search(1,sort_field=str.length("x")))
m=matrix.new<T>(2,1,a.get(1))
m.set(1,0,a.get(0))
m.sort(sort_field=s)
plot(m.get(0,0).k)
b=array.from("b","","a","a")
q=b.sort_indices(order.descending)
plot(q.get(0))
plot(q.get(3))
b.sort()
plot(b.last()=="" ? 1 : 0)
g=matrix.new<float>()
g.add_row(array_id=array.from(na,1.))
g.add_row(array_id=array.from(2.,2.))
g.add_row(array_id=array.from(1.,3.))
g.sort()
plot(g.get(2,1))
g.sort(order=order.descending)
plot(g.get(0,1))
""", list(enumerate([2,1,0,2,1,3,1,1.,1.])))
        self.reject(6, 'type T\n    int x\na=array.from(T.new(1))\na.sort(sort_field=math.abs(-2))',
                    'ARRAY_SORT_FIELD')

    def test_nested_historical_windows_and_restore(self):
        body = """
var a=array.from(1,2,3)
w=a.slice(0,2)
prior=w[1]
if bar_index>0
    x=prior.slice(0,1)
    x.set(0,9)
plot(a.first())
"""
        self.reject(6, body, 'ARRAY_HISTORY_WRITE')
        self.check(6, body.replace('prior.slice', 'prior.copy().slice'), [('copy',1)])
        self.assertEqual(self.session.execute(self.program(5, body), data=self.data).outputs[0].values,
                         (1,9,9,9))
        p = self.program(6, """
var a=array.from(1,2,3)
var array<int> held=na
w=a.slice(0,2)
if bar_index==1
    held:=w[1]
if bar_index==2
    held.push(9)
plot(a.size())
""")
        def fresh():
            return HistoricalDriver(self.session.validate_program(p).prepare(p),MemorySource(self.data))
        first = fresh()
        first.run(pause_after=2,checkpoint=lambda _: None)
        checkpoint = loads(canonical(first.checkpoint()))
        second = fresh()
        second.restore(checkpoint)
        with self.assertRaises(OpenPineError) as err:
            second.run()
        self.assertEqual(err.exception.diagnostic.code, 'ARRAY_HISTORY_WRITE')

    def test_zero_axes_retain_shape_and_independent_slots(self):
        for v in (5, 6):
            self.check(v, """
m=matrix.new<int>(0,3)
m.add_row(array_id=array.from(5,6,7))
m.add_row(0,array.from(1,2,3))
r=m.remove_row()
plot(r.get(2))
plot(m.get(0,0))
m.remove_row()
plot(m.rows())
plot(m.columns())
n=matrix.new<int>(2,0)
n.add_col(array_id=array.from(1,2))
n.add_col(0,array.from(5,6))
plot(n.remove_col().get(1))
plot(n.get(1,0))
n.remove_col()
plot(n.rows())
plot(n.columns())
""", list(enumerate([7,1,0,3,2,6,2,0])))

    def test_history_mark_is_part_of_the_reference_only(self):
        from packages.runtime.array_checkpoints import decode_reference, encode_reference
        from packages.runtime.arrays import ArrayHeap, ArrayObject, ArrayRef
        heap = ArrayHeap(6)
        heap.objects[1] = ArrayObject('int', [42], 0)
        ref = ArrayRef(1,'int')
        self.assertEqual(encode_reference(ref), {'array_id':1})
        marked = ArrayRef(1,'int',historical=True)
        self.assertEqual(decode_reference(encode_reference(marked), 'array.int', heap), marked)
        self.assertEqual(marked.remap(2), ArrayRef(2,'int',historical=True))
        for bad in (False, 1, None):
            with self.assertRaises(ValueError):
                decode_reference({'array_id':1,'historical':bad}, 'array.int', heap)
        legacy = ArrayHeap(5)
        legacy.objects[1] = heap.objects[1]
        with self.assertRaises(ValueError):
            decode_reference(encode_reference(marked), 'array.int', legacy)

    def test_realtime_point_identity_through_all_restore_cuts(self):
        for v in (5, 6):
            self.cuts(v, """
varip a=array.new<chart.point>()
a.push(chart.point.now(close))
plot(a.size())
plot(a.first().price)
plot(a.size()>=3 ? a.get(2).price : 0.)
""", [1,100.,0.,5,100.,94.])
            self.cuts(v, """
varip a=array.new<chart.point>()
varip m=matrix.new<chart.point>(1,1)
varip d=map.new<int,chart.point>()
p=chart.point.now(close)
a.push(p)
d.put(a.size(),p)
m.set(0,0,d.get(a.size()))
plot(a.size())
plot(m.get(0,0).price)
plot(d.contains(3) ? d.get(3).price : 0.)
""", [1,100.,0.,5,101.,94.])

            self.cuts(v, """
type Bag
    varip array<chart.point> points
varip bags=array.new<Bag>()
if bags.size()==0
    bags.push(Bag.new(array.new<chart.point>()))
b=bags.get(0)
a=b.points
a.push(chart.point.now(close))
plot(a.size())
plot(a.first().price)
plot(a.size()>=3 ? a.get(2).price : 0.)
""", [1,100.,0.,5,100.,94.])

    def cuts(self, version, body, expected):
        p = self.program(version, body)
        events = tape()
        def fresh():
            sink=Sink()
            return ReplayEngine(self.session, p, (CONTEXT,), 'primary', sink), sink
        full, out = fresh()
        for event in events:
            full.apply(event)
        self.assertEqual([r[-1] for r in out.rows], expected)
        for cut in range(1,len(events)):
            first,prefix = fresh()
            for event in events[:cut]:
                first.apply(event)
            second,tail = fresh()
            second.restore(loads(canonical(first.checkpoint())))
            for event in events[cut:]:
                second.apply(event)
            self.assertEqual(prefix.rows + tail.rows, out.rows)
            self.assertEqual(canonical(second.evaluation.checkpoint()),canonical(full.evaluation.checkpoint()))
