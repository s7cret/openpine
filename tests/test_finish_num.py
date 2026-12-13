"""Numerical boundaries and ABI replay for the last 65 math/scalar/TA entries."""
import math
import unittest
from collections import Counter
from dataclasses import fields, is_dataclass, replace

from packages.contracts import CallIR, HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.context_ir import ir_nodes
from packages.contracts.dynamic_signals import RATIO_SUFFIX
from packages.contracts.numeric_functions import ARCHIVED_POWER, scalar_extension
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.session import Session
from packages.marketdata import data_identity, read_bars
from tools.all_batch import family
from tools.all_num import gap
from tools.environment_fixtures import source
from tools.finish_num import verdict
from tools.specification import ROOT


def previous_abi(node, catalog):
    """Use frozen IDs and signatures exactly as an older producer would."""
    if isinstance(node, CallIR) and node.overload_id.endswith((RATIO_SUFFIX, ARCHIVED_POWER)):
        old = catalog.contracts[node.overload_id.rsplit('.', 1)[0]]
        args = tuple(replace(arg, parameter_id=pid)
                     for arg, pid in zip(node.arguments, old.parameter_ids, strict=True))
        return replace(node, overload_id=old.overload_id, assertion_id=old.assertion_id,
                       signature_sha256=old.signature_sha256, arguments=args)
    if is_dataclass(node):
        return replace(node, **{f.name: previous_abi(getattr(node, f.name), catalog)
                                for f in fields(node) if f.init})
    if type(node) is tuple:
        return tuple(previous_abi(item, catalog) for item in node)
    return node


class FinalNumericTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.tape = read_bars(ROOT/'conformance/ta-windows/bars.json')

    def check(self, version, body, data=None, *, resume=False, old=False):
        program = self.s.compile(source(version, body))
        if old:
            program = previous_abi(program, self.s.catalog_for(version))
        program = import_program(loads(canonical(export_program(program))))
        self.calls = [n for n in ir_nodes(program.statements) if isinstance(n, CallIR)]
        data = data or self.tape
        expected = self.s.execute(program, data=data)
        if resume:
            runtime = self.s.validate_program(program)
            first = HistoricalDriver(runtime.prepare(program), MemorySource(data))
            marks = []
            first.run(pause_after=2, checkpoint=lambda d: marks.append(loads(canonical(d.checkpoint()))))
            second = HistoricalDriver(runtime.prepare(program), MemorySource(data))
            second.restore(marks[0])
            self.assertTrue(second.run())
            self.assertEqual(second.finish(data_identity(data)), expected)
        self.outputs = expected.outputs
        return [o.values for o in expected.outputs]

    def test_inventory_and_unsupported_archive(self):
        decisions = Counter()
        for v, count in enumerate((11, 13, 10, 9, 12, 10), 1):
            rows = [r for r in self.s.snapshot.references[v]['entries']
                    if family(v, r) == 'num' and gap(v, r)]
            self.assertEqual(len(rows), count)
            for row in rows:
                decision = verdict(v, row)
                decisions[decision[0] if decision else 'FULL'] += 1
                self.assertEqual(row['basis'] == 'unverified', bool(decision and decision[0] == 'SPEC_GAP'))
        self.assertEqual(decisions, Counter(FULL=50, SPEC_GAP=10, SPEC_CONFLICT=2, IMPLEMENTATION_GAP=3))
        # Runnable examples provide no proof of historical availability.
        for v in (1, 2):
            out = self.check(v, 'plot(crossover(close,6)?1:0)\nplot(crossunder(6,close)?1:0)\n'
                             'plot(pivothigh(high,1,1))\nplot(pivotlow(low,1,1))')
            self.assertEqual(out, [(0, 0, 0, 1)]*2 + [(None,)*4]*2)
        self.assertEqual(self.check(2, 'plot(mfi(close,2))\nplot(wpr(2))')[0][-1], 100.)
        self.assertEqual(self.outputs[1].values[-1], -25.)

    def test_historical_arities_and_extensions(self):
        for v in (1, 2, 3):
            binary = 'y=4,x=close' if v == 3 else 'close,4'
            out = self.check(v, f'plot(min({binary}))\nplot(max({binary}))\n'
                             'plot(round(-1.5))\nplot(round(1.5))\nplot(round(1.25,1))\n'
                             'plot(min(2,1,-1))\nplot(max(1,2,3))')
            self.assertEqual(out, [(2.,4.,4.,4.), (4.,4.,6.,8.)] +
                             [(x,)*4 for x in (-1, 2, 1.3, -1, 3)])
            for name in ('numeric.min', 'numeric.max', 'numeric.round'):
                variants = {c.overload_id: scalar_extension(v, name, len(c.arguments))
                            for c in self.calls if c.operation == name}
                self.assertCountEqual(variants.values(), [True, False])
            with self.assertRaises(OpenPineError):
                self.check(v, 'plot(round(1e30))')

    def test_exponents_preserve_previous_abi(self):
        for v in (3, 4):
            body = 'plot(pow(exponent=2,base=close))\nplot(pow(2,bar_index))'
            expected = [(4.,16.,36.,64.), (1.,2.,4.,8.)]
            self.assertEqual(self.check(v, body), expected)
            self.assertCountEqual([c.overload_id.endswith(ARCHIVED_POWER) for c in self.calls
                                  if c.operation == 'numeric.pow'], [True, False])
            self.assertEqual(self.check(v, body, old=True), expected)

    def test_missing_predicates_and_bool_casts(self):
        for v in range(1, 6):
            expr = 'na(x)' if v < 3 else 'na(x)?1:0'
            self.assertEqual(self.check(v, f'x=bar_index==1 ? na : close\nplot({expr})'),
                             [(0, 1, 0, 0)])
            self.assertEqual(self.outputs[0].value_type.base, 'float' if v < 3 else 'int')
        for v in (3, 4, 5):
            # In v3 strings are not among the nullable series in this profile.
            other = 'plot(na(x=#abcdef)?1:0)\nplot(na(x=close>2)?1:0)'
            if v >= 4:
                other += '\nplot(na(x="")?1:0)'
            self.assertEqual(self.check(v, other), [(0,)*4] * (2 if v == 3 else 3))
        for v in (5, 6):
            test = 'na(b)?-1:b?1:0' if v == 5 else 'b?1:0'
            self.assertEqual(self.check(v, 'b=bool(bar_index==1 ? na : close-2)\n'
                                        f'plot({test})\nplot(bool(-1)?1:0)'),
                             [(0, -1 if v == 5 else 0, 1, 1), (1,)*4])

    def test_cumulative_exact_inputs_resume_and_missing(self):
        for v in range(1, 7):
            arg = 'x=' if v in (3, 4) else ''
            name = 'ta.cum' if v >= 5 else 'cum'
            body = ('x=bar_index==0 ? 9007199254740993 : -9007199254740992\n'
                    f'plot({name}({arg}x))\nplot({name}(bar_index%2==0 ? na : close))')
            out = self.check(v, body, resume=True)
            self.assertEqual(out[0][1], 1.)
            self.assertEqual(out[1], (None, 4., 4., 12.))

    def test_vwma_price_hole_and_saved_fixed_and_dynamic_calls(self):
        body = ('x=bar_index==1 ? na : close\nplot(vwma(x,2))\n'
                'plot(vwma(x,2+bar_index%2))')
        paired = [(None, None, 5., 50/7), (None, None, 5., 52/8)]
        ratio = [(None, None, 4., 50/7), (None, None, 4., (52/3)/3)]
        for v in (1, 2, 3, 4):
            self.assertEqual(self.check(v, body, resume=True), paired if v < 3 else ratio)
            if v >= 3:
                self.assertEqual(sum(c.overload_id.endswith(RATIO_SUFFIX) for c in self.calls), 2)
                self.assertEqual(self.check(v, body, old=True, resume=True), paired)

    def test_interpolated_ranks_endpoints_and_poisoned_samples(self):
        for v in range(1, 7):
            name = ('ta.' if v >= 5 else '') + 'percentile_linear_interpolation'
            body = ('x=bar_index==1 ? na : close\n' +
                    ''.join(f'plot({name}(close,4,{p}))\n' for p in (0, 25, 50, 100)) +
                    f'plot({name}(x,2,75))')
            out = self.check(v, body, resume=True)
            self.assertEqual(out[:4], [(None,None,None,x) for x in (2.,3.5,5.,8.)])
            self.assertEqual(out[4], (None,None,None,7.5))

    def test_exact_middle_order_statistics(self):
        for v in (4, 5, 6):
            name = 'ta.median' if v >= 5 else 'median'
            out = self.check(v, f'plot({name}(-bar_index,2))\n'
                             f'plot({name}(9007199254740993+bar_index,2))\n'
                             f'plot({name}(bar_index,3))', resume=True)
            self.assertEqual(out, [(None, 0, -1, -2),
                                   (None, 9007199254740993, 9007199254740994, 9007199254740995),
                                   (None, None, 1, 2)])
            self.assertTrue(all(o.value_type.base == 'int' for o in self.outputs))

    def test_pivot_legs_confirmation_and_plateau(self):
        data = replace(self.tape, bars=tuple(replace(b, high=h, low=-h)
                       for b, h in zip(self.tape.bars, (3., 12., 9., 9.), strict=True)))
        for v in (3, 4, 5, 6):
            prefix = 'ta.' if v >= 5 else ''
            legs = '1.9,1.1' if v >= 5 else '1,1'
            body = (f'plot({prefix}pivothigh(1,1))\nplot({prefix}pivotlow(1,1))\n'
                    f'plot({prefix}pivothigh(-low,{legs}))\nplot({prefix}pivotlow(-high,{legs}))\n'
                    'x=bar_index<2 ? 3 : 1\n'
                    f'plot({prefix}pivothigh(x,1,1))\nplot({prefix}pivotlow(-x,1,1))')
            self.assertEqual(self.check(v, body, data, resume=True),
                             [(None, None, x, None) for x in (12., -12.)]*2 + [(None,)*4]*2)

    def test_volume_bands_are_symmetric_and_reset(self):
        for v in (5, 6):
            middle, upper, lower = self.check(v, '[m,u,l]=ta.vwap(close,bar_index%2==1,2.0)\n'
                                               'plot(m)\nplot(u)\nplot(l)', resume=True)
            self.assertEqual(middle, (None, 4., 5.2, 8.))
            # Two units at four and three at six. Population variance 24/25.
            for values, sign in ((upper, 1), (lower, -1)):
                self.assertEqual((*values[:2], values[-1]), (None, 4., 8.))
                self.assertAlmostEqual(values[2], 5.2 + sign * 2 * math.sqrt(24/25))

    def test_random_replay_and_strictly_open_interval(self):
        for v in (4, 5, 6):
            name = 'math.random' if v >= 5 else 'random'
            a, b, near = self.check(v, f'plot({name}(-1,1,12))\nplot({name}(-1,1,12))\n'
                                    f'plot({name}(1.0,1.0000000000000004,1))', resume=True)
            self.assertEqual(a, b)
            self.assertEqual(len(set(a)), 4)
            self.assertTrue(all(-1 < x < 1 for x in a))
            self.assertEqual(near, (math.nextafter(1., 2.),)*4)
            with self.assertRaises(OpenPineError):
                self.check(v, f'plot({name}(1.0,1.0000000000000002,1))')
