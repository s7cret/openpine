"""Historical calls keep their observed state and version boundaries."""
from pathlib import Path
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.wire import canonical, loads
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.session import Session
from packages.marketdata import data_identity, from_payload
from tools.conformance import run_cases


class LegacyCoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.fixtures = Path(__file__).resolve().parents[1] / 'conformance/legacy-core'
        cls.bars = from_payload(loads((cls.fixtures / 'bars.json').read_bytes()))

    def test_corpus_and_resume_keep_both_iff_branches_and_fill_references(self):
        report = run_cases(self.session, cases_path='conformance/legacy-core/cases.json')
        self.assertEqual(report['executed_programs'], 4)
        for version in range(1,5):
            with self.subTest(version=version):
                source = (self.fixtures / f'v{version}-legacy-core.pine').read_text()
                program, baseline = self.session.run(source, data=self.bars)
                runtime = self.session.validate_program(program)

                def driver():
                    return HistoricalDriver(runtime.prepare(program), MemorySource(self.bars))

                first, resumed = driver(), driver()
                saved = []
                first.run(pause_after=2, checkpoint=lambda d: saved.append(loads(canonical(d.checkpoint()))))
                resumed.restore(saved[0])
                resumed.run()
                self.assertEqual(resumed.finish(data_identity(self.bars)), baseline)

    def test_ratio_propagates_na_and_resolves_zero_denominators(self):
        code = """//@version=4
study("Ratios")
loss = bar_index == 0 ? float(na) : bar_index <= 2 ? 0.0 : -1.0
gain = bar_index <= 1 ? 0.0 : 1.0
plot(rsi(x=gain, y=loss))
"""
        _, result = self.session.run(code, data=self.bars)
        self.assertEqual(result.outputs[0].values, (None,None,100.,None,None))

    def test_numeric_conditions_and_string_result_are_compatible(self):
        code = """//@version=4
study("Conditional")
value = iff(bar_index, string("valid"), "initial")
plot(value == "valid" ? 1 : 0)
"""
        _, result = self.session.run(code, data=self.bars)
        self.assertEqual(result.outputs[0].values, (0,1,1,1,1))
        with self.assertRaises(OpenPineError) as error:
            self.session.compile(code.replace('version=4','version=5').replace('study(','indicator('))
        self.assertEqual(error.exception.diagnostic.code,'SIGNATURE_UNAVAILABLE')
