"""Saved-program execution by pinned row plus independent numerical boundaries."""
from collections import Counter
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, HistoricalBar, HistoricalData, OpenPineError
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.session import Session
from packages.marketdata import data_identity, read_bars
from tools.depth_batch import family
from tools.depth_num import V4_NUMERIC
from tools.environment_fixtures import source
from tools.numeric_batch import family as numeric_family
from tools.specification import ROOT
from tests.test_batch_calendar import THURSDAY, FRIDAY, example
from tests.test_batch_inputs import expression
from tests.test_batch_math import witness
from tests.test_batch_ta import sample


class DepthNumericTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.bars = read_bars(ROOT/'conformance/ta-windows/bars.json')
        cls.leap = HistoricalData('leap', 'TEST:ABC', '1',
                                  (HistoricalBar(THURSDAY, 1.), HistoricalBar(FRIDAY, 2.)))

    def saved(self, version, body):
        return import_program(loads(canonical(export_program(self.session.compile(source(version, body))))))

    def values(self, version, body, data=None):
        out = self.session.execute(self.saved(version, body), data=data or self.bars)
        return [o.values for o in out.outputs]

    def test_pinned_depth_rows(self):
        seen = Counter()
        for v in range(3, 7):
            for row in self.session.snapshot.references[v]['entries']:
                group = family(v, row)
                if group not in ('num', 'time'):
                    continue
                with self.subTest(entry=row['entry_id']):
                    if group == 'time':
                        expr, expected = example(v, row, True)
                        self.assertEqual(self.values(v, f'plot({expr})', self.leap), [expected])
                    elif numeric_family(v, row) == 'ta':
                        body, expected = sample(v, row, 0, True)
                        for result, wanted in zip(self.values(v, body), expected, strict=True):
                            self.assertAlmostEqual(result[-1], wanted, places=10)
                    elif numeric_family(v, row) == 'math':
                        args, kind, expected = witness(v, row)
                        program = self.saved(v, f'plot({row["name"]}({args}))')
                        output, = self.session.execute(program, data=self.bars).outputs
                        self.assertEqual((output.value_type, output.values), (kind, expected))
                    else:
                        expr, wanted = expression(v, row)
                        body = 'seriesNumber=close>0 ? -2.8 : 3.5\n' if v >= 5 else ''
                        observation = ('x ? 1 : 0' if type(wanted) is bool else
                                       f'x=="{wanted}" ? 1 : 0' if isinstance(wanted, str) else 'x')
                        outputs = self.values(v, body + f'x={expr}\nplot({observation})')
                        self.assertEqual(outputs[0][-1], 1 if type(wanted) in (str, bool) else wanted)
                    seen[group] += 1
        self.assertEqual(seen, {'num': 99, 'time': 34})

    def test_v4_parameter_evidence_and_integer_paths(self):
        # The migration guide identifies the renamed functions. Confirm that
        # each related family in the pinned bundle admits the source domain.
        versions = self.session.snapshot.references
        for name in sorted(V4_NUMERIC - {'iff'}):
            old, = [r for r in versions[4]['entries'] if r['category'] == 'functions' and r['name'] == name]
            migrated = [r for r in versions[5]['entries'] if r['category'] == 'functions'
                        and r['family_id'] == old['family_id']]
            domain = {t.split()[-1] for r in migrated for t in r['parameters'][0]['type_spellings']}
            expected = {'string': {'string'}, 'bool': {'bool', 'int', 'float'}, 'barssince': {'bool'}}
            self.assertEqual(domain, expected.get(name, {'int','float'}), name)
        self.assertEqual(self.values(4, 'plot(range(bar_index,2))\nplot(round(number=bar_index,precision=2))\n'
            'plot(ema(bar_index,2))\nplot(swma(bar_index))\nplot(abs(-bar_index))'),
            [(None,1,1,1), (0.,1.,2.,3.), (None,.5,1.5,2.5), (None,None,None,1.5), (0,1,2,3)])
        for body in ('plot(sqrt("1"))', 'plot(ema("1",2))', 'plot(cross("1",2) ? 1:0)'):
            with self.assertRaises(OpenPineError):
                self.saved(4, body)

    def test_integer_bollinger_precision_and_typed_resume(self):
        for v in (5, 6):
            for length in ('2', 'bar_index%1+2'):
                program = self.saved(v, 'x=9007199254740992+bar_index\n'
                    f'[m,u,l]=ta.bb(length={length},series=x,mult=4)\nplot(u-l)\nplot(ta.bbw(x,{length},4))')
                expected = self.session.execute(program, data=self.bars)
                self.assertEqual(expected.outputs[0].values, (None, 4., 4., 4.))
                self.assertEqual(expected.outputs[1].values, (None, *(4/float((1<<53)+n) for n in (0,2,2))))
                runtime = self.session.validate_program(program)
                first = HistoricalDriver(runtime.prepare(program), MemorySource(self.bars))
                marks = []
                first.run(pause_after=2, checkpoint=lambda d: marks.append(loads(canonical(d.checkpoint()))))
                malformed = loads(canonical(marks[0]))
                for state in malformed['states']:
                    if state['kind'] in ('channel.bb', 'channel.bbw'):
                        samples = state['value']['samples']
                        self.assertEqual(samples, [1<<53, (1<<53)+1])
                        samples[0] = float(samples[0])
                with self.assertRaises(ValueError):
                    runtime.prepare(program).restore(malformed)
                resumed = HistoricalDriver(runtime.prepare(program), MemorySource(self.bars))
                resumed.restore(marks[0])
                self.assertTrue(resumed.run())
                self.assertEqual(resumed.finish(data_identity(self.bars)), expected)

    def test_extended_periods_and_split_sessions(self):
        for v in (4, 5, 6):
            self.assertEqual(self.values(v, 'plot(time_close("15S"))\n'
                'plot(time("2","0001-0004:5"))\nplot(time_close("2","0001-0004:5"))\n'
                'plot(time_close("D","0001-0003,0003-0010:5"))'),
                [(15000,75000,135000,195000), (None,60000,60000,180000),
                 (None,180000,180000,240000), (None,180000,180000,600000)])
        for v in (5, 6):
            self.assertEqual(self.values(v, 'plot(timeframe.change("15S") ? 1 : 0)\n'
                'plot(timeframe.change("3M") ? 1 : 0)\nplot(time_close("3M"))\n'
                'plot(time_close("2W"))\nplot(time("2D"))'),
                [(1,)*4,(1,0,0,0),(90*86400000,)*4,(11*86400000,)*4,(0,)*4])
            with self.assertRaises(OpenPineError):
                self.values(v, 'plot(timeframe.change("7S") ? 1 : 0)')

    def test_timestamp_rollover_and_dst(self):
        for v in (5, 6):
            rows = self.values(v, 'plot(timestamp(2025,1,0))\nplot(timestamp(2024,13,1))\n'
                'plot(timestamp(2024,3,1,0,-1,bar_index))\nplot(timestamp("Asia/Kathmandu",1970,1,1,5,30))\n'
                'plot(timestamp("America/New_York",2024,3,10,2,30))\n'
                'plot(timestamp("America/New_York",2024,11,3,1,30))\n'
                'plot(timestamp("Australia/Lord_Howe",2024,10,6,2,15))\n'
                'plot(weekofyear(timestamp(2021,1,1)))')
            self.assertEqual(rows, [(1735603200000,)*4, (1735689600000,)*4,
                tuple(FRIDAY-60000+i*1000 for i in range(4)), (0,)*4, (1710055800000,)*4,
                (1730611800000,)*4, (1728143100000,)*4, (53,)*4])
            for bad in ('timestamp(9999,13,1)', 'timestamp(2024,1,9223372036854775807)'):
                with self.assertRaises(OpenPineError) as caught:
                    self.values(v, f'plot({bad})')
                self.assertEqual(caught.exception.diagnostic.code, 'ENVIRONMENT_DATE')

    def test_legacy_references_preserve_aliases_and_modern_missing_drawing(self):
        self.assertEqual(self.values(4, 'a=array.new_int(1,11)\nb=array.new_int(1,22)\n'
            'z=iff(close>4,a,b)\narray.set(z,0,9)\nplot(array.get(a,0))\nplot(array.get(b,0))\n'
            'l=line.new(0,10,1,11)\nr=line.new(0,20,1,22)\nplot(line.get_y1(iff(close>4,l,r)))'),
            [(11,11,9,9),(9,9,22,22),(20.,20.,10.,10.)])
        self.assertEqual(self.values(4, 'l=line.new(0,10,1,11)\nplot(na(iff(close>4,l,na)) ? 1 : 0)'),
                         [(1,1,0,0)])
        self.assertEqual(self.values(5, 'line l=na\nbox b=na\nlabel a=na\ntable t=na\nlinefill f=na\n'
            'polyline p=na\nplot(na(l) and na(a) and na(b) and na(t) and na(f) and na(p) ? 1 : 0)\n'
            'plot(na(line.new(0,1,1,2)) ? 1 : 0)'), [(1,)*4,(0,)*4])
        with self.assertRaises(OpenPineError):
            self.values(4, 'a=array.new_int(1,11)\nb=array.new_float(1,22)\nplot(array.size(iff(close>4,a,b)))')

    def test_extrema_ties_pivots_and_missing_booleans(self):
        for v in (4, 5, 6):
            prefix = 'ta.' if v >= 5 else ''
            self.assertEqual(self.values(v, 'x = bar_index==2 ? 3 : 2\n'
                f'plot({prefix}highestbars(x,2))\nplot({prefix}lowestbars(x,bar_index%1+2))'),
                [(0,0,0,-1),(0,0,-1,0)])
        for v in (5, 6):
            self.assertEqual(self.values(v, 'plot(ta.pivothigh(-close,0.5,1.9))\n'
                'plot(ta.pivotlow(close,0,bar_index%1+1.5))\nplot(ta.change(close>2) ? 1 : 0)'),
                [(None,-2.,-4.,-6.),(None,2.,4.,6.),(0,1,0,0)])
        self.assertEqual(self.values(5, 'plot(na(ta.change(close>2)) ? 1 : 0)'), [(1,0,0,0)])
