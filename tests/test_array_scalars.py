"""Pine array overloads, numeric edge cases and saved-IR execution evidence."""

from itertools import batched
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID
from packages.contracts.context_ir import ir_nodes
from packages.contracts.model import ArrayIR, ValueType
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.session import Session
from packages.marketdata import data_identity, read_bars
from tools.array_scalar_contracts import OPERATIONS, source_rows
from tools.array_scalar_fixtures import CASES, DIRECTORY, PERSISTENT, SETUP, pine, witness
from tools.conformance import run_cases
from tools.specification import ROOT


class ArrayScalarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)

    def test_every_pinned_overload_compiles_as_namespace_and_method(self):
        for version,count in ((5,41),(6,42)):
            rows = source_rows(self.session.snapshot.references[version]['entries'])
            self.assertEqual(len(rows),count)
            for style in ('positional','named','method'):
                for batch in batched(rows,24):
                    with self.subTest(version=version,style=style,first=batch[0]['entry_id']):
                        body = SETUP+''.join(witness(row,i,style)[0] for i,row in enumerate(batch))
                        program = self.session.compile(pine(version,body))
                        restored = import_program(export_program(program))
                        self.session.validate_program(restored)
                        calls = [node for node in ir_nodes(restored.statements)
                                 if isinstance(node,ArrayIR) and node.operation in OPERATIONS]
                        for row,call in zip(batch,calls,strict=True):
                            with self.subTest(entry=row['entry_id']):
                                self.assertEqual(call.operation,row['name'][6:])
                                names = tuple(p['name'] for p in row['parameters'])
                                self.assertEqual(tuple(arg.parameter_id for arg in call.arguments),names)
                                output, = row['result_type_spellings']
                                if output.startswith('array<'):
                                    expected = ValueType('array.'+output[6:-1],'series')
                                elif ' ' in output:
                                    qualifier,base = output.split()
                                    expected = ValueType(base,qualifier)
                                else:
                                    expected = ValueType(output)
                                self.assertEqual(call.value_type,expected)
                                n = len(names)
                                if style=='named':
                                    order = tuple(reversed(range(n)))
                                elif style=='method':
                                    order = (0,*reversed(range(1,n)))
                                else:
                                    order = tuple(range(n))
                                self.assertEqual(call.evaluation_order,order)

    def test_defaults_and_version_specific_average(self):
        for version in (4,5,6):
            declaration = 'study' if version==4 else 'indicator'
            text = (f'//@version={version}\n{declaration}("Defaults")\n'
                    'a = array.from(2,3,8)\nplot(array.avg(a))\nplot(array.min(a))\n'
                    'plot(array.variance(a))\nplot(array.covariance(a,a))\n')
            program = self.session.compile(text)
            result = self.session.execute(program,data=read_bars(ROOT/DIRECTORY/'bars.json'))
            average = result.outputs[0]
            self.assertEqual(average.value_type.base,'float' if version==4 else 'int')
            self.assertEqual(average.values,(13/3 if version==4 else 4,)*3)
            calls = [node for node in ir_nodes(program.statements)
                     if isinstance(node,ArrayIR) and node.operation in ('variance','covariance')]
            for node in calls:
                if version>=5:
                    self.assertEqual(node.arguments[-1].parameter_id,'biased')
                    self.assertEqual(node.arguments[-1].origin,'default')
                    self.assertIs(node.arguments[-1].expression.value,True)

    def test_manual_array_values_and_rejections(self):
        result = run_cases(self.session,cases_path=CASES)
        self.assertEqual((result['executed_programs'],result['expected_rejections']),(8,6))

    def test_ordered_array_survives_each_checkpoint_cut(self):
        data = read_bars(ROOT/DIRECTORY/'bars.json')
        for version in (5,6):
            program = self.session.compile(pine(version,PERSISTENT))
            expected = self.session.execute(program,data=data)
            runtime = self.session.validate_program(program)
            for cut in (1,2):
                driver = HistoricalDriver(runtime.prepare(program),MemorySource(data))
                saved = []
                self.assertFalse(driver.run(pause_after=cut,checkpoint=lambda current:
                    saved.append(loads(canonical(current.checkpoint())))))
                resumed = HistoricalDriver(runtime.prepare(program),MemorySource(data))
                resumed.restore(saved[0])
                self.assertTrue(resumed.run())
                self.assertEqual(resumed.finish(data_identity(data)),expected)


if __name__=='__main__':
    unittest.main()
