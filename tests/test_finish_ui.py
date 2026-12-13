"""Explicit saved-IR and execution witnesses for the remaining presentation and calendar rows."""
from hashlib import sha256
import unittest

from packages.contracts import HistoricalBar, HistoricalData, HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.linked_inputs import PlotSource, SymbolSelection
from packages.execution.session import Session
from packages.marketdata import data_identity, read_bars
from tools.conformance import context_inputs
from tools.specification import ROOT
from tools.ta_window_fixtures import pine


class FinishUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.bars = read_bars(ROOT/'conformance/ta-windows/bars.json')

    def saved(self, version, body, *, flags='', libraries=None):
        text = pine(version, body)
        if flags:
            text = text.replace(')', ',' + flags + ')', 1)
        program = self.session.compile(text, libraries=libraries)
        loaded = import_program(export_program(program))
        self.assertEqual(program, loaded)
        return loaded

    def execute(self, version, body, **kwargs):
        return self.session.execute(self.saved(version, body, **kwargs), data=self.bars)

    def test_external_plot_generic_and_typed_source(self):
        producer = self.execute(6, 'plot(close*2,title="Doubled")')
        source = PlotSource(producer, 'Doubled')
        for v in range(1,7):
            with self.subTest(version=v):
                program = self.saved(v, 'src=input(close)\nplot(src)\nplot(input(1))')
                linked = self.session.execute(program, data=self.bars, inputs={'src':source})
                self.assertEqual([o.values for o in linked.outputs], [(4,8,12,16),(1,)*4])
                plain = self.session.execute(program, data=self.bars)
                self.assertEqual(plain.outputs[0].values, (2,4,6,8))
                if v>=5:
                    typed = self.saved(v, 'src=input.source(close)\nplot(src[1])')
                    actual = self.session.execute(typed, data=self.bars, inputs={'src':source})
                    self.assertEqual(actual.outputs[0].values, (None,4,8,12))
                    for invalid in (PlotSource(producer,'unknown'), '@plot:'+'0'*64):
                        with self.assertRaises(OpenPineError):
                            self.session.execute(typed, data=self.bars, inputs={'src': invalid})
                    with self.assertRaises(OpenPineError):
                        self.session.execute(typed, data=read_bars(ROOT/'examples/contexts/bars.json'),
                                             inputs={'src':source})

    def test_linked_source_integral_identity_and_shape_filter(self):
        shape = self.execute(6, 'plotshape(true,title="signal")')
        with self.assertRaises(OpenPineError):
            PlotSource(shape, 'signal').resolve(data_identity(self.bars))
        exact = self.execute(6, 'plot(9007199254740992,title="A")\nplot(9007199254740993,title="B")')
        self.assertNotEqual(exact.outputs[0].values, exact.outputs[1].values)
        from dataclasses import replace
        changed = replace(exact,outputs=(replace(exact.outputs[0],values=exact.outputs[1].values),))
        tokens = [PlotSource(result, 'A').resolve(data_identity(self.bars))[0] for result in (exact,changed)]
        self.assertNotEqual(*tokens)

    def test_symbol_selection(self):
        spread = 'NASDAQ:AAPL-NASDAQ:MSFT'
        catalog = ('NASDAQ:AAPL','NASDAQ:MSFT',spread)
        for v in (5,6):
            program = self.saved(v, f'ticker=input.symbol("AAPL")\nplot(ticker=="NASDAQ:AAPL"?1:ticker=="{spread}"?2:0)')
            for name,expected in [('AAPL',1),('NASDAQ:AAPL',1),(spread,2)]:
                result = self.session.execute(program,data=self.bars,
                                              inputs={'ticker': SymbolSelection(name,catalog)})
                self.assertEqual(result.outputs[0].values,(expected,)*4)
            for name in ('UNKNOWN','AAPL'):
                with self.assertRaises(OpenPineError):
                    self.session.execute(program, data=self.bars,
                                         inputs={'ticker':SymbolSelection(name, (*catalog,'LSE:AAPL'))})

    def test_import_type_factory_and_methods(self):
        for v in (5,6):
            library = f'''//@version={v}
library("Prices")
export type Tick
    float value
export method inc(Tick x) => x.value + 1
export create(float v) => Tick.new(v)
'''
            payload = dict(schema_version='openpine.library-bundle.1',
                           libraries=[dict(source=library,path='demo/Prices/1',
                                           sha256=sha256(library.encode()).hexdigest())])
            with self.subTest(version=v):
                result = self.execute(v, '''import demo/Prices/1 as l
l.Tick x=l.Tick.new(close)
y=l.create(high)
plot(x.value)
plot(y.inc())
plot(l.inc(x))''', libraries=payload)
                self.assertEqual([o.values for o in result.outputs],[(2,4,6,8),(4,6,8,10),(3,5,7,9)])
                with self.assertRaises(OpenPineError):
                    self.saved(v, 'import demo/Prices/1 as l\nplot(l.Hidden.new(close))',libraries=payload)

    def test_period_changes_the_calculation_clock(self):
        directory = ROOT/'examples/contexts'
        data = read_bars(directory/'bars.json')
        for v in (4,5,6):
            with self.subTest(version=v):
                field, sma = ('resolution','sma') if v==4 else ('timeframe','ta.sma')
                flags = field + '="60",' + field + '_gaps=' + ('true' if v==4 else 'false')
                program = self.saved(v, f'plot({sma}(close,2))', flags=flags)
                result = self.session.execute(program,data=data,**context_inputs(directory/'inputs.json'))
                expected = [None]*48
                for index,value in ((23,15),(35,25),(47,35)):
                    stop = index+1 if v==4 else min(48,index+12)
                    expected[index:stop] = [value]*(stop-index)
                self.assertEqual(result.outputs[0].values,tuple(expected))
                with self.assertRaises(OpenPineError):
                    self.saved(v, 'a=line.new(0,0,1,1)\nplot(close)', flags=flags)
                if v>=5:
                    self.assertEqual(self.execute(v,'plot(close)',flags='calc_bars_count=2').outputs[0].values,
                                     (None,None,6,8))

    def test_merge_clear_and_overlap(self):
        script = '''var t=table.new(position.top_left,3,2)
if bar_index==0
    table.cell(t,0,0,"anchor")
    table.cell(t,1,1,"hidden")
    table.cell(t,2,1,"outside")
    table.merge_cells(t,0,0,1,1)
table.clear(t,1,1)'''
        for v in (5,6):
            grid, = self.execute(v, script).tables
            self.assertEqual([c.text for c in grid.cells],['anchor','outside'])
            self.assertEqual(len(grid.merges),1)
            cleared, = self.execute(v, script+'\ntable.clear(t,0,0,1,1)').tables
            self.assertEqual([c.text for c in cleared.cells],['outside'])
            self.assertEqual(grid.merges,cleared.merges)
            with self.assertRaises(OpenPineError) as err:
                self.execute(v, script+'\ntable.merge_cells(t,1,1,1,1)')
            self.assertEqual(err.exception.diagnostic.code,'TABLE_MERGE_OVERLAP')

    def test_linefill_reversed_pair_replacement_and_removal(self):
        for v in (5,6):
            flags = ',force_overlay=true' if v==6 else ''
            script = f'''var a=line.new(0,0,1,1,extend=extend.right{flags})
var b=line.new(0,1,1,2,extend=extend.right)
linefill.new(a,b,#AABBCC)
linefill.new(b,a,#221100)
line.set_y2(a,close)'''
            result = self.execute(v,script)
            self.assertEqual([f.color for f in result.linefills],['#221100FF'])
            self.assertEqual(result.lines[0].y2,8)
            ended = self.execute(v,script+'\nif bar_index==3\n    line.delete(a)')
            self.assertFalse(ended.linefills)

    def test_legacy_layers_explicit_color(self):
        for v in (1,2):
            color = '#ABCDEF' if v==1 else 'color(#ABCDEF,0)'
            result = self.execute(v, f'''bgcolor({color},0)
a=plot(close)
b=plot(high)
fill(a,b,#ABCDEF,0)
plotbar(open,high,low,close)
plotcandle(open,high,low,close)''')
            bg, a, b, fill, bar, candle = result.outputs
            self.assertEqual(bg.colors,('#ABCDEFFF',)*4)
            self.assertEqual(fill.references,(a.output_id,b.output_id))
            self.assertEqual(fill.colors,bg.colors)
            self.assertEqual([bar.bars[-1].close,candle.bars[-1].high],[8,9])

    def test_iso_week_boundary(self):
        data = HistoricalData('week', 'TEST:ABC', '1', tuple(HistoricalBar(t,1.) for t in
                              (1546214400000,1609459200000,1609718400000)))
        for v in range(1,7):
            body = 'plot(weekofyear(time))'
            if v>=4:
                body += '\nplot(weekofyear(time,"America/New_York"))'
            result = self.session.execute(self.saved(v, body), data=data)
            self.assertEqual(result.outputs[0].values,(1,53,1))
            if v>=4:
                self.assertEqual(result.outputs[1].values,(52,53,53))

    def test_signed_numeric_and_text_clock(self):
        for v in range(2,7):
            with self.subTest(version=v):
                self.assertEqual(self.execute(v,'plot(timestamp(1969,12,31,23,59))').outputs[0].values,(-60000,)*4)
                if v>=4:
                    forms = ['1970001','1970-W01-4','19700101T010000+0100',
                             'Thu, 01 Jan 1970 01:00:00 +0100 (CET)']
                    result = self.execute(v,'\n'.join(f'plot(timestamp("{literal}"))' for literal in forms))
                    self.assertEqual([o.values for o in result.outputs],[(0,)*4]*len(forms))
                    for bad in ('1970-366','1970-W54-1','19700101T250100Z'):
                        with self.assertRaises(OpenPineError):
                            self.execute(v,f'plot(timestamp("{bad}"))')
                if v>=5:
                    result = self.execute(v, '''plot(timestamp("America/New_York",2024,3,10,2,30))
plot(timestamp("America/New_York",2024,11,3,1,30,bar_index))
plot(timestamp("UTC",1970,2,0,0,0))''')
                    self.assertEqual([o.values for o in result.outputs],[(1710055800000,)*4,
                        (1730611800000,1730611801000,1730611802000,1730611803000),(2592000000,)*4])
                if v==6:
                    result = self.execute(v,'plot(timestamp(bar_index==0?"1970-W01-4":"1970002"))')
                    self.assertEqual(result.outputs[0].values,(0,86400000,86400000,86400000))

    def test_observed_alternatives_survive_resume(self):
        body = 'choice=bar_index<2?"1":"2"\n'
        body += '\n'.join(f'plot({name}(choice,{args}timeframe_bars_back=1))'
                           for args in ('','session="24x7",timezone="UTC",')
                           for name in ('time','time_close'))
        program = self.saved(6,body)
        runtime = self.session.validate_program(program)

        def driver():
            return HistoricalDriver(runtime.prepare(program),MemorySource(self.bars))

        stored = []
        driver().run(pause_after=2,checkpoint=lambda e: stored.append(loads(canonical(e.checkpoint()))))
        resumed = driver()
        resumed.restore(stored[0])
        resumed.run()
        result = resumed.finish(data_identity(self.bars))
        self.assertEqual(result,self.session.execute(program,data=self.bars))
        self.assertEqual([o.values for o in result.outputs],[(None,0,0,0),(None,60000,120000,120000)]*2)
