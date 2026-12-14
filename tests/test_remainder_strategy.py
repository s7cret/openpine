"""Saved v5/v6 calculation settings and time-ordered stop-limit observations."""
from pathlib import Path
import tempfile
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.magnifier import PROFILE
from packages.contracts.strategy_ir import broker_policy
from packages.contracts.wire import canonical, loads
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.marketdata import data_identity, from_payload
from packages.storage.objects import ObjectStore
from packages.storage.results import ResultSink
from tests.test_trading_data import SavedSession
from tools.trailing_fixtures import bars

FLAT = (100, 100, 100, 100)
ENTRY = '''if bar_index==0
    strategy.entry("L",strategy.long,1)
'''


def months():
    payload = bars([FLAT, (100, 200, 100, 200), (200, 200, 90, 90)])
    payload['timeframe'] = 'M'
    for row, day in zip(payload['bars'], (0, 31, 59), strict=True):
        row['time'] = day * 86400000
    return from_payload(payload)


def magnifier():
    return dict(schema_version=PROFILE, snapshot_id='a'*64, missing='reject',
                cycle_settings=None, checkpoint_every_children=0)


class StrategyCalculationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from packages.storage.trade_index import TradeIndex
        cls.session = SavedSession(profile_id=HISTORICAL_PROFILE_ID, trade_history_factory=TradeIndex)

    def program(self, version, settings, body='plot(close)'):
        return self.session.compile(f'//@version={version}\n'
            f'strategy("Clock",initial_capital=1000,default_qty_type=strategy.fixed{settings})\n{body}')

    def test_rate_changes_ratios_only(self):
        for version in (5, 6):
            expected = None
            for rate in (0, 2, 5, -1.5):
                program = self.program(version, f',risk_free_rate={rate}', ENTRY+'plot(strategy.equity)')
                result = self.session.execute(program, data=months())
                self.assertEqual(result.outputs[0].values, (1000., 1100., 990.))
                metrics = result.simulation['risk_adjusted_returns']
                self.assertEqual(metrics['months'], 3)
                # Returns 0%, +10%, -10%. Only the third contributes to downside.
                self.assertAlmostEqual(metrics['sharpe'], (-rate/1200)/(.02/3)**.5)
                self.assertAlmostEqual(metrics['sortino'], (-rate/1200)/(.01/3)**.5)
                if expected is None:
                    expected = result.simulation['statistics']
                self.assertEqual(expected, result.simulation['statistics'])

    def test_depth_resets_series_orders_history_and_chart_clock(self):
        data = from_payload(bars([(20, 20, 20, 20), (40, 40, 40, 40), FLAT, (110, 110, 110, 110)]))
        for version in (5, 6):
            program = self.program(version, ',calc_bars_count=1+1,max_bars_back=8,precision=2,shorttitle="Short"',
                ENTRY+'''var first=close
plot(first)
plot(ta.cum(close),color=color.green)
plot(close[1])
plot(strategy.position_size)
plot(last_bar_index)
plot(barstate.isfirst?1:0)
plot(barstate.islast?1:0)''')
            result = self.session.execute(program, data=data)
            self.assertEqual([o.values for o in result.outputs], [(None, None, *tail) for tail in
                [(100., 100.), (100., 210.), (None, 100.), (0., 1.), (1, 1), (1, 0), (0, 1)]])
            self.assertEqual(result.declaration.shorttitle, 'Short')
            self.assertEqual(result.declaration.number_format.declaration.precision, 2)
            self.assertEqual(result.simulation['statistics']['orders'], 1)
            for depth in (0, 4, 100):
                full = self.program(version, f',calc_bars_count={depth}', 'plot(bar_index)')
                self.assertEqual(self.session.execute(full, data=data).outputs[0].values, (0, 1, 2, 3))

    def test_prefix_does_not_paint_or_leak_clock_and_trade_indices(self):
        data = from_payload(bars([FLAT]*4))
        program = self.program(6, ',calc_bars_count=2', ENTRY+'''bgcolor(color.blue)
barcolor(color.red)
plot(time("",bars_back=1))
plot(strategy.opentrades.entry_bar_index(0))''')
        result = self.session.execute(program, data=data)
        self.assertEqual(result.outputs[0].colors[:2], (None, None))
        self.assertEqual(result.outputs[1].colors[:2], (None, None))
        self.assertEqual(result.outputs[2].values, (None, None, None, 120000))
        self.assertEqual(result.outputs[3].values, (None, None, None, 1))

    def test_tick_ohlcv_and_rollback(self):
        data = from_payload(bars([(103, 106, 98, 102), (100, 106, 98, 102)]))
        body = '''varip int n=0
var int ordinary=0
varip float path=0.
varip float seen=0.
varip float spread=0.
if n%4==0
    path:=0.
    seen:=0.
    spread:=0.
if barstate.isconfirmed and barstate.ishistory
    n:=n+1
ordinary:=ordinary+1
path:=path*1000+close
seen:=seen+volume
spread:=spread*10+(high-low)
plot(n)
plot(ordinary)
plot(path)
plot(seen)
plot(spread)
plot(close[1])'''
        for setting in ('', ',calc_on_every_history_tick=false', ',calc_on_every_tick=true'):
            result = self.session.execute(self.program(6, setting, body), data=data)
            self.assertEqual(result.outputs[0].values, (1, 2))
        program = self.program(6, ',calc_on_every_history_tick=not false', body)
        result = self.session.execute(program, data=data)
        self.assertEqual([o.values for o in result.outputs],
                         [(4, 8), (1, 2), (103106098102., 100098106102.), (2.5, 2.5), (388., 288.), (None, 102.)])
        self.assertTrue(result.simulation['calculation_cycle']['synthetic_tick_calculations'])

    def test_every_bar_checkpoint_before_and_after_first_calculation(self):
        data = from_payload(bars([FLAT]*5))
        body = '''varip n=0
n:=n+1
if n==1
    strategy.entry("L",strategy.long,1)
plot(n)
plot(close[1])
plot(ta.cum(close))
plot(time("",bars_back=1))
plot(strategy.position_size)'''
        program = self.program(6, ',calc_on_every_history_tick=true,calc_bars_count=3', body)
        expected = self.session.execute(program, data=data)
        self.assertEqual(expected.outputs[0].values, (None, None, 4, 8, 12))
        self.assertEqual(expected.outputs[-1].values, (None, None, 1., 1., 1.))
        self.assertEqual(expected.simulation['calculation_cycle']['passes'], 12)
        runtime = self.session.validate_program(program)

        def driver():
            return HistoricalDriver(runtime.prepare(program), MemorySource(data), simulation_policy=broker_policy(program))

        for cut in range(1, 5):
            first = driver()
            first.run(pause_after=cut, checkpoint=lambda d: None)
            second = driver()
            second.restore(loads(canonical(first.checkpoint())))
            second.run()
            self.assertEqual(second.finish(data_identity(data)), expected)

    def test_streaming_ratios_include_sealed_and_pending_marks_after_resume(self):
        program = self.program(6, ',risk_free_rate=5', ENTRY+'plot(strategy.equity)')
        data = months()
        baseline = self.session.execute(program, data=data)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            objects = ObjectStore(root/'objects')
            first = ResultSink(objects, root/'first')
            tail = ResultSink(objects, root/'tail')
            try:
                driver = self.session.stream_driver(program, MemorySource(data), first)
                driver.run(pause_after=2, checkpoint=lambda d: None)
                first.trade_sink.flush()
                state = loads(canonical(driver.checkpoint()))
                prefix = driver.output_checkpoint(first)
                resumed = self.session.stream_driver(program, MemorySource(data), tail)
                tail.restore(prefix, 2)
                resumed.restore(state)
                resumed.run()
                self.assertEqual(resumed.simulation.summary()['risk_adjusted_returns'],
                                 baseline.simulation['risk_adjusted_returns'])
            finally:
                first.close()
                tail.close()

    def test_invalid_saved_calculation_fields_rejected(self):
        from dataclasses import replace
        from packages.execution.artifacts import export_program, import_program
        program = self.program(6, ',calc_bars_count=2')
        header, *body = program.statements
        args = header.arguments
        malformed = replace(header, arguments=(*args[:-3], args[-2], args[-2], args[-1]))
        with self.assertRaises(OpenPineError):
            self.session.validate_program(import_program(export_program(
                replace(program, statements=(malformed, *body)))))

    def test_activated_on_creation_bar_resumes_at_later_limit(self):
        data = from_payload(bars([(100, 106, 98, 102), (98, 102, 95, 98)]))
        program = self.program(6, ',calc_on_every_history_tick=true',
            '''varip n=0
n:=n+1
if n==1
    strategy.entry("S",strategy.long,1,stop=105,limit=99)
plot(strategy.position_size)''')
        runtime = self.session.validate_program(program)

        def driver():
            return HistoricalDriver(runtime.prepare(program), MemorySource(data), simulation_policy=broker_policy(program))

        first = driver()
        first.run(pause_after=1, checkpoint=lambda d: None)
        self.assertEqual(first.simulation.broker.entries['S'].activated_bar, 0)
        second = driver()
        second.restore(loads(canonical(first.checkpoint())))
        second.run()
        self.assertEqual(second.finish(data_identity(data)).outputs[0].values, (0., 1.))

    def test_history_tick_with_magnifier_includes_lower_observations(self):
        parent = bars([FLAT]*2)
        parent['timeframe'] = '2'
        for row in parent['bars']:
            row['time'] *= 2
            row['volume'] = 2.
        data = from_payload(parent)
        lower = from_payload(bars([FLAT]*4))
        program = self.program(6, ',calc_on_every_history_tick=true,use_bar_magnifier=true',
            '''varip n=0
n:=n+1
plot(n)''')
        runtime = self.session.validate_program(program)

        def driver():
            return HistoricalDriver(runtime.prepare(program), MemorySource(data), simulation_policy=broker_policy(program),
                                    magnifier=magnifier(), lower_source=MemorySource(lower))

        first = driver()
        first.run(pause=lambda: first.magnifier.observations == 9, checkpoint=lambda d: None)
        second = driver()
        second.restore(loads(canonical(first.checkpoint())))
        second.run()
        self.assertEqual(second.finish(data_identity(data)).outputs[0].values, (8, 16))

    def test_version_and_type_boundaries(self):
        for version in (3, 4, 5, 6):
            invalid = [',risk_free_rate=close', ',calc_bars_count=-1', ',calc_bars_count=1.5',
                       ',calc_bars_count=10000001', ',calc_on_every_history_tick=close>0',
                       ',calc_on_every_history_tick=1']
            if version < 6:
                invalid.append(',calc_on_every_history_tick=false')
            if version < 5:
                invalid.extend((',risk_free_rate=0', ',calc_bars_count=2'))
            for flags in invalid:
                with self.subTest(version=version, flags=flags), self.assertRaises(OpenPineError):
                    self.program(version, flags)

    def test_stop_limit_paths_by_command_and_version(self):
        # Both datasets have the same second-bar OHLC. The lower prices visit
        # the stop and limit in opposite orders within that parent.
        for version in (3, 4, 5, 6):
            for command in ('entry', 'order'):
                program = self.program(version, ',use_bar_magnifier=true' if version >= 5 else '',
                    f'''if bar_index==0
    strategy.{command}("L",strategy.long,1,stop=105,limit=99)
plot(strategy.position_size)''')
                for first, last, expected in ((106, 98, 1.), (98, 106, 0.)):
                    parent = bars([FLAT, (100, 106, 98, 102)])
                    parent['timeframe'] = '4'
                    for row in parent['bars']:
                        row['volume'] = 4.
                        row['time'] *= 4
                    lower = bars([FLAT]*4 + [(x, x, x, x) for x in (100, first, last, 102)])
                    result = self.session.execute(program, data=from_payload(parent),
                        lower_data=from_payload(lower), magnifier=magnifier())
                    self.assertEqual(result.outputs[0].values, (0., expected), (version, command, first))
                    self.assertEqual(result.simulation['statistics']['fills'], int(expected))
