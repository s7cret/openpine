"""Pine v5/v6 scalar math binding, finite arithmetic and saved IR evidence."""

from itertools import batched
from math import copysign
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID
from packages.contracts.context_ir import ir_nodes
from packages.contracts.model import CallIR
from packages.contracts.numeric_functions import NumericError, invoke
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from tools.conformance import run_cases
from tools.math_scalar_contracts import checked_entries, projection, read_type, source_forms
from tools.math_scalar_fixtures import CASES, SETUP, call_text, pine


class MathScalarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)

    def test_positional_and_named_binding_cover_every_type_vector(self):
        for version in (5,6):
            catalog = self.session.catalog_for(version)
            entries = self.session.snapshot.references[version]['entries']
            expected_ids = set(checked_entries(entries,catalog.signatures))
            self.assertEqual(len(expected_ids),74)
            combinations = [
                (name,parameters,vector,row['entry_id'],result)
                for (name,parameters),rows in source_forms(entries).items()
                for vector,row,result in projection(rows) if row is not None
            ]
            self.assertEqual(len(combinations),232)
            self.assertEqual({row[3] for row in combinations},expected_ids)
            for named in (False,True):
                for batch in batched(combinations,32):
                    with self.subTest(version=version,named=named,first=batch[0][:3]):
                        body = ''.join(f'plot({call_text(name,parameters,vector,named=named)})\n'
                                       for name,parameters,vector,_,_ in batch)
                        program = self.session.compile(pine(version,body,SETUP))
                        restored = import_program(export_program(program))
                        self.session.validate_program(restored)
                        calls = [x for x in ir_nodes(restored.statements)
                                 if isinstance(x,CallIR) and x.operation.startswith('numeric.')
                                 and x.operation != 'numeric.int']
                        for (name,parameters,vector,_,result),node in zip(batch,calls,strict=True):
                            self.assertEqual(node.operation,name.replace('math.','numeric.',1))
                            self.assertEqual(node.value_type,result)
                            self.assertEqual(tuple(a.expression.value_type for a in node.arguments),
                                             tuple(map(read_type,vector)))
                            order = range(len(parameters))
                            self.assertEqual(node.evaluation_order,tuple(reversed(order) if named else order))

    def test_manual_values_and_rejections(self):
        outcome = run_cases(self.session,cases_path=CASES)
        self.assertEqual((outcome['executed_programs'],outcome['expected_rejections']),(8,6))

    def test_round_checks_extreme_precision_without_large_intermediates(self):
        for version in (5,6):
            with self.subTest(version=version):
                cases = (
                    ((-13.,-2**63),-0.), ((13.5,2**63-1),13.5), ((5e-324,323),1e-323),
                    ((2.5e100,-100),3e100), ((-2.5e100,-100),-2e100),
                    ((-1.25,1),-1.2), ((1.25,1),1.3), ((None,2),None),
                )
                for arguments,expected in cases:
                    result = invoke('numeric.round',arguments,version=version)
                    self.assertEqual(result,expected)
                    if expected == 0.:
                        self.assertEqual(copysign(1.,result),copysign(1.,expected))
                with self.assertRaisesRegex(NumericError,'finite real range'):
                    invoke('numeric.round',(1.79e308,-308),version=version)
                with self.assertRaisesRegex(NumericError,'int64'):
                    invoke('numeric.abs',(-2**63,),version=version)
        with self.assertRaisesRegex(NumericError,'-15..15'):
            invoke('numeric.round',(1.25,16),version=3)
        self.assertEqual(invoke('numeric.round',(1.25,16),version=4), 1.25)
        self.assertEqual(invoke('numeric.round',(1.25,2**63-1),version=4), 1.25)


if __name__ == '__main__':
    unittest.main()
