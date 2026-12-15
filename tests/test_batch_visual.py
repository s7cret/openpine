"""Saved-program execution witnesses for all 178 visual and drawing rows."""
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.context_ir import ir_nodes
from packages.contracts.model import CallIR
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from packages.marketdata import read_bars
from tools.environment_batch import family
from tools.specification import ROOT
from tools.ta_window_fixtures import pine


DRAWINGS = """mode = bar_index%2==0 ? xloc.bar_index : xloc.bar_time
guide = line(x=line.new(0,1,1,2,mode,extend.none,#000000,line.style_solid,1))
line.set_xloc(guide,0,1,xloc.bar_index)
line.set_xy1(guide,1,3)
line.set_xy2(guide,3,7)
plot(line.get_price(x=2,id=guide))
line.set_x1(guide,2)
line.set_x2(guide,4)
line.set_y1(guide,5)
line.set_y2(guide,9)
line.set_color(guide,#112233)
line.set_extend(guide,extend.right)
line.set_style(guide,line.style_dotted)
line.set_width(guide,3)
plot(line.get_x1(guide))
plot(line.get_y1(guide))
plot(line.get_x2(guide))
plot(line.get_y2(guide))
line.delete(line.new(0,1,1,1))
tag = label(label.new(0,1,"a",mode,yloc.price,#000000,label.style_label_down,#ffffff,size.small,text.align_left,"h"))
label.set_xloc(tag,2,xloc.bar_index)
label.set_xy(tag,3,4)
plot(label.get_x(tag)+label.get_y(tag))
label.set_x(tag,4)
label.set_y(tag,5)
label.set_yloc(tag,yloc.abovebar)
label.set_color(tag,#123456)
label.set_text(tag,"abc")
label.set_size(tag,size.large)
label.set_style(tag,label.style_label_right)
label.set_textalign(tag,text.align_right)
label.set_textcolor(tag,#112233)
label.set_tooltip(tag,"tip")
plot(label.get_text(tag)=="abc"?1:0)
label.delete(label.new(0,2))
zone = box(box.new(0,3,2,1,#000000,1,line.style_solid,extend.none,mode,#ffffff))
box.set_lefttop(zone,1,8)
box.set_rightbottom(zone,4,2)
plot(box.get_left(zone))
plot(box.get_top(zone))
plot(box.get_right(zone))
plot(box.get_bottom(zone))
box.set_left(zone,2)
box.set_top(zone,9)
box.set_right(zone,5)
box.set_bottom(zone,3)
box.set_bgcolor(zone,#123456)
box.set_border_color(zone,#112233)
box.set_border_width(zone,3)
box.set_border_style(zone,line.style_dotted)
box.set_extend(zone,extend.right)
box.delete(box.new(0,2,1,1,#001122))
panel = table(table.new(position.top_left,2,2,#000000,#111111,1,#222222,2))
table.set_position(panel,position.top_right)
table.set_bgcolor(panel,#123456)
table.set_frame_color(panel,#112233)
table.set_frame_width(panel,3)
table.set_border_color(panel,#445566)
table.set_border_width(panel,4)
table.cell(panel,0,0,"old",1,2,#000000,text.align_center,text.align_center,size.small,#ffffff)
table.cell_set_text(panel,0,0,"cell")
table.cell_set_width(panel,0,0,5)
table.cell_set_height(panel,0,0,6)
table.cell_set_bgcolor(panel,0,0,#123456)
table.cell_set_text_color(panel,0,0,#112233)
table.cell_set_text_halign(panel,0,0,text.align_left)
table.cell_set_text_valign(panel,0,0,text.align_top)
table.cell_set_text_size(panel,0,0,size.large)
table.cell(panel,1,1,"clear")
table.clear(panel,1,1)
table.delete(table.new(position.bottom_right,1,1))
"""

POINTS = """p = chart.point.now()
q = chart.point.copy(id=p)
p.price := 100
r = chart.point.new(price=11,index=bar_index+1,time=time+60000)
points = array.from(q,r)
mode = bar_index%2==0 ? xloc.bar_index : xloc.bar_time
polyline.new(points,false,false,mode,#112233,na,line.style_dashed,3,true)
polyline.delete(polyline.new(points))
a = line(line.new(q,r))
b = line.new(0,2,1,3)
region = linefill(x=linefill.new(a,b,#123456))
linefill.set_color(region,#445566)
tag = label(label.new(q))
zone = box(box.new(r,q))
panel = table(table.new(position.top_left,1,1))
table.cell(panel,0,0,"ok")
plot(label.get_y(tag))
plot(box.get_top(zone))
plot(line.get_y1(a))
plot(p.price)
"""


class VisualBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = read_bars(ROOT/'conformance/ta-windows/bars.json')

    def execute(self, version, body):
        saved = import_program(export_program(self.session.compile(pine(version, body))))
        return saved, self.session.execute(saved, data=self.data)

    def rows(self, version, category):
        return [r for r in self.session.snapshot.references[version]['entries']
                if family(version, r) == category]

    def fields(self, record, **expected):
        self.assertEqual({key: getattr(record, key) for key in expected}, expected)

    def test_drawings(self):
        for version in (4, 5, 6):
            with self.subTest(version=version):
                source = DRAWINGS if version == 4 else POINTS
                saved, result = self.execute(version, source)
                rows = self.rows(version, 'objects')
                self.assertEqual(len(rows), 74 if version == 4 else 10)
                for row in rows:
                    self.assertIn(row['name']+'(', source)
                    if '.' not in row['name']:
                        continue  # Identity casts lower directly to typed reference expressions.
                    names = [p['name'] for p in row['parameters']]
                    calls = [node for node in ir_nodes(saved.statements) if isinstance(node, CallIR)
                             and (node.operation == row['name'] or node.operation.startswith(row['name']+'_'))]
                    self.assertIn(names, [[a.parameter_id.split('.')[-1] for a in c.arguments] for c in calls])
                if version == 4:
                    self.assertEqual([o.values for o in result.outputs],
                                     [(n,)*4 for n in (5,2,5,4,9,7,1,1,8,4,2)])
                    self.assertEqual([len(x) for x in (result.lines,result.labels,result.boxes)], [4]*3)
                    self.fields(result.lines[-1], color='#112233FF', extend='right', style='dotted', width=3)
                    self.fields(result.labels[-1], x=4, y=5., yloc='abovebar', color='#123456FF', text='abc',
                                size='large', style='right', textalign='right', textcolor='#112233FF', tooltip='tip')
                    self.fields(result.boxes[-1], left=2, top=9., right=5, bottom=3., xloc='bar_time',
                                bgcolor='#123456FF', border_color='#112233FF', border_width=3,
                                border_style='dotted', extend='right')
                    table, = result.tables
                    self.fields(table, position='top_right', bgcolor='#123456FF', frame_color='#112233FF',
                                frame_width=3, border_color='#445566FF', border_width=4)
                    cell, = table.cells
                    self.fields(cell, text='cell', width=5, height=6, bgcolor='#123456FF', text_color='#112233FF',
                                text_halign='left', text_valign='top', text_size='large')
                else:
                    self.assertEqual([out.values for out in result.outputs],
                                     [(2,4,6,8), (11,)*4, (2,4,6,8), (100,)*4])
                    self.assertEqual(result.linefills[-1].color,'#445566FF')
                    self.assertEqual(result.tables[0].cells[0].text,'ok')
                    self.assertEqual([p.vertices for p in result.polylines],
                                     [((0,2.),(1,11.)), ((60000,4.),(120000,11.)),
                                      ((2,6.),(3,11.)), ((180000,8.),(240000,11.))])

    def test_missing_casts_and_mode_checks(self):
        for v in (4, 5, 6):
            names = ['line', 'box', 'table', 'label'] + (['linefill'] if v >= 5 else [])
            saved, _ = self.execute(v, ''.join(f'item{i}={n}(x=na)\n' for i,n in enumerate(names))+'plot(1)')
            self.assertEqual([(b.value_type.base,b.value_type.qualifier) for b in saved.bindings],
                             [(n,'series') for n in names])
            with self.assertRaises(OpenPineError) as caught:
                source = 'mode = bar_index == 0 ? xloc.bar_index : "bad"\n'
                source += ('line.new(1,2,3,4,mode)' if v == 4 else
                           'polyline.new(array.from(chart.point.now(),chart.point.now()),xloc=mode)')
                self.execute(v,source)
            self.assertEqual(caught.exception.diagnostic.code, 'DRAWING_XLOC')

    def test_archived_visual_calls(self):
        for v in range(1,7):
            with self.subTest(version=v):
                rows = [r for r in self.rows(v,'visual') if not r['name'].startswith('color')]
                self.assertEqual(len(rows), 10 if v < 5 else 12)
                style = 'line' if v < 4 else 'plot.style_line'
                transp = '0,' if v <= 4 else ''
                body = f"""barcolor(#123456)
bgcolor(#123456)
a=plot(close,"p",#123456,2,{style},true,{transp}3,1,false)
b=plot(high)
fill(a,b,#123456,{transp}"z")
c=hline(7)
d=hline(3)
fill(c,d,#112233,{transp}"h")
plotbar(open,high,low,close)
plotcandle(open,high,low,close)
plotarrow(close)
plotchar(true)
plotshape(true)
"""
                if v>=5:
                    body += 'fill(a,b,9,1,#112233,#445566,"band")\n'
                _, result = self.execute(v,body)
                bar,bg,a,b,band,c,d,hband,bars,candles,arrow,char,shape,*gradients = result.outputs
                self.assertEqual(bar.colors, ('#123456FF',)*4)
                self.assertEqual(bg.colors, ('#123456FF' if v==6 else '#1234561A',)*4)
                self.fields(a, title='p', values=(2,4,6,8), linewidth=2, style='line',
                            trackprice=True, histbase=3, offset=1, join=False)
                alpha = '1A' if v==5 else 'FF'
                self.fields(band, references=(a.output_id,b.output_id), colors=('#123456'+alpha,)*4, title='z')
                self.fields(hband, references=(c.output_id,d.output_id), colors=('#112233'+alpha,)*4, title='h')
                self.assertEqual((c.values,d.values),((7,)*4,(3,)*4))
                for output in (bars,candles):
                    self.fields(output.bars[-1], open=8, high=9, low=7, close=8, color='#000080FF' if v<=2 else '#2196F3FF')
                self.assertEqual(arrow.values,(2,4,6,8))
                self.fields(char, kind='plotchar', values=(1,)*4)
                self.fields(shape, kind='plotshape', values=(1,)*4)
                if v>=5:
                    gradient, = gradients
                    self.fields(gradient, references=(a.output_id,b.output_id), title='band')
                    self.fields(gradient.gradients[-1],top_value=9,bottom_value=1,
                                top_color='#112233FF',bottom_color='#445566FF')

    def test_color_overloads(self):
        for v in range(2,7):
            rows = [r for r in self.rows(v,'visual') if r['name'].startswith('color')]
            self.assertEqual(len(rows), (1,1,8,9,1)[v-2])
            with self.subTest(version=v):
                if v < 4:
                    _, result = self.execute(v,'plot(close,"c",color(#123456,50))')
                    self.assertEqual(result.outputs[0].colors, ('#12345680',)*4)
                    continue
                source = 'plot(close,color=color.from_gradient(close,2,8,#000000,#ffffff))\n'
                if v==4:
                    source += """shade=color(x=color.new(color.rgb(18,52,86),100))
plot(color.r(shade))
plot(color.g(shade))
plot(color.b(shade))
plot(color.t(shade))
plot(close,color=color.rgb(0.49999999999999994,0.5,1.5))
"""
                if v==5:
                    source += 'setting=input.int(12)\nsimpleValue=syminfo.tickerid=="TEST:TA"?12:11\n'
                    operands = dict(const='12',input='setting',simple='simpleValue',series='bar_index+9')
                    builders = [row for row in rows if row['name'] in ('color.new','color.rgb')]
                    expected = []
                    for row in builders:
                        typ, = row['result_type_spellings']
                        arg = operands[typ.split()[0]]
                        rgb = row['name']=='color.rgb'
                        args = f'blue=2,green=1,red={arg}' if rgb else f'transp={arg},color=#123456'
                        source += f'plot(close,color={row["name"]}({args}))\n'
                        expected.append('#0C0102FF' if rgb else '#123456E0')
                saved, result = self.execute(v,source)
                gradient,*others = result.outputs
                self.assertEqual(gradient.colors, ('#000000FF','#555555FF','#AAAAAAFF','#FFFFFFFF'))
                if v==4:
                    self.assertEqual([o.values[-1] for o in others[:4]], [18,52,86,100])
                    self.assertEqual(others[-1].colors[-1], '#000102FF')
                if v==5:
                    calls = [node for node in ir_nodes(saved.statements) if isinstance(node,CallIR)
                             and node.operation in ('colors.new','colors.rgb')]
                    self.assertEqual([c.value_type.qualifier+' '+c.value_type.base for c in calls],
                                     [row['result_type_spellings'][0] for row in builders])
                    self.assertEqual([o.colors[-1] for o in others],expected)
