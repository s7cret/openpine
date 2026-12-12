'''Independent values for the 108 legacy and modern array review rows.'''
from itertools import batched
import re
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from packages.marketdata import read_bars
from tools.array_scalar_fixtures import SETUP, witness
from tools.array_scalar_contracts import OPERATIONS
from tools.batch_array import gap
from tools.numeric_batch import family
from tools.specification import ROOT


LEGACY = {
    'avg': ('array.avg(a)', 4.),
    'clear': ('array.clear(a)\narray.size(a)', 0),
    'concat': ('array.size(array.concat(id2=b,id1=a))', 8),
    'copy': ('array.get(array.copy(a),2)', 6.),
    'covariance': ('array.covariance(id2=b,id1=a)', -4.),
    'fill': ('array.fill(value=9.,id=a)\narray.get(a,3)', 9.),
    'from': ('array.get(array.from(2,7),1)', 7),
    'get': ('array.get(index=2,id=a)', 6.),
    'includes': ('array.includes(value=6.,id=a) ? 1 : 0', 1),
    'indexof': ('array.indexof(value=6.,id=a)', 2),
    'insert': ('array.insert(value=8.,index=2,id=a)\narray.get(a,2)', 8.),
    'join': ('array.join(separator=":",id=a)=="2:2:6:6" ? 1 : 0', 1),
    'lastindexof': ('array.lastindexof(value=6.,id=a)', 3),
    'max': ('array.max(a)', 6.),
    'median': ('array.median(a)', 4.),
    'min': ('array.min(a)', 2.),
    'mode': ('array.mode(a)', 2.),
    'pop': ('array.pop(a)', 6.),
    'push': ('array.push(value=9.,id=a)\narray.get(a,4)', 9.),
    'range': ('array.range(a)', 4.),
    'remove': ('array.remove(index=2,id=a)', 6.),
    'reverse': ('array.reverse(a)\narray.get(a,0)', 6.),
    'set': ('array.set(value=7.,index=1,id=a)\narray.get(a,1)', 7.),
    'shift': ('array.shift(a)', 2.),
    'size': ('array.size(a)', 4),
    'slice': ('array.get(array.slice(index_to=3,index_from=1,id=a),1)', 6.),
    'sort': ('array.sort(order=order.descending,id=a)\narray.get(a,0)', 6.),
    'standardize': ('array.get(array.standardize(a),0)', -1.),
    'stdev': ('array.stdev(a)', 2.),
    'sum': ('array.sum(a)', 16.),
    'unshift': ('array.unshift(value=9.,id=a)\narray.get(a,0)', 9.),
    'variance': ('array.variance(a)', 4.),
}
ELEMENTS = dict(int='1', float='2.', bool='true', color='color.blue', string='"A"',
                line='line.new(0,1,1,2)', label='label.new(0,1)', box='box.new(0,1,1,0)',
                table='table.new(position.top_left,1,1)')


def legacy_probe(op, index):
    if op.startswith('new_'):
        kind = op[4:]
        return f'plot(array.size(array.new_{kind}(initial_value={ELEMENTS[kind]})))\n', 0
    source, expected = LEGACY[op]
    source = re.sub(r'\ba\b', f'a{index}', source)
    instructions, _, value = source.rpartition('\n')
    return f'a{index}=array.from(2.,2.,6.,6.)\n{instructions}\nplot({value})\n', expected


def modern_probe(row, index):
    op = row['name'][6:]
    if op in OPERATIONS:
        source, output = witness(row, index, 'method')
        return source, output['values'][0]
    if op == 'from':
        if row['result_type_spellings'] == ['array<float>']:
            return 'plot(array.get(array.from(2,3.5),1))\n', 3.5
        return 'plot(array.size(array.from(Sample.new(1,"a"),Sample.new(2,"b"))))\n', 2
    return {
        'every': ('plot(array.every(id=array.from(true,false)) ? 1 : 0)\n', 0),
        'some': ('plot(array.from(false,true).some() ? 1 : 0)\n', 1),
        'join': ('plot(labels.join(separator="|")=="a|b|a" ? 1 : 0)\n', 1),
        'new<type>': ('plot(array.size(array.new<int>(2,3)))\n', 2),
        'new_linefill': ('plot(array.size(array.new_linefill(initial_value=na,size=2)))\n', 2),
        'slice': ('plot(integers.slice(index_to=3,index_from=1).get(1))\n', 6),
    }[op]


class ArrayBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = read_bars(ROOT/'conformance/functions/fixed.json')

    def check_probes(self, version, body, expected):
        header = 'study' if version == 4 else 'indicator'
        program = self.session.compile(f'//@version={version}\n{header}("Array batch")\n{body}')
        result = self.session.execute(import_program(export_program(program)), data=self.data)
        self.assertEqual(len(result.outputs), len(expected))
        for output, (label, value) in zip(result.outputs, expected, strict=True):
            with self.subTest(version=version, entry=label):
                self.assertEqual(output.value_type.base, 'int' if type(value) is int else 'float')
                self.assertEqual(output.values, (value,) * 4)

    def test_numeric_batch_array_overloads(self):
        for version, total in ((4,41),(5,32),(6,35)):
            rows = [r for r in self.session.snapshot.references[version]['entries']
                    if family(version, r) == 'array']
            self.assertEqual(len(rows), total)
            for batch in batched(rows, 16):
                body = 'b=array.from(6.,6.,2.,2.)\n' if version == 4 else SETUP
                expected = []
                for i, row in enumerate(batch):
                    reason = gap(version, row)
                    self.assertTrue(reason is None or reason.strip())
                    source, value = legacy_probe(row['name'][6:],i) if version == 4 else modern_probe(row,i)
                    body += source
                    expected.append((row['entry_id'],value))
                self.check_probes(version,body,expected)

    def test_split_join_saved_artifact(self):
        for version in (4, 5, 6):
            with self.subTest(version=version):
                self.check_probes(version, 'parts=str.split("a::b",":")\n'
                                  'plot(array.join(parts,"-")=="a--b" ? 1 : 0)\n',
                                  [('split-join', 1)])

    def test_v4_constructors_and_heterogeneous_types_across_distinct_arrays(self):
        body = ''
        expected = []
        for i, (kind, initial) in enumerate(ELEMENTS.items()):
            body += (f'v{i}={initial}\nempty{i}=array.new_{kind}()\n'
                     f'items{i}=array.from(v{i},v{i})\n'
                     f'array.push(empty{i},array.get(items{i},1))\n'
                     f'plot(array.size(empty{i})*10+array.size(items{i}))\n')
            expected.append((kind,12))
        self.check_probes(4,body,expected)
