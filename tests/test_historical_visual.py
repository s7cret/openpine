"""Early visual signatures and archived script data projection."""

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from packages.contracts import BarFrame, HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.legacy_projection import dataoffset_window
from packages.execution.session import Session
from packages.marketdata import read_bars
from packages.storage.objects import ObjectStore
from packages.storage.results import ResultSink, series_rows
from tests.test_dynamic_windows import rewrite


def source(v, body):
    return f'//@version={v}\nstudy("Early chart")\n{body}'


class HistoricalVisualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = read_bars(Path('conformance/visual-ohlc/bars.json'))

    def program(self, v, body):
        return import_program(export_program(self.session.compile(source(v, body))))

    def test_historical_candles_and_bars(self):
        for v in (1, 2):
            program = self.program(v, '''plotbar(open,low,high,close)
plotcandle(close=close,open=open,low=low,high=high,editable=false)
plotcandle(open,high,low,close,"A",#102030,#998877,false)
plotbar(open,high,low,close,"B",#123456,false)
plotcandle(open,high,low,close>30 ? close : na,wickcolor=na)''')
            a,b,c,d,e = self.session.execute(program, data=self.data).outputs
            self.assertEqual((a.title,b.title,c.title,d.title), ('PlotBar','PlotCandle','A','B'))
            self.assertEqual((a.bars[0].high,a.bars[0].low,a.bars[0].color), (12.,8.,'#000080FF'))
            self.assertEqual((b.bars[0].color,b.bars[0].wickcolor), ('#000080FF','#737375FF'))
            self.assertEqual((c.bars[0].color,c.bars[0].wickcolor), ('#102030FF','#998877FF'))
            self.assertEqual(d.bars[0].color, '#123456FF')
            self.assertFalse(any(o.editable for o in (b,c,d)))
            self.assertEqual(e.bars[:3], (None,)*3)
            self.assertIsNone(e.bars[3].wickcolor)

    def test_explicit_and_implicit_fill_colors(self):
        for v in (1,2):
            program = self.program(v, '''bgcolor(editable=false)
bgcolor(#224466,0,0,false)
a=plot(close)
b=plot(low)
fill(a,b,editable=false)
x=hline(1)
y=hline(2)
fill(x,y)
fill(a,b,color=#112233,title="C",transp=0)''')
            bg, override, a, b, band, x, y, h, custom = self.session.execute(program, data=self.data).outputs
            self.assertEqual(band.references, (a.output_id,b.output_id))
            self.assertEqual(h.references, (x.output_id,y.output_id))
            self.assertEqual((band.title,h.title,custom.title), ('Plots Background','Hlines Background','C'))
            for o in (bg,band,h):
                self.assertEqual(o.colors, ('#0000801A',)*4)
            self.assertEqual(override.colors, ('#224466FF',)*4)
            self.assertEqual(custom.colors, ('#112233FF',)*4)
            self.assertFalse(any(o.editable for o in (bg,override,band)))

    def test_late_parameters_and_input_editable_are_rejected(self):
        for v in (1,2):
            for body in ('plotcandle(open,high,low,close,bordercolor=#123456)',
                         'plotbar(open,high,low,close,wickcolor=#123456)',
                         'plotbar(open,high,low,close,editable=close>open)',
                         'plotcandle(open,high,low,close,editable=true,editable=true)',
                         'plot(close,dataoffset=-1)'):
                with self.subTest(v=v,body=body), self.assertRaises(OpenPineError):
                    self.session.compile(source(v, body))

    def test_old_ohlc_and_bgcolor_calls_remain_valid(self):
        for v in (1,2):
            program = self.program(v,'plotcandle(open,high,low,close)\nbgcolor()')
            contracts = self.session.catalog_for(v).contracts
            def migrate(node):
                if node.operation not in ('ohlc.plotcandle','markers.bgcolor'):
                    return node
                oid = node.overload_id.removesuffix('.august-2015').removesuffix('.june-2015')
                old = contracts[oid]
                args = [replace(arg,parameter_id=pid) for arg,pid in zip(node.arguments, old.parameter_ids)]
                for i in ([4,5] if node.operation=='ohlc.plotcandle' else [0]):
                    args[i] = replace(args[i],expression=replace(args[i].expression,value='' if i==4 else '#2196F3FF'))
                return replace(node,arguments=tuple(args),evaluation_order=tuple(range(len(args))),
                               overload_id=oid,symbol_id=old.symbol_id,
                               signature_sha256=old.signature_sha256,assertion_id=old.assertion_id)
            old = import_program(export_program(rewrite(program,migrate)))
            candle, bg = self.session.execute(old,data=self.data).outputs
            self.assertEqual(candle.title,'')
            self.assertEqual(candle.bars[0].wickcolor,'#2196F3FF')
            self.assertEqual(bg.colors,('#2196F31A',)*4)

    def test_rebuild_examples_and_window_equivalence(self):
        for values, shifts, expected in (
                ([1,2,3,4], [0,1,-.5,None], {}),
                ([10,20,30,40], [-1]*4, {2:40}),
                ([10,20,15,30], [-1]*4, {0:20,1:15,2:30}),
                ([10,20,30,40], [0,-1,-2,-1], {2:40}),
                ([10,20,30], [0,-1,-1.5], {1:30}),
                ([10,20,30], [-1,-1,-2], {0:20}),
                ([10,20,30,40], [0,0,-1,-3], {0:40})):
            rows = [(i,i,k,col[i]) for i in range(len(values)) for k,col in [('a',values),('b',shifts)]]
            project = lambda start,limit: dataoffset_window(rows,'a','b',len(values),start,limit)
            full = tuple(expected.get(i) for i in range(len(values)))
            self.assertEqual(project(0,5),full)
            self.assertEqual(project(0,2)+project(2,2),full)
            with self.assertRaises(ValueError):
                dataoffset_window(rows[2:], 'a','b',len(values))

    def test_projection_from_parquet_across_checkpoint(self):
        for v in (1,2):
            program = self.program(v,'plot(close)\nplot(-1)\nplotcandle(open,high,low,close,editable=false)')
            runtime = self.session.validate_program(program)
            frames = [BarFrame(self.data.context_id,i,b.time,b.close,b.open,b.high,b.low,b.volume)
                      for i,b in enumerate(self.data.bars)]
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                objects = ObjectStore(root/'objects')
                sink, tail = ResultSink(objects,root/'first'),ResultSink(objects,root/'second')
                try:
                    first = runtime.prepare(program,output_sink=sink)
                    for frame in frames[:2]:
                        first.step(frame)
                    state = loads(canonical(first.checkpoint()))
                    tail.restore(loads(canonical(sink.checkpoint(2))),2)
                    second = runtime.prepare(program,output_sink=tail)
                    second.restore(state)
                    for frame in frames[2:]:
                        second.step(frame)
                    summary = tail.finish({'observation_count':4})
                    target, offsets, candle = [o['output_id'] for o in summary['outputs']]
                    rows = series_rows(objects,summary)
                    self.assertEqual(dataoffset_window(rows,target,offsets,4,1,2),(None,40.))
                    bars = [d['bar'] for _,_,k,d in series_rows(objects,summary,presentation=True) if k==candle]
                    self.assertEqual([b['wickcolor'] for b in bars],['#737375FF']*4)
                finally:
                    tail.close()
                    sink.close()
