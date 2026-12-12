"""Independent observations of 133 archived rows through saved IR."""
from dataclasses import replace
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.codec import decode, encode
from packages.contracts.context_ir import ir_nodes
from packages.contracts.inputs import definitions, is_active, validate_definition
from packages.contracts.model import CallIR, PlotOutput
from packages.execution.artifacts import export_program, import_program
from packages.execution.service import response
from packages.execution.session import Session
from packages.marketdata import read_bars
from tests.test_batch_inputs import sample_input
from tools.specification import ROOT
from tools.ta_window_fixtures import pine
from tools.trading_batch import family


class TradingInterfaceTests(unittest.TestCase):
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

    def test_input_forms(self):
        count = 0
        for v in range(1, 7):
            with self.subTest(version=v):
                rows = self.rows(v, 'inputs')
                count += len(rows)
                lines = ['enum Side\n    up\n    down'] if v >= 5 else []
                if v == 6:
                    lines += ['gate=input.bool(true,display=display.none)']
                samples = []
                for row in rows:
                    if row['name'] in ('study', 'indicator'):
                        self.assertEqual(row['name'], 'study' if v < 5 else 'indicator')
                    elif row['name'] == 'max_bars_back':
                        lines += ['max_bars_back(close,2)', 'plot(close[2])']
                    else:
                        declaration, observed, default, override, changed = sample_input(v, row, 'p'+str(len(samples)))
                        if v <= 4:
                            declaration = declaration.replace(',false,', ',true,')
                        else:
                            declaration = declaration.removesuffix(',active=false)').removesuffix(')')
                            if row['name'] != 'input':
                                declaration += ',confirm=true'
                            declaration += ',display=display.all-display.status_line'
                            if v == 6:
                                declaration += ',active=gate and not false'
                            declaration += ')'
                        lines += [declaration, f'plot({observed})']
                        samples.append((row, default, override, changed))
                program = self.saved(v, '\n'.join(lines))
                overrides = {'gate': False} if v == 6 else {}
                defs = definitions(program)[int(v == 6):]
                for d, (row, _, value, _) in zip(defs, samples, strict=True):
                    self.assertEqual(d.confirm, v <= 4 or row['name'] != 'input')
                    self.assertEqual(d.display, ('data_window',) if v >= 5 else ())
                    overrides[d.name] = d.options[1] if value is None else value
                for selected, index in (({}, 1), (overrides, 3)):
                    result = self.session.execute(program, data=self.data, inputs=selected)
                    self.assertEqual(result.declaration.title, pine(v, '').split('"')[1])
                    if v >= 4:
                        self.assertEqual(result.outputs[-1].values, (None, None, 2, 4))
                    self.assertEqual([o.values[-1] for o in result.outputs[:len(samples)]],
                                     [s[index] for s in samples])
                    if v == 6:
                        self.assertTrue(all(is_active(d, result.settings['values']) == (not selected) for d in defs))
                    if v >= 5:
                        display = response(program, result)['result']['input_display']
                        self.assertEqual([x['input_id'] for x in display], [d.input_id for d in defs])
                        self.assertTrue(all(x['display'] == ['data_window'] for x in display))
                        self.assertFalse(any('enum:' in x['input_text'] for x in display))
        self.assertEqual(count, 55)

    def test_visual_forms(self):
        count = 0
        for v in range(1, 7):
            with self.subTest(version=v):
                rows = [r for r in self.rows(v,'visual') if not r['name'].startswith('color')]
                count += len(rows)
                body = ['gate=input.bool(false)'] if v == 6 else []
                edit = 'gate' if v == 6 else 'false'
                for row in rows:
                    name = row['name']
                    params = {p['name'] for p in row['parameters']}
                    option = ',editable='+edit if 'editable' in params else ''
                    if 'display' in params:
                        option += ',display=display.none'
                    if name == 'fill':
                        body += ['a=plot(close)', 'b=plot(high)'] if 'a=plot(close)' not in body else []
                        if 'top_value' in params:
                            args = 'a,b,9,1,#112233,#445566'
                        elif v >= 5 and 'hline1' in params:
                            body += ['hi=hline(10)', 'lo=hline(1)']
                            args = 'hi,lo,#112233'
                        else:
                            args = 'a,b,#112233'
                    else:
                        args = {'plot': 'close', 'barcolor': '#112233', 'bgcolor': '#112233',
                                'plotarrow': 'close', 'plotchar': 'true', 'plotshape': 'true',
                                'hline': '7', 'plotbar': 'open,high,low,close',
                                'plotcandle': 'open,high,low,close'}[name]
                    body.append(f'{name}({args}{option})')
                program = self.saved(v, '\n'.join(body))
                result = self.session.execute(program, data=self.data)
                outputs = [o for o, line in zip(result.outputs, (s for s in body if 'input.bool' not in s), strict=True)
                           if not line.startswith(('a=', 'b=', 'hi=', 'lo='))]
                for row, output in zip(rows, outputs, strict=True):
                    self.assertEqual(decode(encode(output), PlotOutput), output)
                    params = {p['name'] for p in row['parameters']}
                    if 'editable' in params:
                        self.assertIs(output.editable, False)
                    if 'display' in params:
                        self.assertEqual(output.display, 'none')
                    name = row['name']
                    if name in ('plotbar','plotcandle'):
                        point = output.bars[-1]
                        self.assertEqual((point.open, point.high, point.low, point.close), (8,9,7,8))
                    elif name in ('plot', 'plotarrow'):
                        self.assertEqual(output.values, (2,4,6,8))
                    elif name in ('plotchar', 'plotshape', 'hline'):
                        self.assertEqual(output.values, (7,)*4 if name == 'hline' else (1,)*4)
                    elif 'top_value' in params:
                        self.assertEqual(output.gradients[0].bottom_color, '#445566FF')
                    else:
                        alpha = '1A' if v < 6 and name in ('bgcolor','fill') else 'FF'
                        self.assertEqual(output.colors, ('#112233'+alpha,)*4)
                if v == 6:
                    changed = self.session.execute(program, data=self.data, inputs={'gate':True})
                    self.assertEqual(sum(getattr(o, 'editable', False) for o in changed.outputs), len(rows))
        self.assertEqual(count, 64)

    def test_color_forms(self):
        count = 0
        for v in (2,4,5,6):
            rows = [r for r in self.rows(v,'visual') if r['name'].startswith('color')]
            count += len(rows)
            body = ['amount=input.int(20)', 'fixed=syminfo.tickerid=="TEST:TA"?20:11'] if v==5 else []
            expected = []
            for row in rows:
                name = row['name']
                if name == 'color.from_gradient':
                    body.append('plot(close,color=color.from_gradient(close,4,8,#000000,#FFFFFF))')
                    expected.append(('#000000FF','#000000FF','#808080FF','#FFFFFFFF'))
                else:
                    qualifier = row['result_type_spellings'][0].split()[0] if v==5 else 'const'
                    amount = {'const':'20','input':'amount','series':'close+12','simple':'fixed'}[qualifier]
                    args = f'{amount},2,3,20' if name == 'color.rgb' else f'#140203,{amount}'
                    body.append(f'plot(close,"c",{name}({args}))')
                    expected.append(('#140203CC',))
            program = self.saved(v, '\n'.join(body))
            result = self.session.execute(program, data=self.data)
            for output, colors in zip(result.outputs, expected, strict=True):
                self.assertEqual(output.colors[-len(colors):], colors)
            if v == 5:
                calls = [node for node in ir_nodes(program.statements) if isinstance(node,CallIR)
                         and node.operation in ('colors.new','colors.rgb','colors.gradient')]
                self.assertEqual([node.value_type.qualifier for node in calls],
                                 [row['result_type_spellings'][0].split()[0] for row in rows])
        self.assertEqual(count, 14)

    def test_archived_tail_positions(self):
        for v in (3, 4, 5, 6):
            with self.subTest(version=v):
                flag = 'gate' if v == 6 else 'false'
                lines = ['gate=input.bool(false)'] if v == 6 else []
                extra = ',display.all' if v >= 4 else ''
                if v >= 5:
                    extra += ',format.price,2,true'
                lines += [f'plotbar(open,high,low,close,"b",#112233,{flag},3{extra})',
                          f'plotcandle(open,high,low,close,"c",#112233,#334455,{flag},3,#556677{extra})',
                          'a=plot(close)', 'b=plot(high)', 'x=hline(1)', 'y=hline(2)']
                if v >= 5:
                    lines += [f'fill(x,y,#010203,"h",{flag},true,display.all)',
                              f'fill(a,b,#040506,"p",{flag},3,true,display.none)',
                              f'fill(a,b,9,1,#112233,#445566,"g",display.all,true,{flag})']
                else:
                    gaps = ',true' if v == 4 else ''
                    lines += [f'fill(x,y,#010203,0,"h",false{gaps})',
                              f'fill(a,b,#040506,0,"p",false,3{gaps})']
                result = self.session.execute(self.saved(v, '\n'.join(lines)), data=self.data)
                bars, candles, _, _, _, _, levels, band, *gradients = result.outputs
                self.assertEqual((bars.show_last, candles.show_last, band.show_last), (3,3,3))
                self.assertEqual(candles.bars[-1].bordercolor, '#556677FF')
                self.assertEqual((levels.fillgaps, band.fillgaps), (v >= 4, v >= 4))
                self.assertFalse(any(o.editable for o in (bars,candles,levels,band,*gradients)))
                if v >= 5:
                    self.assertTrue(bars.force_overlay and candles.force_overlay)
                    self.assertEqual((levels.display, band.display, gradients[0].display), ('all','none','all'))

    def test_constant_defaults_and_positional_source(self):
        for v in (5,6):
            with self.subTest(version=v):
                source = 'input.source(close,"S","tip","row","group",display.none,'
                source += 'gate,true)' if v == 6 else 'true)'
                program = self.saved(v, f"""base=2
gate=input.bool(true)
n=input.int(base+1,"N"+"!",minval=base,maxval=2*base,confirm=not false,display=display.status_line)
src={source}
plot(src+n)""")
                _, number, src = definitions(program)
                self.assertEqual((number.title,number.default,number.minimum,number.maximum), ('N!',3,2,4))
                self.assertTrue(src.confirm and number.confirm)
                self.assertEqual(src.display, ())
                result = self.session.execute(program, data=self.data, inputs={'n':4,'src':'high'})
                self.assertEqual(result.outputs[0].values, (7,9,11,13))

    def test_version_and_dependency_limits(self):
        for v, body in [(2,'barcolor(#123456,editable=false)'), (4,'x=input(1,display=display.none)'),
                        (5,'x=input.int(1,active=true)'), (6,'x=input.int(1,display=display.pane)'),
                        (6,'x=input.int(1,active=close>0)'), (6,'x=input.int(1,confirm=1)'),
                        (6,'plot(close,editable=close>1)'), (6,'plot(close,editable=true,editable=false)'),
                        (5,'x=input.bool(true)\nplot(close,editable=x)')]:
            with self.subTest(body=body), self.assertRaises(OpenPineError):
                self.saved(v, body+'\nplot(close)')
        program = self.saved(6,'gate=input.bool(false)\nx=input.int(2,active=not gate)\nplot(x)')
        x = definitions(program)[1]
        with self.assertRaises(OpenPineError):
            validate_definition(replace(x, display=('pane',)), 6)
        with self.assertRaises(OpenPineError):
            is_active(replace(x, active_when=('input:x',)), {'input:x': 2})
