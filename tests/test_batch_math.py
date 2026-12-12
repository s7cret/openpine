"""Independent numerical witnesses for 84 global and 44 namespaced rows."""
from dataclasses import replace
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError, ValueType
from packages.contracts.inputs import settings_for
from packages.contracts.numeric_functions import NumericError, validate_call
from packages.contracts.wire import read_json
from packages.execution.artifacts import export_program, import_program
from packages.execution.environment import source_policy
from packages.execution.session import Session
from packages.marketdata import data_identity, read_bars
from packages.marketdata.providers import input_snapshot
from tools.batch_math import operation
from tools.conformance import market_source
from tools.numeric_aggregates_fixtures import source
from tools.numeric_batch import family
from tools.specification import ROOT


SCALARS = {
    'abs': ('-2.5', 2.5), 'acos': ('1.', 0.), 'asin': ('0.', 0.),
    'atan': ('0.', 0.), 'ceil': ('-1.25', -1.), 'cos': ('0.', 1.),
    'exp': ('0.', 1.), 'floor': ('-1.25', -2.), 'log': ('1.', 0.),
    'log10': ('100.', 2.), 'pow': ('-2., 3.', -8.), 'round': ('-2.5', -2),
    'sign': ('-1.5', -1.), 'sin': ('0.', 0.), 'sqrt': ('25.', 5.),
    'tan': ('0.', 0.), 'toradians': ('0.', 0.), 'todegrees': ('0.', 0.),
}
SETUP = 'whole = input.int(1)\nfraction = input.float(1.5)\n'
TYPED = {
    'const int': ('1', 1), 'const float': ('1.5', 1.5),
    'input int': ('whole', 1), 'input float': ('fraction', 1.5),
    'simple int': ('int(syminfo.mintick * 4)', 1), 'simple float': ('syminfo.mintick', .25),
    'series int': ('bar_index + 1', (1, 2, 3, 4)), 'series float': ('close', (100.125, 100.375, 100.625, 100.875)),
}


def witness(version, row):
    name = row['name'].removeprefix('math.')
    if name in SCALARS:
        args, value = SCALARS[name]
        if name in ('ceil', 'floor') and version >= 3:
            value = int(value)
        qualifier = 'series' if name in ('toradians', 'todegrees') else 'const'
        return args, ValueType('int' if type(value) is int else 'float', qualifier), (value,) * 4
    if name == 'random':
        return '4, 4, 7', ValueType('float', 'series'), (4.,) * 4
    if name == 'sum':
        return 'close, 2', ValueType('float', 'series'), (None, 200.5, 201., 201.5)
    if version < 5:
        if name == 'avg':
            return '2, 1', ValueType('float', 'series'), (1.5,) * 4
        if name in ('min', 'max'):
            return '1, 2', ValueType('int'), (1 if name == 'min' else 2,) * 4
        assert name == 'round_to_mintick'
        return 'close', ValueType('float', 'series'), (100.25, 100.5, 100.75, 101.)
    result, = row['result_type_spellings']
    q, base = result.split()
    if name == 'round_to_mintick':
        if q == 'simple':
            return '100.125', ValueType(base, q), (100.25,) * 4
        return 'close', ValueType(base, q), (100.25, 100.5, 100.75, 101.)
    expr, expected = TYPED[result]
    assert result in row['parameters'][0]['type_spellings']
    if not isinstance(expected, tuple):
        expected = (expected,) * 4
    if name == 'avg':
        return f'{expr}, 2', ValueType(base, q), tuple((v + 2) / 2 for v in expected)
    assert name in ('min', 'max')
    return expr + (', 200' if name == 'min' else ', -1'), ValueType(base, q), expected


class BatchMathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.snapshot = input_snapshot(read_json(ROOT / 'conformance/tick-price/quarter.json'))
        cls.bars = read_bars(ROOT / 'conformance/numeric-aggregates/bars.json')

    def test_pinned_rows_execute_after_ir_round_trip(self):
        for version, count in enumerate((20, 20, 20, 24, 22, 22), 1):
            with self.subTest(version=version):
                rows = [r for r in self.session.snapshot.references[version]['entries'] if family(version, r) == 'math']
                self.assertEqual(len(rows), count)
                vectors = [witness(version, r) for r in rows]
                body = SETUP if version >= 5 else ''
                body += '\n'.join(f'plot({row["name"]}({args}))'
                                  for row, (args, _, _) in zip(rows, vectors, strict=True))
                program = import_program(export_program(self.session.compile(source(version, body))))
                market = market_source(self.snapshot)
                driver = self.session.stream_driver(program, market, None, settings=settings_for(program, None),
                                                    simulation_policy=source_policy(program, market, None))
                driver.run()
                outputs = driver.finish(data_identity(self.snapshot.data)).outputs
                for row, (args, expected, values), output, plot in zip(
                        rows, vectors, outputs, program.statements[-count:], strict=True):
                    with self.subTest(entry=row['entry_id']):
                        node = plot.arguments[0].expression
                        self.assertEqual(node.operation, operation(row))
                        self.assertEqual(node.value_type, expected)
                        self.assertEqual(output.values, values)
                        self.assertEqual(node.evaluation_order, tuple(range(len(node.arguments))))

    def test_v1_v2_all_archived_scalar_and_series_signatures(self):
        # The archive distinguishes "integer", "float" and an unqualified "series".
        # Exercise every typed spelling, plus a series int and the v2 code example.
        from tools.batch_math import gap
        for version in (1, 2):
            rows = [r for r in self.session.snapshot.references[version]['entries']
                    if family(version, r) == 'math' and not gap(version, r)]
            vectors = []
            for row in rows:
                name = row['name']
                for spelling in row['syntax_spellings']:
                    if ' → ' not in spelling:
                        self.assertEqual((version, spelling), (2, 'abs((profit - profit[1])*100)'))
                        vectors.append((spelling, ValueType('float', 'series'), (None, 200., 200., 200.)))
                        continue
                    signature, kind = spelling.split(' → ')
                    if name == 'avg':
                        arity = signature.count(': series')
                        vectors.append(('avg(' + ','.join(['close'] * arity) + ')',
                                        ValueType('float', 'series'), (6., 8., 10., 12.)))
                        continue
                    args, value = SCALARS[name]
                    if kind == 'integer':
                        self.assertEqual(name, 'abs')
                        args, value = '-9', 9
                    if kind == 'series':
                        args = ','.join(f'zero + ({item})' for item in args.split(','))
                    typ = ValueType('int' if kind == 'integer' else 'float',
                                    'series' if kind == 'series' else 'const')
                    vectors.append((f'{name}({args})', typ, (value,) * 4))
            self.assertEqual(len(vectors), 36 + int(version == 2))
            vectors.append(('abs(-bar_index)', ValueType('int', 'series'), (0, 1, 2, 3)))
            body = 'zero = close-close\nprofit = close\n' + '\n'.join(f'plot({expr})' for expr, _, _ in vectors)
            saved = import_program(export_program(self.session.compile(source(version, body))))
            result = self.session.execute(saved, data=self.bars)
            for (expr, typ, values), output in zip(vectors, result.outputs, strict=True):
                with self.subTest(version=version, expr=expr):
                    self.assertEqual(output.value_type, typ)
                    self.assertEqual(output.values, values)
                    self.assertTrue(all(v is None or type(v) is (int if typ.base == 'int' else float)
                                        for v in output.values))

    def test_wide_aggregate_rejects_changed_arity_types_and_order(self):
        for name in ('avg', 'min', 'max'):
            program = self.session.compile(source(6, f'plot(math.{name}({",".join(["1"] * 33)}))'))
            program = import_program(export_program(program))
            plot = program.statements[-1]
            first = plot.arguments[0]
            node = first.expression
            args = node.arguments
            validate_call(node, 6)
            invalid = replace(args[-1], expression=replace(args[-1].expression, value_type=ValueType('bool'), value=True))
            for variant in (replace(node, arguments=args[:-1]), replace(node, arguments=(*args[:-1], invalid)),
                            replace(node, arguments=tuple(replace(a, source_index=32-i) for i, a in enumerate(args)),
                                    evaluation_order=tuple(reversed(range(33)))),
                            replace(node, signature_sha256='0' * 64)):
                with self.assertRaises(NumericError):
                    validate_call(variant, 6)
                broken = replace(plot, arguments=(replace(first, expression=variant), *plot.arguments[1:]))
                with self.assertRaises(OpenPineError):
                    self.session.validate_program(replace(program, statements=(*program.statements[:-1], broken)))
            with self.assertRaises(OpenPineError):
                self.session.compile(source(3, f'plot({name}({",".join(["1"] * 33)}))'))

    def test_named_arguments_and_random_seed_boundary(self):
        with self.assertRaises(OpenPineError) as error:
            self.session.compile(source(4, 'plot(random(0, 1, bar_index))'))
        self.assertEqual(error.exception.diagnostic.code, 'ARGUMENT_QUALIFIER')
        for v in (4, 5, 6):
            prefix = 'math.' if v >= 5 else ''
            seed = 'bar_index' if v >= 5 else '7'
            random = f'{prefix}random(seed={seed}, max=5, min=2)'
            script = source(v, f'plot({random})\nplot({prefix}sum(length=bar_index % 2 + 1, source=close))\n'
                             f'plot({prefix}round(precision=16, number=1.2))')
            saved = import_program(export_program(self.session.compile(script)))
            result = self.session.execute(saved, data=self.bars).outputs
            self.assertEqual(result, self.session.execute(saved, data=self.bars).outputs)
            self.assertTrue(all(2 <= n < 5 for n in result[0].values))
            self.assertEqual(result[1].values, (6., 14., 10., 22.))
            self.assertEqual(result[2].values, (1.2,) * 4)
