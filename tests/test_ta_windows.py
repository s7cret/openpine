"""Pinned signal and window binding, independent arithmetic and restored lifecycle."""

from dataclasses import replace
from itertools import batched
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, HistoricalBar, HistoricalData
from packages.contracts.context_ir import ir_nodes
from packages.contracts.contexts import ContextBinding, MarketContext
from packages.contracts.model import CallIR
from packages.contracts.realtime import MarketEvent
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.realtime import ReplayEngine
from packages.execution.session import Session
from packages.marketdata import data_identity, read_bars
from packages.marketdata.providers import make_snapshot
from tools.conformance import run_cases
from tools.semantic_matrix import catalog_calls
from tools.specification import ROOT
from tools.ta_window_contracts import result_type, source_rows
from tools.ta_window_fixtures import CASES, DIRECTORY, SETUP, VWMA, pine, witness
from test_realtime import Sink


class TAWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)

    def test_overloads_bind_named_and_positional_arguments_and_keep_types(self):
        for version,count in ((5,46),(6,39)):
            entries = source_rows(self.session.snapshot.references[version]['entries'])
            self.assertEqual(len(entries),count)
            catalog = catalog_calls(self.session.catalog_for(version))
            operations = {row['name']:{contract.operation for _,contract in catalog[row['name']] if contract}
                          for row in entries}
            admitted = set().union(*operations.values())
            for named in (False,True):
                for batch in batched(entries,24):
                    text = ''.join(witness(row,i,named=named)[0] for i,row in enumerate(batch))
                    program = self.session.compile(pine(version,text,SETUP))
                    saved = import_program(export_program(program))
                    self.session.validate_program(saved)
                    calls = [node for node in ir_nodes(saved.statements)
                             if isinstance(node,CallIR) and node.operation in admitted]
                    for row,node in zip(batch,calls,strict=True):
                        with self.subTest(version=version,entry=row['entry_id'],named=named):
                            self.assertIn(node.operation,operations[row['name']])
                            self.assertEqual(node.value_type,result_type(row))
                            explicit = sorted((argument for argument in node.arguments
                                               if argument.origin=='source'),key=lambda arg:arg.source_index)
                            self.assertEqual([arg.source_index for arg in explicit],list(range(len(row['parameters']))))
                            written = [parameter['name'] for parameter in row['parameters']]
                            if named:
                                written.reverse()
                            for argument,name in zip(explicit,written,strict=True):
                                self.assertIn(name,argument.parameter_id.split('.'))

    def test_series_lengths_keep_the_typed_dynamic_operation(self):
        operations = {
            'sma':'series.sma','wma':'window.wma','vwma':'swindow.vwma',
            'highest':'window.highest','lowest':'window.lowest',
            'highestbars':'swindow.highestbars','lowestbars':'swindow.lowestbars',
            'stdev':'window.stdev','variance':'window.variance',
        }
        for version in (5,6):
            for name,operation in operations.items():
                with self.subTest(version=version,name=name):
                    text = f'plot(ta.{name}(length=bar_index%3+1,source=close))\n'
                    program = self.session.compile(pine(version,text))
                    call, = (node for node in ir_nodes(program.statements)
                             if isinstance(node,CallIR) and node.operation==operation)
                    self.assertEqual(call.value_type.qualifier,'series')
                    self.session.validate_program(import_program(export_program(program)))

    def test_manual_series_and_rejections(self):
        outcome = run_cases(self.session,cases_path=CASES)
        self.assertEqual((outcome['executed_programs'],outcome['expected_rejections']),(12,4))

    def test_omitted_parameters_and_true_range_seed(self):
        pairs = (
            ('ta.change(close)','ta.change(length=1,source=close)'),
            ('ta.highest(2)','ta.highest(length=2,source=high)'),
            ('ta.lowest(2)','ta.lowest(length=2,source=low)'),
            ('ta.stdev(close,2)','ta.stdev(biased=true,length=2,source=close)'),
            ('ta.variance(close,2)','ta.variance(biased=true,length=2,source=close)'),
        )
        data = read_bars(ROOT/DIRECTORY/'bars.json')
        for version in (5,6):
            body = ''.join(f'plot({expression})\n' for pair in pairs for expression in pair)
            body += 'plot(ta.tr(handle_na=true))\nplot(ta.tr(handle_na=false))\n'
            _,result = self.session.run(pine(version,body),data=data)
            for left,right in batched(result.outputs[:-2],2):
                self.assertEqual(left.values,right.values)
            self.assertEqual(result.outputs[-2].values,(2.,3.,3.,3.))
            self.assertEqual(result.outputs[-1].values,(None,3.,3.,3.))

    def test_sparse_vwma_restores_both_sample_windows(self):
        data = read_bars(ROOT/DIRECTORY/'vwma-bars.json')
        for version in (5,6):
            program = self.session.compile(pine(version,VWMA))
            expected = self.session.execute(program,data=data)
            runtime = self.session.validate_program(program)
            for cut in (1,2,3):
                first = HistoricalDriver(runtime.prepare(program),MemorySource(data))
                marks = []
                self.assertFalse(first.run(pause_after=cut,checkpoint=lambda current:
                    marks.append(loads(canonical(current.checkpoint())))))
                windows = [row['value'] for row in marks[0]['states'] if row['kind']=='vwma.modern']
                self.assertEqual(len(windows),2)
                self.assertTrue(all(row['weighted']['count']==cut-int(cut>=2) and
                    row['volume']['count']==cut for row in windows))
                resumed = HistoricalDriver(runtime.prepare(program),MemorySource(data))
                resumed.restore(marks[0])
                self.assertTrue(resumed.run())
                self.assertEqual(resumed.finish(data_identity(data)),expected)

    def test_requested_sparse_vwma_uses_its_context_volumes(self):
        market = read_bars(ROOT/DIRECTORY/'vwma-bars.json')
        primary = MarketContext('primary','TEST:VWMA','1','uploaded-file.1')
        higher = MarketContext('higher','TEST:VWMA','2','uploaded-file.1')
        higher_bars = tuple(replace(bar,time=bar.time*2) for bar in market.bars)
        data = HistoricalData(primary.context_id,primary.symbol,primary.timeframe,
            tuple(HistoricalBar(i*60000,1.,1.,1.,1.,1.) for i in range(8)),
            schema_version=market.schema_version)
        requested = replace(market,context_id=higher.context_id,timeframe=higher.timeframe,bars=higher_bars)
        snapshot = make_snapshot(requested,{'provider':higher.source,'gap_policy':'preserve'})
        body = ('s = bar_index==1 ? na : close\n'
                'plot(request.security("TEST:VWMA","2",ta.vwma(s,2)))\n'
                'plot(request.security("TEST:VWMA","2",ta.sma(s*volume,2)/ta.sma(volume,2)))\n')
        for version in (5,6):
            program = self.session.compile(pine(version,body))
            result = self.session.execute(program,data=data,primary_context=primary,
                context_sources=((ContextBinding(higher,snapshot.sha256),MemorySource(requested)),))
            self.assertEqual(result.outputs[0].values,result.outputs[1].values)
            self.assertIn(30/101,result.outputs[0].values)

    def test_preview_and_replay_restart_preserve_confirmed_samples(self):
        data = read_bars(ROOT/DIRECTORY/'vwma-bars.json')
        context = MarketContext(data.context_id,data.symbol,data.timeframe,'recorded.1')
        events = []
        for bar in data.bars:
            events.extend((
                MarketEvent(len(events),context.context_id,'open',bar.time,bar.time,0,
                            bar.open,bar.high,bar.low,bar.close,0.),
                MarketEvent(len(events)+1,context.context_id,'close',bar.time,bar.time+60000,1,
                            bar.open,bar.high,bar.low,bar.close,bar.volume),
            ))
        program = self.session.compile(pine(6,VWMA))

        def fresh():
            sink = Sink()
            return ReplayEngine(self.session,program,(context,),context.context_id,sink),sink

        continuous,expected = fresh()
        for event in events:
            before = canonical(continuous.evaluation.checkpoint()) if continuous.evaluation.count else None
            continuous.apply(event)
            if before is not None and event.kind!='close':
                self.assertEqual(canonical(continuous.evaluation.checkpoint()),before)
        for cut in (3,4):
            first,prefix = fresh()
            for event in events[:cut]:
                first.apply(event)
            resumed,tail = fresh()
            resumed.restore(loads(canonical(first.checkpoint())))
            for event in events[cut:]:
                resumed.apply(event)
            self.assertEqual(prefix.rows+tail.rows,expected.rows)


if __name__=='__main__':
    unittest.main()
