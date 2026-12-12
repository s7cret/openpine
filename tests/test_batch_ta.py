"""Independent historical samples for the 273 reviewed technical-analysis rows."""
from itertools import batched
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID
from packages.contracts.context_ir import ir_nodes
from packages.contracts.model import CallIR
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.session import Session
from packages.marketdata import data_identity, read_bars
from tools.numeric_batch import family
from tools.specification import ROOT
from tools.ta_window_fixtures import pine
from tools.ta_window_contracts import result_type


# Four closes 2,4,6,8. The final length-2 population has mean 7 and
# deviation 1. The last two weighted prices total 50 on 7 units of volume.
# Each value below is an independent final-bar expectation.
CASES = {
    'alma': ('close,2,0.5,2,false', 7.),
    'atr': ('2', 2.875),
    'barssince': ('bar_index == 1', 2),
    'bb': ('close,2,2', (7., 9., 5.)),
    'bbw': ('close,2,2', 4/7),
    'cci': ('close,2', 1/0.015),
    'change': ('close,2', 4.),
    'cmo': ('close,2', 100.),
    'cog': ('close,2', -20/14),
    'correlation': ('close,low,2', 1.),
    'cross': ('close,6', 1),
    'crossover': ('close,6', 1),
    'crossunder': ('6,close', 1),
    'cum': ('close', 20.),
    'dev': ('close,2', 1.),
    'dmi': ('2,2', (200/3, 0., 100.)),
    'ema': ('close,2', 7.),
    'falling': ('-close,2', 1),
    'highest': ('close,2', 8.),
    'highestbars': ('close,2', 0),
    'hma': ('close,2', 16-22/3),
    'kc': ('close,2,2,true', (7., 13., 1.)),
    'kcw': ('close,2,2,true', 12/7),
    'linreg': ('close,2,1', 6.),
    'lowest': ('close,2', 6.),
    'lowestbars': ('close,2', -1),
    'macd': ('close,2,2,2', (0., 0., 0.)),
    'median': ('close,2', 7.),
    'mfi': ('close,2', 100.),
    'mode': ('close,2', 6.),
    'mom': ('close,2', 4.),
    'percentile_linear_interpolation': ('close,2,25', 6.5),
    'percentile_nearest_rank': ('close,2,25', 6.),
    'percentrank': ('close,2', 100.),
    'pivot_point_levels': ('"Traditional",true,false', 6.),
    'pivothigh': ('high,1,1', None),
    'pivotlow': ('low,1,1', None),
    'range': ('close,2', 2.),
    'rci': ('close,2', 100.),
    'rising': ('close,2', 1),
    'rma': ('close,2', 6.25),
    'roc': ('close,2', 100.),
    'rsi': ('close,2', 100.),
    'sar': ('0.0,0.0,0.0', 1.),
    'sma': ('close,2', 7.),
    'stdev': ('close,2', 1.),
    'stoch': ('close,high,low,2', 75.),
    'supertrend': ('1,1', (5., -1.)),
    'swma': ('close', 5.),
    'tr': ('true', 3.),
    'tsi': ('close,1,2', 1.),
    'valuewhen': ('bar_index == 1,close,0', 4.),
    'variance': ('close,2', 1.),
    'vwap': ('close,bar_index == 0,1.0', 6.),
    'vwma': ('close,2', 50/7),
    'wma': ('close,2', 22/3),
    'wpr': ('2', -25.),
}


def sample(version, row, index, named):
    name = row['name'].removeprefix('ta.')
    params = [p['name'] for p in row['parameters']]
    source, result = CASES[name]
    if version >= 5:
        if name == 'change':
            source, result = 'bar_index == 3,1', 1
        elif name == 'median':
            source, result = 'bar_index*2,2', 5
        elif name in ('kc', 'kcw'):
            # EMA recurrence starting from 2 instead of an SMA seed.
            mid = 190/27
            result = (mid, mid+6, mid-6) if name == 'kc' else 12/mid
        elif name == 'vwap' and len(params) == 3:
            result = (6., 8., 4.)
    args = source.split(',')
    if params:
        args = args[-len(params):] if params[0] in ('length', 'leftbars') else args[:len(params)]
    if named:
        args = [f'{key}={value}' for key, value in reversed(list(zip(params, args, strict=True)))]
    call = f'{row["name"]}({",".join(args)})'
    if isinstance(result, tuple):
        ids = [f'out{index}_{j}' for j in range(len(result))]
        return f'[{",".join(ids)}] = {call}\n' + ''.join(f'plot({ident})\n' for ident in ids), result
    if name == 'pivot_point_levels':
        call = f'array.get({call},0)'
    if name in ('cross', 'crossover', 'crossunder', 'falling', 'rising') or name == 'change' and version >= 5:
        call += ' ? 1 : 0'
    return f'plot({call})\n', (result,)


class BatchTATests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = read_bars(ROOT/'conformance/ta-windows/bars.json')

    def test_pinned_overloads_execute_after_saved_ir_round_trip(self):
        for version, count in enumerate((42, 44, 42, 55, 48, 42), 1):
            rows = [r for r in self.session.snapshot.references[version]['entries']
                    if r['category'] == 'functions' and family(version, r) == 'ta']
            self.assertEqual(len(rows), count)
            for named in range(1 + (version >= 3)):
                for batch in batched(rows, 22):
                    examples = [sample(version, row, i, named) for i, row in enumerate(batch)]
                    text = pine(version, ''.join(code for code, _ in examples))
                    with self.subTest(version=version, named=named, start=batch[0]['name']):
                        program = self.session.compile(text)
                        saved = import_program(export_program(program))
                        calls = [node for node in ir_nodes(saved.statements) if isinstance(node, CallIR)
                                 and not node.operation.startswith(('visual.', 'harness.', 'array.'))]
                        for row, node in zip(batch, calls, strict=True):
                            explicit = [a for a in node.arguments if a.origin == 'source']
                            order = list(range(len(explicit)))
                            self.assertEqual([a.source_index for a in explicit], order[::-1] if named else order)
                            if version >= 3:
                                names = [p['name'] for p in row['parameters']]
                                if row['name'] == 'cum':
                                    names = ['source']
                                if row['name'] == 'rsi':
                                    names = ['source', 'length']
                                self.assertEqual([a.parameter_id.split('.')[-1] for a in explicit], names)
                            if version >= 5:
                                if row['name'] == 'ta.pivot_point_levels':
                                    self.assertEqual(node.value_type.base, 'array.float')
                                else:
                                    self.assertEqual(node.value_type, result_type(row))
                        result = self.session.execute(saved, data=self.data)
                        expected = [(row['name'], value) for row, (_, values) in zip(batch, examples, strict=True)
                                    for value in values]
                        for (name, value), output in zip(expected, result.outputs, strict=True):
                            if value is None:
                                self.assertIsNone(output.values[-1], name)
                            else:
                                self.assertAlmostEqual(output.values[-1], value, places=10, msg=name)

    def test_exact_int_signal_windows_keep_fixed_and_changing_history(self):
        for version in (5, 6):
            for changing in (False, True):
                with self.subTest(version=version, changing=changing):
                    offset = '+bar_index%1' if changing else ''
                    body = ('x = bar_index == 1 ? 9007199254740993 : 9007199254740992\n'
                            f'plot(ta.mom(length=1{offset},source=x))\n'
                            f'plot(ta.roc(x,1{offset}))\n'
                            f'plot(ta.rising(x,1{offset}) ? 1 : 0)\n'
                            f'plot(ta.falling(x,1{offset}) ? 1 : 0)\n'
                            f'plot(ta.highestbars(x,2{offset}))\n'
                            f'plot(ta.lowestbars(x,2{offset}))\n')
                    program = import_program(export_program(self.session.compile(pine(version, body))))
                    expected = self.session.execute(program, data=self.data)
                    self.assertEqual([o.values for o in expected.outputs], [
                        (None, 1., -1., 0.), (None, 100 / 2**53, -100 / (2**53+1), 0.),
                        (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, -1, 0), (0, -1, 0, 0)])
                    runtime = self.session.validate_program(program)
                    first = HistoricalDriver(runtime.prepare(program), MemorySource(self.data))
                    marks = []
                    first.run(pause_after=2, checkpoint=lambda d: marks.append(loads(canonical(d.checkpoint()))))
                    malformed = loads(canonical(marks[0]))
                    kind, field = ('swindow.mom', 'values') if changing else ('mom', 'slots')
                    history = next(row['value'][field] for row in malformed['states'] if row['kind'] == kind)
                    history[0] = float(history[0])
                    with self.assertRaises(ValueError):
                        runtime.prepare(program).restore(malformed)
                    resumed = HistoricalDriver(runtime.prepare(program), MemorySource(self.data))
                    resumed.restore(marks[0])
                    self.assertTrue(resumed.run())
                    self.assertEqual(resumed.finish(data_identity(self.data)), expected)

    def test_int64_crossings_survive_saved_program_and_checkpoint(self):
        for version in range(1, 7):
            prefix = 'ta.' if version >= 5 else ''
            body = 'x = bar_index == 1 ? 9007199254740993 : 9007199254740992\n'
            body += ''.join(f'plot({prefix}{op}(x,9007199254740992) ? 1 : 0)\n'
                            for op in ('cross', 'crossover', 'crossunder'))
            body += f'plot({prefix}crossunder(x,9007199254740993) ? 1 : 0)\n'
            with self.subTest(version=version):
                program = import_program(export_program(self.session.compile(pine(version, body))))
                calls = [node for node in ir_nodes(program.statements) if isinstance(node, CallIR)
                         and node.operation.startswith('series.cross')]
                self.assertEqual(len(calls), 4)
                self.assertTrue(all(arg.expression.value_type.base == 'int' for node in calls for arg in node.arguments))
                expected = self.session.execute(program, data=self.data)
                self.assertEqual([o.values for o in expected.outputs],
                                 [(0, 1, 0, 0), (0, 1, 0, 0), (0, 0, 0, 0), (0, 0, 1, 0)])
                runtime = self.session.validate_program(program)
                first = HistoricalDriver(runtime.prepare(program), MemorySource(self.data))
                marks = []
                first.run(pause_after=2, checkpoint=lambda d: marks.append(loads(canonical(d.checkpoint()))))
                resumed = HistoricalDriver(runtime.prepare(program), MemorySource(self.data))
                resumed.restore(marks[0])
                self.assertTrue(resumed.run())
                self.assertEqual(resumed.finish(data_identity(self.data)), expected)
