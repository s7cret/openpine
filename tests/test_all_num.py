"""Execution witnesses for the 216 numeric rows remaining at 9a63efca."""

import unittest
from dataclasses import replace
from itertools import batched

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.session import Session
from packages.marketdata import data_identity, read_bars
from tools.all_batch import family
from tools.all_num import EARLY, V3_SCALARS, gap, typed_forms
from tools.environment_fixtures import source
from tools.numeric_batch import family as numeric_family
from tools.specification import ROOT
from tests.test_batch_inputs import expression
from tests.test_batch_math import witness
from tests.test_batch_ta import sample


class AllNumericTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.bars = read_bars(ROOT/'conformance/ta-windows/bars.json')

    def saved(self, version, body):
        program = self.session.compile(source(version, body))
        return import_program(loads(canonical(export_program(program))))

    def values(self, version, body, data=None):
        out = self.session.execute(self.saved(version, body), data=data or self.bars)
        return [o.values for o in out.outputs]

    def test_all_rows_execute_after_ir_restore(self):
        for v, count in enumerate((51, 53, 61, 17, 18, 16), 1):
            rows = [r for r in self.session.snapshot.references[v]['entries'] if family(v, r) == 'num']
            self.assertEqual(len(rows), count)
            ta = [row for row in rows if numeric_family(v, row) == 'ta']
            for batch in batched(ta, 18):
                cases = [sample(v, r, i, v >= 3) for i, r in enumerate(batch)]
                actual = iter(self.values(v, ''.join(code for code, _ in cases)))
                for row, (_, expected) in zip(batch, cases, strict=True):
                    with self.subTest(entry=row['entry_id']):
                        for wanted in expected:
                            self.assertAlmostEqual(next(actual)[-1], wanted, places=10)
                self.assertIsNone(next(actual, None))
            math = [row for row in rows if numeric_family(v, row) == 'math']
            cases = [witness(v, row) for row in math]
            body = ''.join(f'plot({row["name"]}({args}))\n'
                           for row, (args, _, _) in zip(math, cases, strict=True))
            program = self.saved(v, body)
            outputs = self.session.execute(program, data=self.bars).outputs
            for row, output, (_, kind, expected) in zip(math, outputs, cases, strict=True):
                with self.subTest(entry=row['entry_id']):
                    if row['name'] == 'sum':
                        expected = (None, 6., 10., 14.)
                    self.assertEqual((output.value_type, output.values), (kind, expected))
            for row in rows:
                if row in ta or row in math:
                    continue
                with self.subTest(entry=row['entry_id']):
                    expr, wanted = expression(v, row)
                    body = 'seriesNumber=close>0 ? -2.8 : 3.5\n' if v >= 5 else ''
                    observation = ('x ? 1 : 0' if type(wanted) is bool else
                                   f'x=="{wanted}" ? 1 : 0' if isinstance(wanted, str) else 'x')
                    outputs = self.values(v, body + f'x={expr}\nplot({observation})')
                    self.assertEqual(outputs[0][-1], 1 if type(wanted) in (str, bool) else wanted)

    def test_historical_boolean_migration(self):
        self.assertEqual(self.values(2, 'plot(sum(close>4,2))\nplot(sma(close>4,2))'),
                         [(None, 0., 1., 2.), (None, 0., .5, 1.)])
        for v in (3, 4):
            with self.assertRaises(OpenPineError):
                self.saved(v, 'plot(sma(close>4,2))')
        for v in range(1, 6):
            prefix = 'ta.' if v == 5 else ''
            self.assertEqual(self.values(v, f'plot({prefix}barssince(close-4))\n'
                                        f'plot({prefix}valuewhen(close-4,close,0))'),
                             [(0, 1, 0, 0), (2., 2., 6., 8.)])
        with self.assertRaises(OpenPineError):
            self.saved(6, 'plot(ta.barssince(close))')

    def test_integer_rsi_difference_and_typed_resume(self):
        for v in (5, 6):
            program = self.saved(v, 'x=9007199254740992+bar_index%2\n'
                                 'plot(ta.rsi(length=2,source=x))\nplot(ta.rsi(x,2))')
            expected = self.session.execute(program, data=self.bars)
            self.assertEqual([o.values for o in expected.outputs], [(None, None, 50., 75.)]*2)
            runtime = self.session.validate_program(program)
            first = HistoricalDriver(runtime.prepare(program), MemorySource(self.bars))
            marks = []
            first.run(pause_after=2, checkpoint=lambda d: marks.append(loads(canonical(d.checkpoint()))))
            malformed = loads(canonical(marks[0]))
            for state in malformed['states']:
                if state['kind'] == 'rsi':
                    self.assertEqual(state['value']['previous_source'], (1 << 53) + 1)
                    state['value']['previous_source'] = float(1 << 53)
            with self.assertRaises(ValueError):
                runtime.prepare(program).restore(malformed)
            resumed = HistoricalDriver(runtime.prepare(program), MemorySource(self.bars))
            resumed.restore(marks[0])
            self.assertTrue(resumed.run())
            self.assertEqual(resumed.finish(data_identity(self.bars)), expected)

    def test_rsi_overload_resolution_and_flat_prices(self):
        for v in range(1, 5):
            self.assertEqual(self.values(v, 'plot(rsi(close,2.0))\nplot(rsi(close,2))\nplot(rsi(close,close))'),
                [(50., 100./1.5, 75., 80.), (None, None, 100., 100.), (50.,)*4])
        for v in (5, 6):
            with self.assertRaises(OpenPineError):
                self.saved(v, 'plot(ta.rsi(close,2.0))')
            self.assertEqual(self.values(v, 'plot(ta.rsi(close-close,2))'), [(None,)*4])

    def test_integer_cum_cancellation_and_missing(self):
        for v in (5, 6):
            program = self.saved(v, 'x=bar_index==0 ? 9007199254740993 : -9007199254740992\n'
                                 'plot(ta.cum(source=x))\nplot(ta.cum(bar_index%2==0 ? na : close))')
            expected = self.session.execute(program, data=self.bars)
            self.assertEqual(expected.outputs[0].values[1], 1.)
            self.assertEqual(expected.outputs[1].values, (None, 4., 4., 12.))
            evaluation = self.session.validate_program(program).prepare(program)
            first = HistoricalDriver(evaluation, MemorySource(self.bars))
            marks = []
            first.run(pause_after=1, checkpoint=lambda d: marks.append(loads(canonical(d.checkpoint()))))
            checkpoint = marks[0]
            total = next(s['value'] for s in checkpoint['states'] if s['kind']=='cum' and s['value']['count'])
            self.assertEqual(total['total'], ((1 << 53) + 1) << 1074)
            total['total'] += 1
            with self.assertRaises(ValueError):
                self.session.validate_program(program).prepare(program).restore(checkpoint)

    def test_daily_vwap_overnight_and_breaks(self):
        day, minute = 86_400_000, 60_000
        times = (day-minute, day, day+2*minute, 2*day-minute)
        data = replace(self.bars, bars=tuple(replace(bar, time=t)
                       for bar, t in zip(self.bars.bars, times, strict=True)))
        schedule = dict(schema_version='openpine.market-schedule.1', start_ms=times[0], end_ms=2*day+minute,
                        open_intervals=[[times[0], day+minute], [times[2], day+3*minute], [times[3], 2*day+minute]])
        for v in range(1, 6):
            name = 'vwap' if v < 5 else 'ta.vwap'
            program = self.saved(v, f'plot({name}(close))')
            runtime = self.session.validate_program(program)
            src = MemorySource(data)
            src.manifest = {'provenance': {'market_schedule': schedule}}
            driver = HistoricalDriver(runtime.prepare(program), src)
            marks = []
            driver.run(pause_after=1, checkpoint=lambda d: marks.append(loads(canonical(d.checkpoint()))))
            resumed = HistoricalDriver(runtime.prepare(program), src)
            resumed.restore(marks[0])
            self.assertTrue(resumed.run())
            out, = resumed.finish(data_identity(data)).outputs
            self.assertEqual(out.values, (2., 10./3, 28./6, 8.))

    def test_independent_volume_windows(self):
        for v in (5, 6):
            for length in ('2', 'bar_index%2+1'):
                values = self.values(v, f'x=bar_index==1 ? na : close\nn={length}\n'
                    'plot(ta.vwma(x,n))\nplot(ta.sma(x*volume,n)/ta.sma(volume,n))')
                self.assertEqual(values[0], values[1])
                self.assertEqual(values[0], ((None, None, 4., 50./7) if length == '2'
                                             else (2., None, 6., 50./7)))

    def test_defined_deviations_and_undefined_correlation(self):
        for v in (5, 6):
            for length in ('2', 'bar_index%2+1'):
                values = self.values(v, f'x=bar_index==1 ? na : close\nn={length}\n'
                    'plot(ta.dev(x,n))\nplot(ta.correlation(close,-close,n))\n'
                    'plot(ta.correlation(close,close-close,n))')
                self.assertEqual(values[0], ((None, None, 2., 1.) if length == '2' else (0., None, 0., 1.)))
                self.assertEqual(values[1], ((None, -1., -1., -1.) if length == '2' else (None, -1., None, -1.)))
                self.assertEqual(values[2], (None,)*4)
        self.assertEqual(self.values(6, 'plot(ta.rci(close,1))\nplot(ta.rci(close-close,2))\n'
                                     'plot(ta.rci(-close,2))'),
                         [(None,)*4, (None,)*4, (None, -100., -100., -100.)])

    def test_exact_absolute_deviation_on_adjacent_large_integers(self):
        for v in (5, 6):
            results = self.values(v, 'x=9007199254740992+bar_index%2\n'
                                  'plot(ta.dev(x,2))\nplot(ta.cci(x,2))\nplot(ta.correlation(x,x,2))')
            self.assertEqual(results, [(None, .5, .5, .5), (None, 200/3, -200/3, 200/3),
                                       (None, 1., 1., 1.)])

    def test_pinned_early_forms_and_cross_version_types(self):
        refs = {v: {r['name']: r for r in self.session.snapshot.references[v]['entries']
                    if r['category'] == 'functions'} for v in range(1, 5)}
        for name in sorted(EARLY | V3_SCALARS):
            with self.subTest(name=name):
                versions = [refs[v][name] for v in range(1, 5)]
                self.assertEqual(len({r['family_id'] for r in versions}), 1)
                first, second, third, fourth = versions
                self.assertEqual(first['basis'], 'primary_archive')
                self.assertEqual(second['basis'], 'compatibility_baseline')
                self.assertTrue(typed_forms(first))
                self.assertEqual(typed_forms(first), typed_forms(second))
                self.assertTrue(third['syntax_spellings'])
                self.assertTrue(fourth['syntax_spellings'])
                if name in EARLY:
                    self.assertIsNone(gap(1, first))
                    self.assertIsNone(gap(2, second))
                    self.assertTrue(any('series' in s for s in typed_forms(first)))
                if name != 'offset':
                    self.assertIsNone(gap(3, third))
                expected = ('series[integer]' if name in ('barssince','highestbars','lowestbars','floor','ceil')
                            else 'series[bool]' if name in ('cross','rising','falling')
                            else '[series[float], series[float], series[float]]' if name == 'macd'
                            else 'series[float]')
                self.assertIn(expected, fourth['result_type_spellings'])
        for v in (1, 2):
            self.assertEqual(set(typed_forms(refs[v]['rsi'])),
                             {'rsi(x: series, y: integer) → series', 'rsi(x: series, y: series) → series'})
        for v, count in enumerate((40, 40, 51, 8, 6, 6), 1):
            rows = [r for r in self.session.snapshot.references[v]['entries'] if family(v, r) == 'num']
            self.assertEqual(sum(gap(v, row) is None for row in rows), count)

    def test_legacy_macd_destructuring_and_warmup(self):
        tape = replace(self.bars, bars=tuple(replace(self.bars.bars[0], time=i*60000) for i in range(35)))
        for v in (1, 2, 3):
            values = self.values(v, '[a,b,c]=macd(close,12,26,9)\nplot(a)\nplot(b)\nplot(c)', tape)
            self.assertEqual(values[0], (None,)*25 + (0.,)*10)
            self.assertEqual(values[1:], [(None,)*33 + (0.,)*2]*2)

    def test_hull_integer_weights_and_odd_lengths(self):
        for v in (4, 5, 6):
            prefix = 'ta.' if v >= 5 else ''
            values = self.values(v, 'x=bar_index==0 ? 9007199254740993 : 0\n'
                                 f'plot({prefix}hma(x,2))\nplot({prefix}cog('
                                 'bar_index==0 ? 9007199254740993 : -9007199254740992,2))')
            self.assertEqual(values[0][1], -3002399751580331.)
            self.assertEqual(values[1][1], -9007199254740994.)
            tape = replace(self.bars, bars=tuple(replace(self.bars.bars[i%4], time=i*60000) for i in range(14)))
            hull, reference = self.values(v, f'plot({prefix}hma(close,7))\n'
                f'plot({prefix}wma(2*{prefix}wma(close,3)-{prefix}wma(close,7),2))', tape)
            self.assertIsNotNone(hull[7])
            for observed, expected in zip(hull, reference, strict=True):
                self.assertAlmostEqual(observed, expected, places=12)

    def test_average_shapes_and_legacy_alternates(self):
        body = ''.join('plot(avg(' + ','.join(map(str, range(1, n+1))) + '))\n' for n in range(2,7))
        self.assertEqual(self.values(3, body), [((n+1)/2,)*4 for n in range(2,7)])
        for v in (1, 2, 3):
            self.assertEqual(self.values(v, 'plot(highest(2))\nplot(lowest(2))\n'
                'plot(highestbars(2))\nplot(lowestbars(2))\nplot(valuewhen(close>2,close,1))'),
                [(3.,5.,7.,9.), (1.,1.,3.,5.), (0,)*4, (0,-1,-1,-1), (None,None,4.,6.)])
            self.assertEqual(self.values(v, 'plot(iff(close==2,"A","B")=="A" ? 1 : 0)\n'
                'plot(nz(close[1]))\nplot(iff(close==4,3.,0.))'),
                [(1,0,0,0), (0.,2.,4.,6.), (0.,3.,0.,0.)])
        for v in (3, 4):
            self.assertEqual(self.values(v, 'flag=close>2\nplot(nz(flag[2],true) ? 1 : 0)\n'
                'plot(fixnan(close>2 ? na : flag) ? 1 : 0)'),
                [(1,1,0,1), (0,)*4])

    def test_remaining_fallbacks_are_executable(self):
        for v in (4, 5, 6):
            math = 'math.' if v >= 5 else ''
            ta = 'ta.' if v >= 5 else ''
            values = self.values(v, f'plot({math}random(-2,3,7))\nplot({math}random(-2,3,7))\n'
                                 f'plot({ta}median(-bar_index,2))\n'
                                 f'plot({ta}percentile_linear_interpolation(close,3,25))')
            self.assertEqual(values[0], values[1])
            self.assertEqual(len(set(values[0])), 4)
            self.assertTrue(all(-2 <= x < 3 for x in values[0]))
            self.assertEqual(values[2:], [(None,0,-1,-2), (None,None,3.,5.)])
        for v in (5, 6):
            self.assertEqual(self.values(v, 'x=bar_index<2 ? 3 : 1\n'
                'plot(ta.pivothigh(x,1.9,1.1))\nplot(ta.pivotlow(-x,1.9,1.1))'),
                [(None,)*4, (None,)*4])
