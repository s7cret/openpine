"""Observe script diagnostics, persisted history and deterministic random state."""
from pathlib import Path
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.wire import canonical, loads
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.session import Session
from packages.marketdata import data_identity, read_bars
from tools.conformance import run_cases


class ScriptOperationsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.bars = read_bars(Path(__file__).resolve().parents[1]/'conformance/script-operations/bars.json')

    def test_corpus_logs_at_each_severity_and_keeps_running(self):
        with self.assertLogs('openpine.pine',level='INFO') as emitted:
            result = run_cases(self.session,cases_path='conformance/script-operations/cases.json')
        self.assertEqual((result['executed_programs'],result['expected_rejections']),(6,2))
        self.assertEqual(len(emitted.records),48)
        for record,level in zip(emitted.records[:6],('INFO','INFO','WARNING','WARNING','ERROR','ERROR'),strict=True):
            self.assertEqual(record.levelname,level)
            self.assertIn('bar=0 time=0',record.getMessage())
        self.assertIn('12.5',emitted.records[1].getMessage())

    def test_ordinary_and_drawn_refs_keep_id_through_casts(self):
        p = self.session.compile("""//@version=6
indicator("Cast")
b=box.new(0, 20, 1, 10)
c=box(b)
box.set_top(c,50)
plot(box.get_top(b))
""")
        result = self.session.execute(p,data=self.bars)
        self.assertEqual(result.outputs[0].values,(50.,)*4)

    def test_random_sequence_and_reserved_history_resume_together(self):
        code = """//@version=6
indicator("Streams")
max_bars_back(close, 3)
p=bar_index%3
plot(close[p])
r=math.random(0,1,19)
plot(r)
plot(math.random(0,1,19))
"""
        program = self.session.compile(code)
        runtime = self.session.validate_program(program)
        expected = self.session.execute(program,data=self.bars)

        def driver():
            return HistoricalDriver(runtime.prepare(program),MemorySource(self.bars))

        first,resumed = driver(),driver()
        saved = []
        first.run(pause_after=2,checkpoint=lambda d:saved.append(loads(canonical(d.checkpoint()))))
        self.assertEqual(first.history.capacities['reference:close'],3)
        resumed.restore(saved[0]);resumed.run()
        self.assertEqual(resumed.finish(data_identity(self.bars)),expected)
        self.assertEqual(expected.outputs[1].values,expected.outputs[2].values)
        self.assertEqual(len(set(expected.outputs[1].values)),4)

    def test_reservation_bounds_and_series_timestamp_errors_are_reported(self):
        for body,expected in (
            ('max_bars_back(close, 1)\nplot(close[2])','HISTORY_RESERVE_SIZE'),
            ('day=bar_index>0 ? "invalid" : "2024-02-29"\nplot(timestamp(day))','TIMESTAMP_DATE'),
            ('plot(math.random(2,1,7))','RANDOM_RANGE'),
            ('plot(close)\nruntime.error("stop")','PINE_RUNTIME_ERROR'),
        ):
            with self.subTest(body=body),self.assertRaises(OpenPineError) as error:
                self.session.run('//@version=6\nindicator("Bounds")\n'+body,data=self.bars)
            self.assertEqual(error.exception.diagnostic.code,expected)
