"""Saved-IR witnesses for the 87 UI and 57 calendar signatures of 9a63efca."""
from collections import Counter
import unittest

from packages.contracts import HistoricalBar, HistoricalData, HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.context_ir import ir_nodes
from packages.contracts.history_storage import plan
from packages.contracts.model import CallIR
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.session import Session
from packages.marketdata import data_identity, read_bars
from tests.test_batch_calendar import example, THURSDAY, FRIDAY
from tools.all_batch import family
from tools.library_archive_fixtures import library_sources
from tools.specification import ROOT
from tools.ta_window_fixtures import pine


class AllUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.bars = read_bars(ROOT/'conformance/ta-windows/bars.json')

    def rows(self, v, group):
        return [r for r in self.session.snapshot.references[v]['entries'] if family(v, r) == group]

    def saved(self, version, body, *, options='', libraries=None):
        source = pine(version, body)
        if options:
            source = source.replace(')', ','+options+')', 1)
        program = self.session.compile(source, libraries=libraries)
        loaded = import_program(export_program(program))
        self.assertEqual(program, loaded)
        return loaded

    def execute(self, version, body, **kwargs):
        return self.session.execute(self.saved(version, body, **kwargs), data=self.bars)

    def test_calendar_rows(self):
        data = HistoricalData('leap', 'TEST:ABC', '1',
                              (HistoricalBar(THURSDAY, 1.), HistoricalBar(FRIDAY, 2.)))
        count = 0
        for v in range(1,7):
            rows = self.rows(v,'time')
            count += len(rows)
            samples = [example(v,r,v >= 3) for r in rows]
            with self.subTest(version=v):
                program = self.saved(v, '\n'.join(f'plot({expr})' for expr,_ in samples))
                outputs = self.session.execute(program, data=data).outputs
                self.assertEqual([o.values for o in outputs], [expected for _,expected in samples])
        self.assertEqual(count,57)

    def test_ui_inventory(self):
        # The six groups below have an executable example per overload.
        count = 0
        for v in range(1,7):
            names = ['input','study' if v<5 else 'indicator']
            if v <= 3:
                names += ['plot','plotarrow','plotchar','plotshape']
            if v <= 2:
                names += ['fill','bgcolor','barcolor','plotbar','plotcandle']
            if v <= 4:
                names += ['hline']
            if v == 2:
                names += ['color']
            if v >= 4:
                names += ['max_bars_back','line.get_price','label.new','table.new','table.delete','color.from_gradient']
            if v in (4,5):
                names += ['color.new','color.rgb'] * (1 if v==4 else 4)
            if v >= 5:
                names += ['label.new','polyline.new','linefill.new','table.merge_cells','table.clear','library',
                          'input.symbol','input.timeframe','input.session','input.source']
            self.assertEqual(Counter(names), Counter(r['name'] for r in self.rows(v,'ui')))
            count += len(names)
        self.assertEqual(count,87)

    def test_declaration_input_and_history(self):
        for v in range(1,7):
            with self.subTest(version=v):
                body = ['src=input(hl2)']
                if v>=4:
                    body += ['max_bars_back(close,2)']
                body += ['plot(src)','plot(close[2])','plot(high[1])']
                program = self.saved(v,'\n'.join(body), options='max_bars_back=3,precision=2')
                capacities = {h['series_id']:h['retention'] for h in plan(program,None)['histories']}
                self.assertEqual(capacities['reference:high'], 3)
                self.assertEqual(capacities['reference:close'], 2 if v>=4 else 3)
                result = self.session.execute(program,data=self.bars,inputs={'src':'high'})
                self.assertEqual([o.values for o in result.outputs],[(3,5,7,9),(None,None,2,4),(None,3,5,7)])
                with self.assertRaises(OpenPineError) as err:
                    self.execute(v,'plot(close[3])',options='max_bars_back=2')
                self.assertEqual(err.exception.diagnostic.code, 'HISTORY_RESERVE_SIZE')

    def test_legacy_price_scale_link(self):
        for v in (3,4):
            result = self.execute(v,'plot(close)',options='linktoseries=true,overlay=true,max_bars_back=4')
            self.assertEqual((result.declaration.overlay,result.declaration.chart_scale),(True,'none'))
            for flags in ('linktoseries=true', 'linktoseries=true,overlay=true,scale=scale.left'):
                with self.assertRaises(OpenPineError):
                    self.saved(v,'plot(close)',options=flags)

    def test_inputs_and_imports(self):
        windows = ','.join(f'{h:02d}00-{h:02d}30' for h in range(10))
        for v in (5,6):
            with self.subTest(version=v):
                result = self.execute(v, f'''src=input.source(hlc3)
ticker=input.symbol("AAPL")
p=input.timeframe("45S")
hours=input.session("{windows}")
plot(src)
plot(ticker=="AAPL" and p=="45S" and hours=="{windows}"?1:0)''')
                self.assertEqual([o.values for o in result.outputs],[(2,4,6,8),(1,)*4])
                library = self.execute(v,'import demo/Counter/1 as ctr\nplot(ctr.add(-close))',
                                       libraries=library_sources(v))
                self.assertEqual(library.outputs[0].values,(2,6,12,20))

    def test_reference_and_input_history(self):
        result = self.execute(5, 'n=input.int(7)\nmax_bars_back(n,2)\nplot(n[2])')
        self.assertEqual(result.outputs[0].values,(None,None,7,7))
        result = self.execute(6, '''type B
    float price
a=array.from(close)
m=matrix.new<float>(1,1,close)
d=map.new<string,float>()
map.put(d,"x",close)
b=B.new(close)
max_bars_back(a,2)
max_bars_back(m,2)
max_bars_back(d,2)
max_bars_back(b,2)
old=b[1]
plot(na(a[1])?0:array.get(a[1],0))
plot(na(m[1])?0:matrix.get(m[1],0,0))
plot(na(d[1])?0:map.get(d[1],"x"))
plot(na(old)?0:old.price)''')
        self.assertEqual([o.values for o in result.outputs],[(0,2,4,6)]*4)

    def test_legacy_layers(self):
        for v in (1,2,3,4):
            with self.subTest(version=v):
                styles = ['solid','dotted','dashed']
                body = ['hline(7,"level",#ABCDEF,'+('hline.style_' if v==4 else '')+s+')' for s in styles]
                if v<=2:
                    body += ['barcolor(#ABCDEF)','bgcolor(#ABCDEF)','bgcolor()',
                             'plotbar(open,high,low,close)','plotcandle(open,high,low,close)',
                             'a=plot(close)','b=plot(high)','fill(a,b)','fill(a,b,#123456,50.5)',
                             'plotarrow(close)','plotshape(true)','plotchar(true)']
                elif v==3:
                    body += ['plot(close,linewidth=100)','plotarrow(close,maxheight=1500)',
                             'plotshape(true,offset=10001)','plotchar(true,offset=-10001)']
                outputs = self.execute(v,'\n'.join(body)).outputs
                self.assertEqual([o.style for o in outputs[:3]],styles)
                if v<=2:
                    default_area = '#0000801A' if v == 1 else '#2196F31A'
                    self.assertEqual([o.colors[0] for o in outputs[3:6]],['#ABCDEFFF','#ABCDEF1A',default_area])
                    self.assertEqual([o.bars[1].close for o in outputs[6:8]],[4,4])
                    self.assertEqual([o.colors[0] for o in outputs[10:12]],[default_area,'#1234567E'])
                if v<=3:
                    self.assertEqual([o.values for o in outputs[-3:]],[(2,4,6,8),(1,)*4,(1,)*4])

    def test_legacy_marker_handles(self):
        for v in (1,2):
            result = self.execute(v, '''x=plotshape(true)
y=plotarrow(close)
z=plotchar(true)
other=x
fill(other,y,#ABCDEF)
fill(y,z,#FEDCBA)''')
            a,b,c,left,right = result.outputs
            self.assertEqual(left.references,(a.output_id,b.output_id))
            self.assertEqual(right.references,(b.output_id,c.output_id))
            self.assertEqual(b.values,(2,4,6,8))
        with self.assertRaises(OpenPineError):
            self.execute(3,'x=plotshape(true)')

    def test_gradients_and_qualifiers(self):
        self.assertEqual(self.execute(2,'plot(close,"c",color(#140203,20))').outputs[0].colors,('#140203CC',)*4)
        for v in range(4,7):
            with self.subTest(version=v):
                rows = [r for r in self.rows(v,'ui') if r['name'] in ('color.new','color.rgb')]
                body = ['q=input.int(100)','s=syminfo.tickerid=="TEST:TA"?100:10'] if v==5 else []
                for r in rows:
                    qual = r['result_type_spellings'][0].split()[0] if v==5 else 'const'
                    alpha = {'const':'100','input':'q','simple':'s','series':'close+92'}[qual]
                    args = ('#FF0000,' if r['name']=='color.new' else '255,0,0,')+alpha
                    body.append('plot(close,color='+r['name']+'('+args+'))')
                body += ['plot(close,color=color.from_gradient(close,8,4,#FFFFFF,#000000))']
                program = self.saved(v,'\n'.join(body))
                outputs = self.session.execute(program,data=self.bars).outputs
                self.assertEqual([o.colors[-1] for o in outputs[:-1]],['#FF000000']*len(rows))
                self.assertEqual(outputs[-1].colors,('#000000FF','#000000FF','#808080FF','#FFFFFFFF'))
                if v==5:
                    actual = [n.value_type.qualifier for n in ir_nodes(program.statements)
                              if isinstance(n,CallIR) and n.operation in ('colors.new','colors.rgb')]
                    self.assertEqual(actual,[r['result_type_spellings'][0].split()[0] for r in rows])

    def test_geometry_and_lifecycle(self):
        for v in range(4,7):
            body = '''loc=bar_index==1?yloc.abovebar:yloc.belowbar
label.new(bar_index,close,yloc=loc)
var guide=line.new(0,0,1,2)
plot(line.get_price(guide,bar_index))
var grid=table.new(position.top_left,32,32)
table.cell(grid,31,31,"last")
temp=table.new(position.top_right,1,1)
alias=temp
table.delete(temp)
table.delete(alias)
'''
            if v>=5:
                body += '''a=chart.point.from_index(0,100)
b=chart.point.from_index(1,110)
label.new(a,"point",yloc=loc)
var other=line.new(0,1,1,2)
linefill.new(guide,other,#123456)
linefill.new(other,guide,#654321)
polyline.new(array.from(a,b),curved=bar_index==1)
if bar_index==0
    table.cell(grid,0,0,"old")
    table.merge_cells(grid,0,0,1,1)
table.clear(grid,0,0,1,1)'''
            with self.subTest(version=v):
                result = self.execute(v,body)
                self.assertEqual(result.outputs[0].values,(0,2,4,6))
                self.assertEqual([o.yloc for o in result.labels],
                    [loc for loc in ('belowbar','abovebar','belowbar','belowbar') for _ in range(1 if v==4 else 2)])
                self.assertTrue(all(o.color=='#2196F3FF' for o in result.labels))
                grid, = result.tables
                self.assertEqual([c.text for c in grid.cells],['last'])
                if v>=5:
                    self.assertEqual(len(grid.merges),1)
                    self.assertEqual([o.color for o in result.linefills],['#654321FF'])
                    self.assertEqual([getattr(o,'curved',False) for o in result.polylines],[False,True,False,False])
        result = self.execute(6,'var p=polyline.new(array.new<chart.point>(10000,chart.point.now()))')
        self.assertEqual(len(result.polylines[0].vertices),10000)

    def test_signed_and_text_dates_and_rounding(self):
        for v in range(1,4):
            expr = 'time-time-1' if v==1 else 'timestamp(1969,12,31,23,59)'
            self.assertEqual(self.execute(v,f'plot(year({expr}))').outputs[0].values,(1969,)*4)
        for v in (4,5,6):
            result = self.execute(v,'plot(timestamp("Thu, 01 Jan 1970 01:00 EST"))')
            self.assertEqual(result.outputs[0].values,(21600000,)*4)
            with self.assertRaises(OpenPineError):
                self.execute(v,'plot(timestamp("Tue, 01 Jan 1970 01:00 EST"))')
        for v in (5,6):
            body = '\n'.join(f'plot(timeframe.from_seconds({n})=="{expected}"?1:0)'
                for n,expected in [(0,'1S'),(604799,'7D'),(604800,'1W'),(31622401,'12M')])
            self.assertEqual([o.values for o in self.execute(v,body).outputs],[(1,)*4]*4)

    def test_schedule_break_holiday_short_close_overnight_and_recovery(self):
        hour = 3600000
        data = HistoricalData('sched','TEST:ABC','60',
            tuple(HistoricalBar(i*hour,1.) for i in (9,10,13,14,57,58,68,72,73)))
        expr = ['time("1D")','time_close("1D")','time_close("90")','time("",bars_back=-1)',
                'time("1D",timeframe_bars_back=-1)','time("1D",timeframe_bars_back=1)',
                'time_tradingday','session.isfirstbar?1:0','session.islastbar?1:0','timeframe.change("D")?1:0']
        program = self.saved(6,'\n'.join('plot('+x+')' for x in expr))
        runtime = self.session.validate_program(program)

        def driver(stop=74):
            src = MemorySource(data)
            src.manifest = {'provenance':{'market_schedule':dict(
                schema_version='openpine.market-schedule.1', start_ms=0, end_ms=8*24*hour,
                open_intervals=[[a*hour,b*hour] for a,b in ((9,11),(13,15),(57,59),(68,stop))])}}
            return HistoricalDriver(runtime.prepare(program),src)

        checkpoints = []
        driver().run(pause_after=5,checkpoint=lambda e:checkpoints.append(e.checkpoint()))
        checkpoint = loads(canonical(checkpoints[0]))
        with self.assertRaises(ValueError):
            driver(75).restore(checkpoint)
        resumed = driver()
        resumed.restore(checkpoint)
        resumed.run()
        direct = driver()
        direct.run()
        result = resumed.finish(data_identity(data))
        self.assertEqual(result,direct.finish(data_identity(data)))
        vectors = [(9,9,9,9,57,57,68,68,68),(15,15,15,15,59,59,74,74,74),
                   (10.5,10.5,14.5,14.5,58.5,58.5,69.5,72.5,74),
                   (10,13,14,57,58,68,69,73,None),
                   (57,57,57,57,68,68,None,None,None),
                   (None,None,None,None,9,9,57,57,57),
                   (0,0,0,0,48,48,72,72,72)]
        expected = [tuple(None if t is None else int(hour*t) for t in row) for row in vectors]
        expected += [(1,0,0,0,1,0,1,0,0),(0,0,0,1,0,1,0,0,1)]
        expected.append(expected[-2])
        self.assertEqual([o.values for o in result.outputs], expected)

    def test_month_projection_and_session_clip(self):
        data = HistoricalData('leap', 'TEST:ABC', '1',
                              (HistoricalBar(THURSDAY,1.),HistoricalBar(FRIDAY,2.)))
        body = '''plot(time("1M",timeframe_bars_back=-1))
plot(time_close("2M"))
plot(time("2M",timeframe_bars_back=1))
plot(time_close("90","0000-0100:23456","UTC"))
plot(time("1W","0000-0100:23456","UTC"))
plot(time_close("1W","0000-0100:23456","UTC"))'''
        result = self.session.execute(self.saved(6,body),data=data)
        self.assertEqual([o.values for o in result.outputs],[
            (FRIDAY,1711929600000),(FRIDAY,1714521600000),(None,1704067200000),
            (THURSDAY+3600000,FRIDAY+3600000),(1708905600000,)*2,(FRIDAY+3600000,)*2])
