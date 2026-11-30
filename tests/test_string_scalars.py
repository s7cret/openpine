"""Verify pinned scalar strings through compilation, execution and checkpoints."""

from itertools import batched
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID
from packages.contracts.context_ir import ir_nodes
from packages.contracts.inputs import admitted_settings, definitions, settings_for
from packages.contracts.model import CallIR
from packages.contracts.scalar_functions import ScalarError, invoke
from packages.contracts.script_strings import MODERN_LENGTH
from packages.contracts.wire import canonical, loads, read_json
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.session import Session
from packages.marketdata import data_identity, read_bars
from tools.conformance import run_cases
from tools.specification import ROOT
from tools.string_scalar_contracts import checked_entries, projection, read_type, source_forms
from tools.string_scalar_fixtures import CASES, DIRECTORY, SETUP, call_text, pine


class StringScalarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)

    def test_pinned_qualifiers_and_argument_order(self):
        for version,count in ((5,44),(6,41)):
            catalog = self.session.catalog_for(version)
            entries = self.session.snapshot.references[version]['entries']
            admitted = checked_entries(entries,catalog.signatures)
            combinations = [
                (name,params,vector,row['entry_id'],result)
                for (name,params),rows in source_forms(entries).items()
                for vector,row,result in projection(rows,len(params))
            ]
            self.assertEqual(len(combinations),628)
            self.assertEqual(len(admitted),count)
            self.assertEqual(set(admitted),{row[3] for row in combinations})
            for named in (False,True):
                for batch in batched(combinations,32):
                    with self.subTest(version=version,named=named,first=batch[0][:3]):
                        body = ''.join(f'value_{i} = {call_text(name,params,vector,named=named)}\n'
                                       for i,(name,params,vector,_,_) in enumerate(batch))
                        program = self.session.compile(pine(version,body+'plot(close)\n',SETUP))
                        restored = import_program(export_program(program))
                        self.session.validate_program(restored)
                        calls = [x for x in ir_nodes(restored.statements)
                                 if isinstance(x,CallIR) and x.operation.startswith('scalar.')]
                        for (name,params,vector,row,result),node in zip(batch,calls,strict=True):
                            # v6 has one pinned substring row per qualifier but
                            # separate two- and three-argument internal contracts.
                            if name=='str.substring':
                                self.assertEqual(node.operation,'scalar.substring' if len(params)==2 else 'scalar.substring.end')
                            else:
                                self.assertEqual(node.operation,admitted[row])
                            self.assertEqual(node.value_type,result)
                            self.assertEqual(tuple(a.expression.value_type for a in node.arguments[:len(params)]),
                                             tuple(map(read_type,vector)))
                            explicit = range(len(params))
                            order = tuple(reversed(explicit) if named else explicit)
                            defaults = tuple(range(len(params),len(node.arguments)))
                            self.assertEqual(node.evaluation_order,order+defaults)
                            self.assertTrue(all(node.arguments[i].origin=='default' for i in defaults))

    def test_independent_values_and_rejections(self):
        outcome = run_cases(self.session,cases_path=CASES)
        self.assertEqual((outcome['executed_programs'],outcome['expected_rejections']),(8,6))

    def test_all_long_state_cuts_resume(self):
        directory = ROOT/DIRECTORY
        cases = read_json(ROOT/CASES)['cases']
        for row in (item for item in cases if item['case_id'].endswith('-long-state')):
            program = self.session.compile((directory/row['source']).read_text(encoding='utf-8'))
            data = read_bars(directory/row['bars'])
            expected = self.session.execute(program,data=data)
            runtime = self.session.validate_program(program)
            for cut in (1,2):
                source = MemorySource(data)
                before = HistoricalDriver(runtime.prepare(program),source)
                saved = []
                self.assertFalse(before.run(pause_after=cut,checkpoint=lambda current:
                    saved.append(loads(canonical(current.checkpoint())))))
                self.assertIn('😀'*MODERN_LENGTH,saved[0]['persistent'].values())
                after = HistoricalDriver(runtime.prepare(program),MemorySource(data))
                after.restore(saved[0])
                self.assertTrue(after.run())
                self.assertEqual(after.evaluation.finish(data_identity(data)),expected)

    def test_long_text_budget_and_frozen_request_path(self):
        source = 'a'*MODERN_LENGTH
        missing = 'a'*(MODERN_LENGTH-1)+'b'
        for version in (5,6):
            with self.subTest(version=version):
                self.assertIsNone(invoke('scalar.pos',(source,missing),version=version,script=True))
                self.assertEqual(invoke('scalar.replace_all',(source,'aa','x'),version=version,script=True),
                                 'x'*(MODERN_LENGTH//2))
                exact = 'ß'*(MODERN_LENGTH//2)
                self.assertEqual(invoke('scalar.upper',(exact,),version=version,script=True),'S'*MODERN_LENGTH)
                with self.assertRaisesRegex(ScalarError,'before allocation'):
                    invoke('scalar.upper',(exact+'ß',),version=version,script=True)
                with self.assertRaisesRegex(ScalarError,'before allocation'):
                    invoke('scalar.replace_all',(source,'','x'),version=version,script=True)
                with self.assertRaisesRegex(ScalarError,'4096 code points'):
                    invoke('scalar.pos',(source,missing),version=version)

    def test_long_input_settings_and_concatenation(self):
        half = '😀'*(MODERN_LENGTH//2)
        data = read_bars(ROOT/DIRECTORY/'bars.json')
        for version in (5,6):
            with self.subTest(version=version):
                program = self.session.compile(pine(version,
                    'value = input.string("initial")\nplot(str.length(value+value))\n'))
                input_id = definitions(program)[0].input_id
                settings = settings_for(program,{input_id:half})
                self.assertEqual(admitted_settings(program,loads(canonical(settings))),settings)
                result = self.session.execute(program,data=data,inputs={input_id:half})
                self.assertEqual(result.outputs[0].values,(MODERN_LENGTH,)*3)
                with self.assertRaisesRegex(ValueError,'string'):
                    settings_for(program,{input_id:half+half+'x'})


if __name__ == '__main__':
    unittest.main()
