"""Footprint arithmetic, versioned IR, immutable reference history and recovery."""

from copy import deepcopy
import unittest

from apps.openpine.launches import requirements_for
from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.wire import canonical, loads, read_json
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from packages.marketdata import data_identity
from packages.marketdata.providers import input_snapshot
from packages.runtime.footprint import aggregate
from tools.conformance import context_inputs, market_source, run_cases, run_market_case
from tools.footprint_fixtures import CASES, DIRECTORY, INDICATOR, STRATEGY
from tools.specification import ROOT


class FootprintTests(unittest.TestCase):
    def test_overlap_exclusive_high_and_flat_print(self):
        samples = [(.5,2.5,2.5,8,0), (1,2,1,3,1)]
        total, rows, poc, vah, val, first = aggregate(samples,'1',1,70,300)
        self.assertEqual(total,(8.,3.,11.,5.))
        self.assertEqual([r[:2] for r in rows],[[2.,0.],[4.,3.],[2.,0.]])
        self.assertEqual((poc,vah,val,first),(1,1,1,0))
        samples.append((3,3,3,1,0))
        self.assertEqual([r[2] for r in aggregate(samples,'1',1,100,300)[1]],[2.,7.,2.,1.])

    def test_poc_midpoint_and_area_ties(self):
        from packages.runtime.footprint import value_area
        self.assertEqual(value_area([4,4,4,4], 8), (1,2,1))
        self.assertEqual(value_area([4,4,4,4], 12), (1,2,0))
        self.assertEqual(value_area([1,5,3], 7), (1,1,1))
        self.assertEqual(aggregate([(0,0,0,5,1),(3,3,3,0,1)],'1',1,100,300)[2:5],(0,3,0))

    @classmethod
    def setUpClass(cls):
        cls.folder = ROOT / DIRECTORY
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.snapshot = input_snapshot(read_json(cls.folder/'primary.json'))
        cls.inputs = context_inputs(cls.folder/'contexts.json',market_inputs=True)

    def test_manual_conformance(self):
        result = run_cases(self.session,cases_path=CASES)
        self.assertEqual((result['executed_programs'],result['expected_rejections']),(1,2))

    def test_history_and_checkpoint_recover_row_objects_and_direction(self):
        script = INDICATOR + '''
var footprint initial = na
if bar_index == 0
    initial := fp
array<volume_row> returned = na(initial) ? na : initial.rows()
if not na(returned)
    array.clear(returned)
plot(na(initial) ? na : array.size(initial.rows()),"Original rows")
plot(na(initial) ? na : initial.poc().total_volume(),"Original POC")
'''
        program = import_program(export_program(self.session.compile(script)))

        def driver():
            return self.session.stream_driver(program,market_source(self.snapshot),None,**self.inputs)

        baseline = driver()
        baseline.run()
        expected = baseline.finish(data_identity(self.snapshot.data))
        self.assertEqual(expected.outputs[-2].values,(3,3,3,3))
        self.assertEqual(expected.outputs[-1].values,(10.5,10.5,10.5,10.5))
        for cut in (1,2,3):
            checkpoints = []
            driver().run(pause_after=cut,checkpoint=lambda d: checkpoints.append(loads(canonical(d.checkpoint()))))
            resumed = driver()
            resumed.restore(checkpoints[0])
            resumed.run()
            self.assertEqual(resumed.finish(data_identity(self.snapshot.data)),expected)
            forged = deepcopy(checkpoints[0])
            cursor, = forged['groups'].values()
            cursor['previous_side'] = 2
            with self.assertRaisesRegex(ValueError,'footprint cursor'):
                driver().restore(forged)

    def test_strategy_uses_market_open_after_confirmed_delta(self):
        _,result = run_market_case(self.session,STRATEGY,'footprint strategy',self.snapshot,dict(self.inputs))
        self.assertEqual(result.outputs[0].values,(5.,-9.,None,None))
        fills = [row['value'] for row in result.simulation['events'] if row['kind']=='fill']
        self.assertEqual([(row['bar_index'],row['price']) for row in fills],[(1,'12')])

    def test_plan_requires_the_lower_market_and_mintick(self):
        program = self.session.compile(INDICATOR)
        unresolved = requirements_for(program,'example')
        self.assertEqual(unresolved['required_primary_fields'],['symbol','timeframe'])
        ready = requirements_for(program,'example',primary_context=self.inputs['primary_context'])
        row, = ready['contexts']
        self.assertEqual((row['symbol'],row['timeframe']),('TEST:FP','1'))
        self.assertEqual(row['requests'][0]['kind'],'footprint')
        with self.assertRaisesRegex(OpenPineError,'pinned one-minute snapshot'):
            self.session.stream_driver(program,market_source(self.snapshot),None,
                                       primary_context=self.inputs['primary_context'])
        source = market_source(self.snapshot)
        del source.manifest['provenance']['environment']
        with self.assertRaisesRegex(OpenPineError,'requires mintick'):
            self.session.stream_driver(program,source,None,**self.inputs)

    def test_boundaries_and_price_row_capacity(self):
        with self.assertRaisesRegex(ValueError,'4096'):
            aggregate(((0.,4097.,1.,1.,0),),'1',1,70.,300.)
        result = aggregate(((-1.,0.5,-0.5,3.,1),(-1.,0.5,0.5,3.,0)),'0.5',2,100.,300.)
        totals, rows, poc, vah, val, first = result
        self.assertEqual((totals,poc,vah,val,first),((3.,3.,6.,0.),0,1,0,-1))
        self.assertEqual([(row[4],row[5]) for row in rows],[(-1.,0.),(0.,1.)])

    def test_unsupported_contexts_report_the_boundary(self):
        program = self.session.compile(INDICATOR)
        from packages.execution.realtime import ReplayEngine
        with self.assertRaisesRegex(ValueError,'historical run'):
            ReplayEngine(self.session,program,(),'',None)
        nested = '//@version=6\nindicator("Nested")\nf = request.security("TEST:FP","5",request.footprint(2).delta())\nplot(f)'
        with self.assertRaises(OpenPineError):
            self.session.compile(nested)


if __name__ == '__main__':
    unittest.main()
