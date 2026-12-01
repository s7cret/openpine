"""Pinned scalar overloads through typed IR, conformance and resumed execution."""

from itertools import batched
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.context_ir import ir_nodes
from packages.contracts.model import CallIR
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.session import Session
from packages.marketdata import data_identity, read_bars
from tools.conformance import run_cases
from tools.scalar_color_contracts import operation, result_type, source_rows
from tools.scalar_color_fixtures import CASES, DIRECTORY, SETUP, V5_BOOL_SPARSE, checkpoint_body, pine, witness
from tools.specification import ROOT


class ScalarColorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = read_bars(ROOT/DIRECTORY/'bars.json')

    def test_pinned_types_and_source_argument_order(self):
        for version,count in ((5,67),(6,56)):
            rows = source_rows(self.session.snapshot.references[version]['entries'])
            self.assertEqual(len(rows),count)
            operations = {operation(row) for row in rows}
            setup = SETUP + (V5_BOOL_SPARSE if version == 5 else '')
            for named in (False,True):
                for chunk in batched(rows,18):
                    body = ''.join(witness(row,i,named=named)[0] for i,row in enumerate(chunk))
                    program = self.session.compile(pine(version,body,setup))
                    saved = import_program(export_program(program))
                    self.session.validate_program(saved)
                    calls = (node for node in ir_nodes(saved.statements)
                             if isinstance(node,CallIR) and node.operation in operations)
                    for row,node in zip(chunk,calls,strict=True):
                        with self.subTest(version=version,entry=row['entry_id'],named=named):
                            self.assertEqual((node.operation,node.value_type),(operation(row),result_type(row)))
                            ids = [parameter['name'] for parameter in row['parameters']]
                            explicit = sorted((arg for arg in node.arguments if arg.origin == 'source'),
                                              key=lambda arg:arg.source_index)
                            self.assertEqual([arg.source_index for arg in explicit],list(range(len(ids))))
                            if named:
                                ids.reverse()
                            names = [arg.parameter_id.rsplit('.',1)[-1] for arg in explicit]
                            self.assertEqual(names,ids)

    def test_independent_conformance(self):
        report = run_cases(self.session,cases_path=CASES)
        self.assertEqual((report['executed_programs'],report['expected_rejections']),(10,3))

    def test_fixnan_keeps_the_last_defined_value_across_resume(self):
        for version in (5,6):
            body, colors = checkpoint_body(version)
            program = self.session.compile(pine(version,body))
            oracle = self.session.execute(program,data=self.data)
            self.assertEqual(oracle.outputs[0].values,(None,20.,20.,40.))
            self.assertEqual(oracle.outputs[1].colors,tuple(colors))
            runtime = self.session.validate_program(program)
            for cut in (1,2,3):
                first = HistoricalDriver(runtime.prepare(program),MemorySource(self.data))
                checkpoints = []
                self.assertFalse(first.run(pause_after=cut,checkpoint=lambda driver:
                    checkpoints.append(loads(canonical(driver.checkpoint())))))
                values = [row['value'] for row in checkpoints[0]['states'] if row['kind'] == 'series.fixnan']
                self.assertCountEqual(values,[None,None] if cut == 1 else [20.,colors[1]])
                resumed = HistoricalDriver(runtime.prepare(program),MemorySource(self.data))
                resumed.restore(checkpoints[0])
                self.assertTrue(resumed.run())
                self.assertEqual(resumed.finish(data_identity(self.data)),oracle)

    def test_missing_values_are_typed_and_numeric_truncation_is_towards_zero(self):
        common = '''plot(na(string(x=na)) ? 1 : 0)
plot(na(color(x=na)) ? 1 : 0)
plot(int(x=-12.75))
plot(float(x=3))
plot(na(int(x=na)) ? 1 : 0)
plot(nz(source=float(na),replacement=6))
plot(nz(source=color(na)) == #00000000 ? 1 : 0)
plot(nz(replacement=#102030,source=color(na)) == #102030 ? 1 : 0)
'''
        for version in (5,6):
            boolean = ('plot(na(bool(float(na))) ? 1 : 0)\n'
                       'plot(nz(bool(na),true) ? 1 : 0)\n' if version == 5 else
                       'plot(bool(float(na)) ? 1 : 0)\nplot(bool(-1.25) ? 1 : 0)\n')
            _,result = self.session.run(pine(version,common+boolean),data=self.data)
            self.assertEqual([row.values[0] for row in result.outputs],
                             [1,1,-12,3.,1,6.,1,1,int(version == 5),1])
            with self.assertRaises(OpenPineError) as caught:
                self.session.run(pine(version,'plot(int(-1e20))\n'),data=self.data)
            self.assertEqual(caught.exception.diagnostic.code,'VALUE_RANGE')

    def test_clamped_colors_reach_fills_and_drawing_objects(self):
        body = '''c = color.rgb(260,-1,64,100)
a = plot(close)
b = plot(close+1)
fill(a,b,color=c)
var line trace = line.new(0,close,1,close,color=color.new(c,-1))
'''
        _,result = self.session.run(pine(6,body),data=self.data)
        self.assertEqual(result.outputs[2].colors,('#FF004000',)*4)
        self.assertEqual([line.color for line in result.lines],['#FF0040FF'])


if __name__ == '__main__':
    unittest.main()
