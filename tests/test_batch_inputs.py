"""Hand-computed observations for 160 pinned inputs, text and scalar rows."""
from collections import defaultdict
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.inputs import definitions
from packages.execution.artifacts import export_program, import_program
from packages.execution.realtime import ReplayEngine
from packages.execution.session import Session
from packages.marketdata import read_bars
from tests.test_alerts import Alerts, Output
from tests.test_realtime import PRIMARY, tape
from tools.environment_batch import family
from tools.specification import ROOT


# defval, additional positional arguments, observation, original, override, changed
INPUTS = {
    'bool': ('true', '', '{} ? 1 : 0', 1, False, 0),
    'color': ('#123456', '', '{} == #123456 ? 1 : 0', 1, '#112233', 0),
    'int': ('2', ',1,5,1', '{}', 2, 4, 4),
    'float': ('2.5', ',1,5,0.5', '{}', 2.5, 4, 4.),
    'string': ('"a"', ',["a","b"]', '{} == "a" ? 1 : 0', 1, 'b', 0),
    'source': ('close', '', '{}', 8., 'high', 9.),
    'price': ('2.5', '', '{}', 2.5, 4, 4.),
    'symbol': ('"TEST:A"', '', '{} == "TEST:A" ? 1 : 0', 1, 'TEST:B', 0),
    'timeframe': ('"1"', ',["1","2"]', '{} == "1" ? 1 : 0', 1, '2', 0),
    'session': ('"0900-1000"', ',["0900-1000","1100-1200"]', '{} == "0900-1000" ? 1 : 0', 1, '1100-1200', 0),
    'text_area': ('"one\\ntwo"', '', '{} == "one\\ntwo" ? 1 : 0', 1, 'other', 0),
    'time': ('0', '', '{}', 0, 60_000, 60_000),
    'enum': ('Side.up', ',[Side.up,Side.down]', '{} == Side.up ? 1 : 0', 1, None, 0),
}


def sample_input(version, row, variable):
    name = row['name']
    if version < 5:
        tag = 'input.integer' if version == 4 else 'integer'
        return f'{variable}=input(2,"Title",{tag},1,5,false,1)', variable, 2, 4, 4
    kind = name.removeprefix('input.')
    if name == 'input':
        kind = 'source' if row['result_type_spellings'] == ['series float'] else row['result_type_spellings'][0].split()[1]
    default, extra, observe, base, override, changed = INPUTS[kind]
    if name == 'input':
        extra = ''
    elif kind in ('int','float') and row['parameters'][2]['name'] == 'options':
        extra = f',[{default},4]'
    extra += (',"line","group","tip"' if name == 'input' and kind == 'source' else
              ',"tip","group"' if kind == 'text_area' else ',"tip","line","group"')
    if version == 6:
        extra += ',active=false'
    return f'{variable}={name}({default},"Title"{extra})', observe.format(variable), base, override, changed


def expression(version, row):
    name = row['name']
    if version <= 4:
        return {
            'fixnan': ('fixnan(close > 6 ? na : close)', 6.),
            'iff': ('iff(close > 5,11,22)', 11),
            'na': ('na(close[4])', True),
            'nz': ('nz(close[4],12)', 12.),
            'offset': ('offset(close,2)' if version < 3 else 'offset(offset=2,source=close)', 4.),
            'bool': ('bool(x=close)', True),
            'float': ('float(x=bar_index)', 3.),
            'int': ('int(x=-close-0.8)', -8),
            'string': ('string(x="abc")', 'abc'),
            'tostring': ('tostring(2.5,"0.00")', '2.50'),
            'tonumber': ('tonumber("-2.5")', -2.5),
            'str.length': ('str.length("a😀")', 2),
            'str.replace_all': ('str.replace_all("abab","a","cd")', 'cdbcdb'),
            'str.format': ('str.format("A{0}",close)', 'A8'),
            'str.split': ('str.split("a::b",":")', 3),
        }[name]
    q = row['result_type_spellings'][0].split()[0]
    source = {'const':'"12"', 'input':'inText', 'simple':'simpleText', 'series':'seriesText'}.get(q)
    number = {'const':'-2.8', 'input':'inNumber', 'simple':'simpleNumber', 'series':'seriesNumber'}.get(q)
    width = len(row['parameters'])
    if name == 'str.tostring':
        return (f'str.tostring({number},"0.00")', '-2.80') if width == 2 else (f'str.tostring({number})', '-2.8')
    return {
        'bool': (f'bool({number})', True),
        'int': (f'int({number})', -2),
        'na': ('na(x=close[4])', True),
        'str.pos': (f'str.pos({source},"2")', 1),
        'str.substring': ((f'str.substring({source},1)', '2') if width == 2 else (f'str.substring({source},0,1)', '1')),
        'str.trim': (f'str.trim(" "+{source}+" ")', '12'),
        'str.tonumber': (f'str.tonumber({source})', 12.),
        'str.match': (f'str.match({source},"[0-9]+")', '12'),
        'str.format': (f'str.format("A{{0}}",{source})', 'A12'),
        'str.format_time': ('str.format_time(time,"HH:mm","UTC")', '00:03'),
        'str.split': ('str.split("a::b",":")', 3),
    }[name]


class BatchInputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = read_bars(ROOT/'conformance/ta-windows/bars.json')

    def saved(self, version, body, declaration='"Batch"'):
        header = 'indicator' if version >= 5 else 'study'
        source = f'//@version={version}\n{header}({declaration})\n{body}\n'
        return import_program(export_program(self.session.compile(source)))

    def test_each_pinned_overload(self):
        for version, count in enumerate((8, 9, 9, 20, 66, 48), 1):
            groups = defaultdict(list)
            for row in self.session.snapshot.references[version]['entries']:
                kind = family(version, row)
                if kind not in ('inputs', 'text', 'scalar'):
                    continue
                name = row['name']
                if name.startswith(('alert', 'log.', 'runtime.')):
                    kind = name.split('.')[0] if '.' in name else 'alert'
                groups[kind].append(row)
            self.assertEqual(sum(map(len, groups.values())), count)
            for kind, rows in groups.items():
                with self.subTest(version=version, kind=kind):
                    getattr(self, 'check_'+kind)(version, rows)

    def check_inputs(self, version, rows):
        body = ['enum Side\n    up\n    down'] if version >= 5 else []
        samples = []
        for row in rows:
            if row['name'] in ('study', 'indicator'):
                self.assertEqual(row['name'], 'indicator' if version >= 5 else 'study')
            elif row['name'] == 'max_bars_back':
                body.extend(['max_bars_back(num=2,var=close)', 'plot(close[2])'])
            else:
                sample = sample_input(version, row, f'v{len(samples)}')
                body.extend([sample[0], f'plot({sample[1]})'])
                samples.append(sample)
        decl = '"Batch","B",true,' + ('format.price,' if version >= 4 else '') + '2,scale.right,0'
        if version == 4:
            decl += ',resolution="",resolution_gaps=true'
        if version >= 5:
            decl += ',timeframe="",timeframe_gaps=true,calc_bars_count=0'
        program = self.saved(version, '\n'.join(body), decl)
        overrides = {}
        for definition, sample in zip(definitions(program), samples, strict=True):
            self.assertEqual(definition.title, 'Title')
            if version >= 5:
                self.assertEqual((definition.group, definition.tooltip, definition.active), ('group', 'tip', version != 6))
                self.assertEqual(definition.inline, '' if definition.input_type == 'text_area' else 'line')
            overrides[definition.name] = sample[3] if sample[3] is not None else definition.options[1]
        for values, index in (({}, 2), (overrides, 4)):
            result = self.session.execute(program, data=self.data, inputs=values)
            self.assertTrue(result.declaration.overlay)
            self.assertEqual(result.declaration.shorttitle, 'B')
            expected = [s[index] for s in samples] + ([4.] if version >= 4 else [])
            self.assertEqual([o.values[-1] for o in result.outputs], expected)

    def check_scalar(self, version, rows):
        body = []
        if version >= 5:
            body.extend(['inText=input.string("12")', 'inNumber=input.float(-2.8)',
                         'simpleText=timeframe.multiplier==1 ? "12" : "34"', 'seriesText=close>0 ? "12" : "34"',
                         'simpleNumber=timeframe.multiplier==1 ? -2.8 : 3.5', 'seriesNumber=close>0 ? -2.8 : 3.5'])
        start = len(body)
        expected = []
        for i, row in enumerate(rows):
            expr, value = expression(version, row)
            var = f'v{i}'
            observation = (f'array.size({var})' if row['name'] == 'str.split' else
                           f'{var}=="{value}" ? 1 : 0' if type(value) is str else
                           f'{var} ? 1 : 0' if type(value) is bool else var)
            body.extend([f'{var}={expr}', f'plot({observation})'])
            expected.append(1 if type(value) in (str, bool) else value)
        program = self.saved(version, '\n'.join(body))
        for row, store in zip(rows, program.statements[start+1::2], strict=True):
            if version >= 5 and row['name'] != 'str.split':
                typ = store.expression.value_type
                self.assertEqual([f'{typ.qualifier} {typ.base}'], row['result_type_spellings'], row['entry_id'])
        result = self.session.execute(program, data=self.data)
        self.assertEqual([o.values[-1] for o in result.outputs], expected)

    check_text = check_scalar

    def check_alert(self, version, rows):
        body = ['alertcondition(close==11,title="A",message="test")' if row['name'] == 'alertcondition'
                else 'alert("closed",alert.freq_once_per_bar_close)' for row in rows]
        program = self.saved(version, '\n'.join(body+['plot(close)']))
        alerts = Alerts()
        engine = ReplayEngine(self.session, program, (PRIMARY,), PRIMARY.context_id, Output(), alert_sink=alerts)
        for event in tape(1):
            engine.apply(event)
        expected = [('alertcondition','test')] + ([('alert','closed')] if version >= 4 else [])
        self.assertCountEqual([row[2:] for row in alerts.rows], expected)

    def check_log(self, version, rows):
        body, expected = [], []
        for row in rows:
            simple = len(row['parameters']) == 1
            args = 'message="hello"' if simple else '"value {0}",close'
            body.append(f'{row["name"]}({args})')
            expected.append((row['name'].split('.')[1].upper(), '"hello"' if simple else '"value 8"'))
        program = self.saved(version, '\n'.join(body+['plot(close)']))
        with self.assertLogs('openpine.pine',level='INFO') as logs:
            self.session.execute(program, data=self.data)
        self.assertEqual([(r.levelname, r.getMessage().split(' ', 2)[2]) for r in logs.records[-6:]], expected)

    def check_runtime(self, version, rows):
        row, = rows
        program = self.saved(version, 'plot(close)\n'+row['name']+'(message="halt")')
        with self.assertRaises(OpenPineError) as error:
            self.session.execute(program, data=self.data)
        d = error.exception.diagnostic
        self.assertEqual((d.code, d.message), ('PINE_RUNTIME_ERROR', 'halt'))

    def test_drawing_missingness_and_defined_id(self):
        body = """line l=na
box b=na
label a=na
table t=na
linefill f=na
polyline p=na
plot(na(l) and na(a) and na(b) and na(t) and na(f) and na(p) ? 1 : 0)
live=line.new(0,1,1,2)
plot(na(x=live) ? 1 : 0)
plot(na(x=line.all) ? 1 : 0)
"""
        program = self.saved(6, body)
        from packages.contracts.context_ir import ir_nodes
        from packages.contracts.model import CallIR
        calls = [node.operation for node in ir_nodes(program.statements) if isinstance(node, CallIR)]
        self.assertEqual(calls.count('script.drawing_na'), 7)
        self.assertNotIn('numeric.na', calls)
        result = self.session.execute(program, data=self.data)
        self.assertEqual([o.values for o in result.outputs], [(1,)*4,(0,)*4,(0,)*4])
        with self.assertRaises(OpenPineError):
            self.saved(6, 'plot(na(x=true) ? 1 : 0)')

    def test_modern_split_accepts_the_script_string_limit(self):
        for version in (5,6):
            program = self.saved(version, 'var a=str.split(str.repeat("😀",40960),"X")\nplot(str.length(array.get(a,0)))')
            result = self.session.execute(program, data=self.data)
            self.assertEqual(result.outputs[0].values, (40960,)*4)

    def test_cast_and_text_boundaries(self):
        for version in (5,6):
            body = """plot(int(-0.99))
plot(int(9007199254740993))
plot(int(-9223372036854775808))
plot(int(9223372036854775807))
plot(na(int(close[1])) ? 1 : 0)
plot(bool(close[1]) ? 1 : 0)
"""
            if version == 5:
                body += """plot(na(bool(close[1])) ? 1 : 0)
plot(na(str.pos("x",string(na))) ? 1 : 0)
plot(na(str.substring("12",int(na))) ? 1 : 0)
plot(str.trim(" x ")=="x" ? 1 : 0)
plot(str.tonumber("-2e2"))
"""
            program = self.saved(version, body)
            result = self.session.execute(program, data=self.data)
            expected = [(0,)*4, (9007199254740993,)*4, (-2**63,)*4, (2**63-1,)*4, (1,0,0,0), (0,1,1,1)]
            if version == 5:
                expected.extend([(1,0,0,0),(1,)*4,(1,)*4,(1,)*4,(-200.,)*4])
            self.assertEqual([o.values for o in result.outputs], expected)

    def test_integer_literals_outside_int64_are_rejected(self):
        for text in ('9223372036854775808', '-9223372036854775809'):
            with self.assertRaises(OpenPineError) as error:
                self.saved(6, f'plot(int({text}))')
            self.assertEqual(error.exception.diagnostic.code, 'NUMERIC_RANGE')

    def test_input_order_and_declaration_rejections(self):
        for version in (5,6):
            for args in ('1,"A",[1,2],minval=1','1,"A",1,2,1,step=1',
                         '1,"A",1,2,1,group="a","b"', '1,"A",[]', '1,"A",[1,2],confirm=true'):
                with self.subTest(version=version, args=args), self.assertRaises(OpenPineError):
                    self.saved(version, f'x=input.int({args})\nplot(x)')
        for version in range(1,7):
            for option in ('max_bars_back=-1','max_bars_back=false','max_bars_back=0,max_bars_back=0'):
                with self.subTest(version=version, option=option), self.assertRaises(OpenPineError):
                    self.saved(version, 'plot(close)', '"B",'+option)
