"""Independent values for the 162 pinned trading-batch collection rows."""
from collections import Counter
import copy
from itertools import batched
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.session import Session
from packages.marketdata import read_bars
from tools.specification import ROOT
from tools.trading_batch import family
from tools.trading_collections import gap


def array_probe(version, op, result, overload):
    if op.startswith('binary_search'):
        receiver = ('array.from(Item.new(1),Item.new(4),Item.new(4),Item.new(7))'
                    if overload else 'array.from(1,4,4,7)')
        field = ',sort_field="key"' if overload else ''
        target = 7 if op == 'binary_search' else 4
        expected = {'binary_search': 3, 'binary_search_leftmost': 1, 'binary_search_rightmost': 2}
        return f'array.{op}({receiver},{target}{field})', expected[op]
    if op in ('sort', 'sort_indices'):
        if version == 6:
            setup = 'a@=array.from(Item.new(4),Item.new(9),Item.new(4))\n'
            if op == 'sort_indices':
                return setup+'a@.sort_indices(sort_field="key").get(1)', 2
            return setup+'a@.sort(sort_field=0)\na@.get(2).key', 9
        if op == 'sort_indices':
            return 'array.get(array.sort_indices(array.from(4,9,4)),2)', 1
        return 'a@=array.from(4,9,4)\narray.sort(a@,order.descending)\narray.get(a@,0)', 9
    if op == 'from':
        if result == 'array<float>':
            return 'array.get(array.from(1,3.5),0)', 1.
        return 'array.from(Item.new(9)).get(0).key', 9
    floating = 'float' in result and version != 4
    a = 'array.from(1.,4.,4.,9.)' if floating else 'array.from(1,4,4,9)'
    if op == 'standardize':
        pair = 'array.from(1.,5.)' if floating else 'array.from(1,5)'
        return f'array.get(array.standardize({pair}),0)', -1. if floating else -1
    return {
        'avg': ('array.avg(array.from(-4,-1))', -2.5 if version == 4 else -2),
        'covariance': ('array.covariance(array.from(1,5),array.from(6.,2.))', -4.),
        'includes': ('array.includes(array.from(2.,4.),4.) ? 1 : 0', 1),
        'indexof': ('array.indexof(array.from(2.,4.,4.),4.)', 1),
        'lastindexof': ('array.lastindexof(array.from(2.,4.,4.),4.)', 2),
        'join': ('array.join(array.from(1.,2.5),"|")=="1|2.5" ? 1 : 0', 1),
        'median': ('array.median(array.from(-5,-2))', -3),
        'max': (f'array.max({a},1)', 4. if floating else 4),
        'min': (f'array.min({a},2)', 4. if floating else 4),
        'mode': (f'array.mode({a})', 4. if floating else 4),
        'new<type>': ('array.new<Item>(2,Item.new(3)).get(1).key', 3),
        'new_linefill': ('array.size(array.new_linefill(3,na))', 3),
        'percentile_linear_interpolation': (f'array.percentile_linear_interpolation({a},25)', 3.25 if floating else 3),
        'percentrank': ('array.percentrank(array.from(1,4,4),0)', 33),
        'slice': ('a@=array.from(1,2,3)\nb@=array.slice(a@,1,3)\narray.set(b@,1,8)\narray.get(a@,2)', 8),
        'stdev': ('array.stdev(array.from(-1,4))', 2),
        'variance': ('array.variance(array.from(-1,4))', 6),
    }[op]


def matrix_probe(version, op, result, overload):
    floating = 'float' in result
    t = 'float' if floating else 'int'
    a = f'matrix.new<{t}>(1,1,-1)'
    x = -1. if floating or op in ('inv', 'pinv', 'eigenvalues', 'eigenvectors') else -1
    if op in ('add_row', 'add_col', 'remove_row', 'remove_col'):
        row = op.endswith('row')
        at = 'row' if row else 'column'
        setup = 'm@=matrix.new<int>(1,1,7)\n'
        if op.startswith('remove'):
            return setup+f'matrix.{op}(m@,{at}=0).get(0)', 7
        if version == 5 and not overload:
            return setup+f'matrix.{op}(m@,{at}=0)\nna(m@.get(0,0)) ? 1 : 0', 1
        return setup+f'matrix.{op}(m@,{at}=0,array_id=array.from(3))\nm@.get(0,0)', 3
    if op == 'sort':
        if overload:
            return ('m@=matrix.new<Item>(2,1,Item.new(7))\nm@.set(1,0,Item.new(2))\n'
                    'm@.sort(sort_field="key")\nm@.get(0,0).key'), 2
        return 'm@=matrix.new<int>(2,1,7)\nm@.set(1,0,2)\nm@.sort()\nm@.get(0,0)', 2
    if op == 'mult' and overload == 3:
        return 'matrix.new<int>(1,2,3).mult(array.from(1.,2.5)).get(0)', 10.5
    return {
        'new<type>': ('matrix.new<Item>(2,2,Item.new(6)).get(0,1).key', 6),
        'avg': (f'{a}.avg()', x),
        'median': ('m@=matrix.new<int>(1,2,-5)\nm@.set(0,1,-2)\nm@.median()', -3),
        'det': (f'{a}.det()', x),
        'eigenvalues': (f'{a}.eigenvalues().get(0)', x),
        'eigenvectors': (f'{a}.eigenvectors().get(0,0)', -x),
        'inv': (f'{a}.inv().get(0,0)', x),
        'pinv': (f'{a}.pinv().get(0,0)', x),
        'pow': (f'{a}.pow(-3).get(0,0)', x),
        'rank': ('matrix.new<int>(2,3,7).rank()', 1),
        'is_stochastic': ('matrix.new<float>(2,2,0.5).is_stochastic() ? 1 : 0', 1),
        'kron': (f'{a}.kron(matrix.new<int>(1,2,3)).get(0,1)', -3.),
        'diff': (f'{a}.diff(2).get(0,0)', x-2),
        'sum': (f'{a}.sum(2).get(0,0)', x+2),
        'mult': (f'{a}.mult(matrix.new<int>(1,1,2)).get(0,0)', x*2),
    }[op]


def map_probe(version, op, result, overload):
    setup = 'm@=map.new<string,int>()\nm@.put("b",7)\nm@.put("a",2)\n'
    body, expected = {
        'new<type,type>': ('map.new<color,Item>().size()', 0),
        'clear': ('map.clear(m@)\nm@.size()', 0),
        'contains': ('map.contains(key="a",id=m@) ? 1 : 0', 1),
        'copy': ('c@=m@.copy()\nc@.clear()\nm@.size()', 2),
        'get': ('map.get(key="b",id=m@)', 7),
        'keys': ('m@.put("b",9)\nm@.keys().join(",")=="b,a" ? 1 : 0', 1),
        'put': ('map.put(value=3,key="a",id=m@)', 2),
        'put_all': ('c@=map.new<string,int>()\nc@.put("b",9)\nc@.put("z",5)\n'
                    'map.put_all(id2=c@,id=m@)\nm@.values().join("")=="925" ? 1 : 0', 1),
        'remove': ('map.remove(m@,"b")', 7),
        'size': ('map.size(m@)', 2),
        'values': ('v@=m@.values()\nm@.put("b",9)\nv@.get(0)', 7),
    }[op]
    return setup+body, expected


class TradingCollectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = read_bars(ROOT/'conformance/functions/fixed.json')

    def program(self, version, body):
        header = 'study' if version == 4 else 'indicator'
        source = f'//@version={version}\n{header}("Collections")\n{body}\n'
        return import_program(export_program(self.session.compile(source)))

    def check(self, version, body, expected):
        p = self.program(version, body)
        result = self.session.execute(p, data=self.data)
        self.assertEqual(len(result.outputs), len(expected))
        for output, (label, value) in zip(result.outputs, expected, strict=True):
            with self.subTest(version=version, row=label):
                self.assertEqual(output.value_type.base, 'int' if type(value) is int else 'float')
                self.assertEqual(output.values, (value,) * 4)

    def test_pinned_overloads(self):
        counts = Counter()
        for version in (4, 5, 6):
            for group, probe in [('map', map_probe), ('array', array_probe), ('matrix', matrix_probe)]:
                rows = [r for r in self.session.snapshot.references[version]['entries']
                        if family(version, r) == group]
                for batch in batched(rows, 16):
                    body = '' if version == 4 else 'type Item\n    int key\n'
                    expected = []
                    for i, row in enumerate(batch):
                        reason = gap(version, row)
                        self.assertTrue(reason is None or reason.strip())
                        counts[group] += 1
                        op = row['name'].split('.')[1]
                        overload = int(row['entry_id'].split(':')[-1])
                        code, value = probe(version, op, row['result_type_spellings'][0], overload)
                        setup, _, expr = code.replace('@', str(i)).rpartition('\n')
                        body += f'{setup}\nplot({expr})\n'
                        expected.append((row['entry_id'], value))
                    with self.subTest(version=version, group=group, first=batch[0]['name']):
                        self.check(version, body, expected)
        self.assertEqual(counts, {'map': 22, 'array': 75, 'matrix': 65})

    def reject(self, version, body, code):
        with self.assertRaises(OpenPineError) as err:
            self.session.execute(self.program(version, body+'\nplot(1)'), data=self.data)
        self.assertEqual(err.exception.diagnostic.code, code)

    def test_numeric_domains_and_shared_windows(self):
        for v in (5, 6):
            self.check(v, """
a=array.from(9007199254740992.,9007199254740994.)
plot(a.binary_search(9007199254740993))
plot(a.binary_search_leftmost(9007199254740993))
plot(a.binary_search_rightmost(9007199254740993))
n=array.new<int>(5)
n.set(1,-5)
n.set(3,-2)
plot(n.indexof(na)*10+n.lastindexof(na))
plot(n.min(1))
plot(n.max(1))
plot(n.median())
plot(n.variance(false))
plot(n.stdev(false))
plot(n.percentrank(3))
n.sort()
plot(n.max(0))
plot(n.min(0))
plot(n.binary_search(-5))
plot(n.binary_search_leftmost(0))
plot(n.binary_search_rightmost(0))
b=array.from(0,8,2,6,9)
w=b.slice(1,4)
s=w.slice(1,3)
s.sort(order.descending)
s.push(7)
plot(b.get(2)*100+b.get(3)*10+b.get(4))
plot(w.size()*10+s.size())
plot(str.length(array.new_string(40960,"x").join("")))
""", list(enumerate([-1, 0, 1, 4, -2, -5, -3, 4, 2, 100, -2, -5, 0, 1, 2, 627, 33, 40960])))
            self.reject(v, 'a=array.from(1,2)\na.min(2)', 'ARRAY_RANK')
            self.reject(v, 'a=array.from(1,2)\ns=a.slice(0,2)\na.pop()\ns.size()', 'ARRAY_SLICE_BOUNDS')
            self.reject(v, 'array.new_int(1).binary_search(3)', 'ARRAY_SEARCH_NA')
        self.reject(4, 's=array.join(array.new_string(4097,"x"),"")', 'SCALAR_LIMIT')

    def test_matrix_position_shape_and_powers(self):
        for v in (5, 6):
            self.check(v, """
m=matrix.new<int>(0,2)
m.add_row(0,array.from(3,4))
m.add_row(0,array.from(1,2))
removed=m.remove_col(0)
plot(removed.get(0)*10+removed.get(1))
m.remove_col()
plot(m.rows()*10+m.columns())
m.add_col(0,array.from(5,6))
plot(m.get(1,0))
plot(matrix.new<int>(3,0).mult(matrix.new<float>(0,2)).get(2,1))
x=matrix.new<float>()
x.add_row(array_id=array.from(3.,1.))
x.add_row(array_id=array.from(5.,2.))
plot(x.det())
plot(x.pow(0).trace())
plot(matrix.new<float>(1,1,2.).pow(-3).get(0,0))
j=matrix.new<int>()
j.add_row(array_id=array.from(1,2))
j.add_row(array_id=array.from(0,1))
plot(j.pow(-5).get(0,1))
plot(j.get(0,1))
plot(j.mult(array.from(2,3)).get(0))
plot(j.kron(j).get(0,3))
""", list(enumerate([13, 20, 6, 0., 1., 2., .125, -10, 2, 8, 4])))
            self.reject(v, 'matrix.new<int>(1,1,2).pow(-1)', 'MATRIX_FRACTIONAL')
            self.reject(v, 'matrix.new<float>(2,2,1.).pow(-2)', 'MATRIX_SINGULAR')
            self.reject(v, 'matrix.new<int>(2,0).add_col(0,array.from(1))', 'MATRIX_ARRAY_SIZE')

    def test_map_reference_aliases_missing_keys_and_order(self):
        for v in (5, 6):
            self.check(v, """
type Entry
    array<int> data
m=map.new<color,Entry>()
item=Entry.new(array.from(1))
m.put(color.red,item)
m.put(color.blue,Entry.new(array.from(1)))
c=m.copy()
v=m.values()
m.remove(color.red)
m.put(color.red,Entry.new(array.from(9)))
m.put_all(m)
item.data.push(7)
plot(v.indexof(item))
plot(v.indexof(Entry.new(array.from(1))))
plot(c.get(color.red).data.get(1))
plot(m.keys().indexof(color.red))
plot(m.get(color.red).data.get(0))
q=map.new<float,int>()
q.put(na,3)
plot(q.put(na,4))
q.put(0.,2)
plot(q.put(-0.,7))
plot(q.size())
p=map.new<int,chart.point>()
p.put(1,chart.point.from_index(0,4))
plot(p.copy().get(1).price)
""", list(enumerate([0, -1, 7, 1, 9, 3, 2, 2, 4.])))
            self.reject(v, 'varip m=map.new<int,line>()', 'MAP_DRAWING_SCOPE')

    def test_drawing_map_checkpoint_rollback(self):
        for v in (5, 6):
            p = self.program(v, """
var map<int,line> m=map.new<int,line>()
if m.size()==0
    m.put(9000,line.new(0,1,1,2))
c=m.copy()
line.set_y1(c.values().get(0),close)
c.clear()
plot(line.get_y1(m.get(9000)))
""")
            def fresh():
                return HistoricalDriver(self.session.validate_program(p).prepare(p),MemorySource(self.data))
            start = fresh()
            start.run(pause_after=2,checkpoint=lambda _: None)
            state = start.evaluation.checkpoint()
            invalid = copy.deepcopy(state)
            row = next(r for r in invalid['heap']['objects'] if 'map_key' in r)
            row['items'][1] = 9000
            with self.assertRaises(ValueError):
                start.evaluation.restore(invalid)
            self.assertEqual(start.evaluation.checkpoint(), state)
            tail = fresh()
            tail.restore(loads(canonical(start.checkpoint())))
            tail.run()
            self.assertEqual(list(tail.evaluation.outputs.values())[0][2], [10.,20.,30.,40.])

    def test_map_drawing_types_and_typed_missing(self):
        for v in (5, 6):
            body = ''
            for kind in ('line','linefill','box','label','table','polyline'):
                body += f"""m_{kind}=map.new<int,{kind}>()
m_{kind}.put(1,na)
plot(m_{kind}.copy().values().includes(na) ? 1 : 0)
"""
            self.check(v, body, list(enumerate([1]*6)))

    def test_realtime_map_slice_alias_rollback(self):
        from packages.execution.realtime import ReplayEngine
        from test_observed_broker import CONTEXT, Sink, tape
        p = self.program(6, """
type Entry
    int hits
var m=map.new<int,Entry>()
var a=array.new<Entry>()
if m.size()==0
    m.put(0,Entry.new(0))
    a.push(m.get(0))
w=a.slice(0,1)
e=w.get(0)
e.hits:=e.hits+1
plot(m.copy().get(0).hits)
""")
        events = tape()
        def fresh():
            sink = Sink()
            return ReplayEngine(self.session, p, (CONTEXT,), 'primary', sink), sink
        full, out = fresh()
        for event in events:
            full.apply(event)
        self.assertEqual([row[-1] for row in out.rows], [1, 2])
        for cut in range(1, len(events)):
            first, prefix = fresh()
            for event in events[:cut]:
                first.apply(event)
            second, tail = fresh()
            second.restore(loads(canonical(first.checkpoint())))
            for event in events[cut:]:
                second.apply(event)
            self.assertEqual(prefix.rows+tail.rows, out.rows)
            self.assertEqual(canonical(second.evaluation.checkpoint()), canonical(full.evaluation.checkpoint()))

    def test_confirmed_footprint_map_recovery_and_type_checks(self):
        from packages.contracts.wire import read_json
        from packages.marketdata import data_identity
        from packages.marketdata.providers import input_snapshot
        from tools.conformance import context_inputs, market_source
        from tools.footprint_fixtures import DIRECTORY
        for kind in ('footprint', 'volume_row'):
            self.reject(5, f'm=map.new<int,{kind}>()', 'FOOTPRINT_VERSION')
            for namespace in ('matrix', 'array'):
                self.reject(5, f'm={namespace}.new<{kind}>()', 'FOOTPRINT_VERSION')
        folder = ROOT / DIRECTORY
        snapshot = input_snapshot(read_json(folder/'primary.json'))
        inputs = context_inputs(folder/'contexts.json', market_inputs=True)
        p = self.program(6, """
footprint fp=request.footprint(2)
var map<int,footprint> m=map.new<int,footprint>()
var rows=map.new<int,volume_row>()
var matrix<footprint> grid=matrix.new<footprint>(1,1,fp)
var saved=array.new<volume_row>(1,fp.poc())
if bar_index==0
    m.put(0,fp)
    rows.put(0,fp.poc())
c=m.copy()
v=c.values()
c.clear()
plot(v.get(0).total_volume())
plot(rows.get(0).total_volume())
plot(grid.get(0,0).total_volume())
plot(saved.get(0).total_volume())
""")
        def fresh():
            return self.session.stream_driver(p,market_source(snapshot),None,**inputs)
        checkpoints = []
        fresh().run(pause_after=2,checkpoint=lambda d: checkpoints.append(loads(canonical(d.checkpoint()))))
        resumed = fresh()
        resumed.restore(checkpoints[0])
        resumed.run()
        result = resumed.finish(data_identity(snapshot.data))
        self.assertEqual([o.values for o in result.outputs], [(17.,)*4,(10.5,)*4]*2)
        invalid = copy.deepcopy(checkpoints[0])
        heap = invalid['primary']['heap']
        pairs = {o['element']:o['refs'] for o in heap['objects'] if 'map_key' in o}
        pairs['footprint'][1] = pairs['volume_row'][1]
        with self.assertRaises(ValueError):
            fresh().restore(invalid)
