"""Saved IR and runtime observations for the 88 drawing and 50 visual rows."""
from collections import Counter
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.codec import decode, encode
from packages.contracts.context_ir import ir_nodes
from packages.contracts.inputs import definitions, input_schema
from packages.contracts.model import CallIR
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from packages.marketdata import read_bars
from tests.test_batch_inputs import sample_input
from tools.depth_batch import family
from tools.specification import ROOT
from tools.ta_window_fixtures import pine


class DepthUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = read_bars(ROOT/'conformance/ta-windows/bars.json')

    def rows(self, v, group):
        return [r for r in self.session.snapshot.references[v]['entries'] if family(v, r) == group]

    def saved(self, version, body):
        program = self.session.compile(pine(version, body))
        loaded = import_program(export_program(program))
        self.assertEqual(program, loaded)
        return loaded

    def run_body(self, version, body):
        return self.session.execute(self.saved(version, body), data=self.data)

    def test_drawings_overloads(self):
        count = 0
        for v in (4, 5, 6):
            with self.subTest(version=v):
                rows = [r for r in self.rows(v, 'draw') if not r['name'].startswith('color.')]
                count += len(rows)
                text = 'x' * (1000 if v == 4 else 4100)
                lines = [f'msg="{text}"']
                overlay = ',force_overlay=true' if v >= 5 else ''
                if v >= 5:
                    lines += ['a=chart.point.from_index(0,10)', 'b=chart.point.from_index(3,4)']
                calls = []

                def add(name, args, pre='', post=''):
                    calls.append(name)
                    lines.append(f'{pre}{name}({args}){post}')

                add('line.new', '0,10,3,4,width=70'+overlay, 'var guide=')
                add('box.new', '0,10,3,4,border_width=71'+overlay, 'var zone=')
                add('label.new', '0,10,"start",style=label.style_flag'+overlay, 'var tag=')
                if v >= 5:
                    add('line.new', 'a,b,width=72'+overlay, 'var second=')
                    add('box.new', 'a,b,border_width=73'+overlay, 'var rect=')
                    add('label.new', 'b,"B",style=label.style_text_outline'+overlay, 'var tip=')
                    add('linefill.new', 'guide,second,#123456', 'var area=')
                    add('polyline.new', 'array.from(a,chart.point.from_index(1,2),b),curved=true'+overlay, 'var curve=')
                    add('box.set_text', 'zone,msg')
                    add('label.set_size', 'tag')
                add('line.set_width', 'guide,75')
                add('line.get_price', 'guide,bar_index', 'plot(', ')')
                add('box.set_border_width', 'zone,76')
                add('label.set_style', 'tag,label.style_label_upper_left')
                add('label.set_text', 'tag,msg')
                add('label.set_tooltip', 'tag,msg')
                add('table.new', 'position.top_left,2,2,frame_width=70,border_width=71', 'var panel=')
                add('table.cell', 'panel,0,0,msg,width=120,height=121')
                add('table.cell_set_height', 'panel,0,0,122')
                add('table.cell_set_width', 'panel,0,0,123')
                add('table.cell_set_text', 'panel,0,0,msg')
                add('table.set_frame_width', 'panel,78')
                add('table.set_border_width', 'panel,79')
                if v >= 5:
                    add('table.cell_set_tooltip', 'panel,0,0,msg')
                    lines.append('if bar_index == 0')
                    add('table.merge_cells', 'panel,0,0,1,0', '    ')
                    lines.append('table.cell(panel,1,1,"temporary")')
                    add('table.clear', 'panel,1,1')
                if v == 6:
                    add('table.cell_set_text_size', 'panel,0,0,300')
                    for name, args in [('box.set_text_formatting', 'zone'),
                                       ('label.set_text_formatting', 'tag'),
                                       ('table.cell_set_text_formatting', 'panel,0,0')]:
                        lines.append(f'{name}({args},text.format_bold)')
                        add(name, args)
                lines.append('tmp=table.new(position.bottom_right,1,1)')
                add('table.delete', 'tmp')
                self.assertEqual(Counter(calls), Counter(r['name'] for r in rows))
                result = self.run_body(v, '\n'.join(lines))
                self.assertEqual(result, decode(encode(result), type(result)))
                self.assertEqual(result.outputs[0].values, (10,8,6,4))
                self.assertEqual(result.lines[0].width, 75)
                self.assertEqual(result.boxes[0].border_width, 76)
                label = result.labels[0]
                self.assertEqual((label.style, label.text, label.tooltip), ('upper_left', text, text))
                table, = result.tables
                self.assertEqual((table.frame_width, table.border_width), (78, 79))
                cell, = table.cells
                self.assertEqual((cell.text, cell.width, cell.height), (text, 123, 122))
                if v >= 5:
                    self.assertTrue(all(o.force_overlay for o in (*result.labels,*result.lines,*result.boxes,*result.polylines)))
                    self.assertTrue(result.polylines[0].curved)
                    self.assertEqual(result.linefills[0].color, '#123456FF')
                    self.assertEqual(result.lines[1].width, 72)
                    self.assertEqual(result.boxes[1].border_width, 73)
                    self.assertEqual(result.boxes[0].text, text)
                    self.assertEqual(result.labels[1].style, 'text_outline')
                    self.assertEqual(label.size, 'normal' if v == 6 else 'auto')
                    self.assertEqual(len(table.merges), 1)
                    self.assertEqual(cell.tooltip, text)
                if v == 6:
                    self.assertEqual(cell.text_size, 300)
                    self.assertEqual([o.text_formatting for o in (result.boxes[0],label,cell)], [0]*3)
        self.assertEqual(count, 75)

    def test_label_styles_and_function_identity(self):
        for v in (4,5,6):
            names = [r['name'] for r in self.session.snapshot.references[v]['entries']
                     if r['name'].startswith('label.style_')]
            self.assertEqual(len(names), 20 if v == 4 else 21)
            result = self.run_body(v, '\n'.join(f'var t{i}=label.new({i},10,style={s})' for i,s in enumerate(names)))
            self.assertEqual([label.style for label in result.labels],
                             [s.removeprefix('label.style_').removeprefix('label_') for s in names])
        result = self.run_body(6, """setValues(label tag, line segment, table panel, box zone) =>
    label.set_text(tag,"ok")
    line.set_width(segment,73)
    table.cell(panel,0,0,"ok")
    box.set_left(zone,1)
    tag
draw() =>
    var tag=label.new(0,5)
    var segment=line.new(0,1,1,1)
    var panel=table.new(position.top_left,1,1)
    var zone=box.new(0,2,2,1)
    setValues(tag,segment,panel,zone)
alias=draw()
alias.set_tooltip("via return")
plot(close)""")
        tag, = result.labels
        self.assertEqual((tag.text,tag.tooltip), ('ok','via return'))
        self.assertEqual((result.lines[0].width,result.boxes[0].left,result.tables[0].cells[0].text), (73,1,'ok'))

    def test_archived_color_overloads(self):
        count = 0
        for v in (4,5,6):
            rows = [r for r in self.rows(v, 'draw') if r['name'].startswith('color.')]
            count += len(rows)
            lines = ['amount=input.int(40)', 'fixed=syminfo.tickerid=="TEST:TA"?40:17'] if v == 5 else []
            expected = []
            for row in rows:
                name = row['name']
                if name == 'color.from_gradient':
                    args = 'close,2,6,#000000,#00FF00'
                    expected.append(('#000000FF','#008000FF','#00FF00FF','#00FF00FF'))
                else:
                    qualifier = row['result_type_spellings'][0].split()[0] if v==5 else 'const'
                    amount = {'const':'40','input':'amount','series':'close+32','simple':'fixed'}[qualifier]
                    args = f'{amount},0,0,40' if name == 'color.rgb' else f'#280000,{amount}'
                    expected.append(('#28000099',))
                lines.append(f'plot(close,color={name}({args}))')
            program = self.saved(v, '\n'.join(lines))
            result = self.session.execute(program, data=self.data)
            for output, colors in zip(result.outputs, expected, strict=True):
                self.assertEqual(output.colors[-len(colors):], colors)
            if v == 5:
                calls = [node for node in ir_nodes(program.statements) if isinstance(node,CallIR)
                         and node.operation in ('colors.new','colors.rgb','colors.gradient')]
                self.assertEqual([node.value_type.qualifier for node in calls],
                                 [row['result_type_spellings'][0].split()[0] for row in rows])
        self.assertEqual(count, 13)

    def test_visual_rows(self):
        count = 0
        for v in (4,5,6):
            with self.subTest(version=v):
                rows = self.rows(v,'visual')
                count += len(rows)
                lines, samples, expected = [], [], []
                if v == 6:
                    lines.append('distance=syminfo.tickerid=="TEST:TA"?2:1')
                shift = {4:'-1',5:'bar_index-2',6:'distance'}[v]
                for row in rows:
                    name = row['name']
                    if name in ('indicator','study'):
                        self.assertIn(name+'(',pine(v,''))
                    elif name == 'max_bars_back':
                        lines += ['max_bars_back(close,2)', 'plot(close[2])']
                        expected.append(('history',0))
                    elif name.startswith('input'):
                        key = 'x'+str(len(samples))
                        declaration, observed, default, override, changed = sample_input(v,row,key)
                        if v >= 5 and name == 'input':
                            observed = observed.replace(key, declaration.split('=',1)[1])
                        else:
                            lines.append(declaration)
                        lines.append(f'plot({observed})')
                        samples.append((len(expected),default,override,changed))
                        expected.append(('setting',0))
                    else:
                        args = {'hline':'5,linewidth=81','plot':'close,linewidth=82','plotarrow':'close,maxheight=1200',
                                'plotchar':'true,char="!"','plotshape':'true','barcolor':'#123456','bgcolor':'#123456'}[name]
                        if name != 'hline':
                            args += ',offset='+shift
                        lines.append(f'{name}({args})')
                        expected.append((name,0 if name=='hline' else {4:-1,5:1,6:2}[v]))
                program = self.saved(v, '\n'.join(lines))
                settings = definitions(program)
                overrides = {d.input_id:s[2] for d,s in zip(settings,samples,strict=True)}
                for selected, i in (({},1),(overrides,3)):
                    outputs = self.session.execute(program, data=self.data, inputs=selected).outputs
                    for sample in samples:
                        self.assertEqual(outputs[sample[0]].values[-1], sample[i])
                    for output, (name,offset) in zip(outputs, expected, strict=True):
                        if name == 'history':
                            self.assertEqual(output.values,(None,None,2.,4.))
                        if name in ('plot','hline'):
                            self.assertEqual(output.linewidth,82 if name=='plot' else 81)
                        if name == 'plotarrow':
                            self.assertEqual(output.maxheight,1200)
                        if offset:
                            self.assertEqual(output.offset,offset)
        self.assertEqual(count,50)
        with self.assertRaises(OpenPineError):
            self.saved(6,'plot(close,offset=bar_index)')

    def test_history_ids_and_latest_offset_survive_restart(self):
        from packages.contracts import BarFrame
        from packages.contracts.wire import canonical, loads
        from packages.marketdata import data_identity

        frames = [BarFrame(self.data.context_id,i,b.time,b.close,b.open,b.high,b.low,b.volume)
                  for i,b in enumerate(self.data.bars)]
        for v in (5,6):
            script = """l=line.new(bar_index,close,bar_index+1,close+1)
t=label.new(bar_index,close)
max_bars_back(l,2)
max_bars_back(t,2)
plot(line.get_y1(l[1]))
plot(label.get_y(t[2]))"""
            if v == 5:
                script += '\nbarcolor(#123456,offset=bar_index*10001)'
            program = self.saved(v,script)
            runtime = self.session.validate_program(program)
            first = runtime.prepare(program)
            for frame in frames[:2]:
                first.step(frame)
            checkpoint = loads(canonical(first.checkpoint()))
            resumed = runtime.prepare(program)
            resumed.restore(checkpoint)
            for frame in frames[2:]:
                resumed.step(frame)
            result = resumed.finish(data_identity(self.data))
            self.assertEqual(result.outputs[0].values,(None,2,4,6))
            self.assertEqual(result.outputs[1].values,(None,None,2,4))
            if v == 5:
                self.assertEqual(result.outputs[2].offset,30003)
            damaged = loads(canonical(first.checkpoint()))
            next(iter(damaged['history'].values()))['items'][0] = 9999
            with self.assertRaises(ValueError):
                runtime.prepare(program).restore(damaged)

    def test_far_offsets_read_only_disjoint_projected_windows(self):
        from packages.execution.queries import visual_halos

        windows = []
        offsets = {'past':(900_000,False), 'also_past':(900_000,True), 'future':(-500_000,False),
                   'outside':(2**63-1,False)}

        def read(lo, hi):
            windows.append((lo,hi))
            self.assertLessEqual(hi-lo,4)
            for i in range(lo,hi):
                for output in offsets:
                    yield i, None, output, {'value':i}

        halos = visual_halos(read, offsets, 1_000_000, 1_000_003, 1_000_003, 2_000_000)
        self.assertEqual(windows,[(99_999,100_003),(1_500_000,1_500_003)])
        self.assertEqual([len(halos[key]) for key in offsets],[3,4,3,0])
        self.assertEqual(halos['past'][0],{'index':-900_000,'value':100_000})

    def test_derived_sources_and_single_setting_per_udf(self):
        for v in (5,6):
            program = self.saved(v, """scale(float x) => x*input(3)
a=input.source(hl2)
b=input(hlc3)
plot(scale(a)+scale(b))""")
            self.assertEqual(len(definitions(program)),3)
            self.assertIn('ohlc4',input_schema(program)['definitions'][1]['source_slots'])
            result = self.session.execute(program,data=self.data)
            self.assertEqual(result.outputs[0].values,(12,24,36,48))
            result = self.session.execute(program,data=self.data,inputs={'a':'high','b':'hlcc4'})
            self.assertEqual(result.outputs[0].values,(15,27,39,51))
