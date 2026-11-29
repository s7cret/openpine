"""Verify pinned imports, archive provenance, clock boundaries and checkpoint recovery."""

import unittest
from copy import deepcopy

from apps.openpine.launches import requirements_for
from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.legacy_data import quandl_symbol, seed_symbol
from packages.contracts.wire import canonical, loads, read_json
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from packages.marketdata import data_identity
from packages.marketdata.providers import input_snapshot
from tools.conformance import context_inputs, market_source, run_cases
from tools.library_archive_fixtures import CASES, DIRECTORY, bundle, library_sources
from tools.specification import ROOT


class LibraryArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.path = ROOT/DIRECTORY
        cls.chart = input_snapshot(read_json(cls.path/'chart.json'))
        cls.inputs = context_inputs(cls.path/'contexts.json',market_inputs=True)
        cls.script = (cls.path/'archive-v6.pine').read_text('utf-8')

    def test_manual_expectations_for_all_supported_versions(self):
        report = run_cases(self.session,cases_path=CASES)
        self.assertEqual((report['executed_programs'],report['expected_rejections']),(3,3))

    def test_reordering_pins_preserves_ir_and_changed_source_changes_identity(self):
        dependencies = library_sources(6)
        original = self.session.compile(self.script,libraries=dependencies)
        dependencies['libraries'].reverse()
        self.assertEqual(original,self.session.compile(self.script,libraries=dependencies))
        changed = bundle([(row['path'],row['source']+'\n// changed') for row in dependencies['libraries']])
        variant = self.session.compile(self.script,libraries=changed)
        self.assertEqual(original.identity.source_sha256,variant.identity.source_sha256)
        self.assertNotEqual(export_program(original)['program_sha256'],export_program(variant)['program_sha256'])
        dependencies['libraries'][0]['source'] += '// invalid digest'
        with self.assertRaises(OpenPineError) as error:
            self.session.compile(self.script,libraries=dependencies)
        self.assertEqual(error.exception.diagnostic.code,'LIBRARY_BUNDLE')

    def test_nested_missing_dependency_cycle_version_and_scope_are_diagnostic(self):
        source = '//@version=6\nindicator("Consumer")\nimport demo/A/1 as a\nfloat secret = 7\nplot(a.foo(close))'
        module = '//@version=6\nlibrary("A")\nexport foo(float x) => x'
        cycle = [
            ('demo/A/1',module.replace('export','import demo/B/1\nexport')),
            ('demo/B/1','//@version=6\nlibrary("B")\nimport demo/A/1\nexport foo(float x) => x'),
        ]
        for supplied,code in (
            (cycle,'LIBRARY_CYCLE'),
            (cycle[:1],'LIBRARY_MISSING'),
            ([('demo/A/1',module.replace('version=6','version=5'))],'LIBRARY_VERSION'),
            ([('demo/A/1',module.replace('=> x','=> secret'))],'UNDEFINED_VARIABLE'),
        ):
            with self.subTest(code=code), self.assertRaises(OpenPineError) as error:
                self.session.compile(source,libraries=bundle(supplied))
            self.assertEqual(error.exception.diagnostic.code,code)

    def test_artifact_routes_and_checkpoint_restore_preserve_both_call_sites(self):
        program = import_program(export_program(self.session.compile(self.script,libraries=library_sources(6))))
        self.assertEqual([row.path for row in program.identity.libraries],['demo/Counter/1','demo/Tools/2'])
        requirements = requirements_for(program,'archive',primary_context=self.inputs['primary_context'])
        routes = {row['symbol']:row['requests'][0]['kind'] for row in requirements['contexts']}
        self.assertEqual(routes,{seed_symbol('seed_demo','FEED'):'pine_seed',quandl_symbol('ARCHIVE/TEST',1):'quandl_archive'})

        def driver():
            return self.session.stream_driver(program,market_source(self.chart),None,**self.inputs)

        complete = driver()
        complete.run()
        result = complete.finish(data_identity(self.chart.data))
        checkpoints = []
        driver().run(pause_after=2,checkpoint=lambda state:checkpoints.append(loads(canonical(state.checkpoint()))))
        resumed = driver()
        resumed.restore(checkpoints[0])
        resumed.run()
        self.assertEqual(resumed.finish(data_identity(self.chart.data)),result)

    def test_archive_metadata_cannot_alias_ordinary_candles_or_change_columns(self):
        table = read_json(self.path/'quandl.json')
        first = input_snapshot(table)
        table['index'] = 0
        second = input_snapshot(table)
        self.assertEqual(loads(first.provenance)['legacy_data']['source_sha256'],
                         loads(second.provenance)['legacy_data']['source_sha256'])
        self.assertNotEqual(first.sha256,second.sha256)
        table['columns'] = ['Value','Value']
        with self.assertRaisesRegex(OpenPineError,'column names'):
            input_snapshot(table)
        seed = read_json(self.path/'seed.json')
        seed['rows'][0]['time'] += 1
        with self.assertRaisesRegex(OpenPineError,'UTC midnight'):
            input_snapshot(seed)
        regular = deepcopy(read_json(self.path/'chart.json'))
        regular['symbol'] = seed_symbol('seed_demo','FEED')
        with self.assertRaisesRegex(OpenPineError,'pinned daily snapshot'):
            input_snapshot(regular)

    def test_unknown_feed_requires_frozen_negative_evidence_and_opt_in(self):
        script = '//@version=6\nindicator("Missing")\nplot(request.seed("seed_demo","ABSENT",close,ignore_invalid_symbol=true))'
        program = self.session.compile(script)
        with self.assertRaisesRegex(OpenPineError,'No pinned context'):
            self.session.stream_driver(program,market_source(self.chart),None,primary_context=self.inputs['primary_context'])
        chart = input_snapshot({'schema_version':'openpine.market-input.3','data':read_json(self.path/'chart.json'),
            'symbol_catalog':{'schema_version':'openpine.symbol-catalog.1','source':'frozen test archive',
                              'unknown_symbols':[seed_symbol('seed_demo','ABSENT')]}})
        driver = self.session.stream_driver(program,market_source(chart),None,primary_context=self.inputs['primary_context'])
        driver.run()
        self.assertEqual(driver.finish(data_identity(chart.data)).outputs[0].values,(None,)*5)
        required = self.session.compile(script.replace('symbol=true','symbol=false'))
        with self.assertRaisesRegex(OpenPineError,'No pinned context'):
            self.session.stream_driver(required,market_source(chart),None,primary_context=self.inputs['primary_context'])


if __name__ == '__main__':
    unittest.main()
