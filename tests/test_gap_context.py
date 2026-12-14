"""Market boundaries exercised from imported IR, including a real checkpoint."""
from itertools import accumulate
import json
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.wire import canonical, loads
from packages.execution.driver import MemorySource
from packages.execution.realtime import ReplayEngine
from packages.marketdata import data_identity, read_bars
from tools.conformance import context_inputs
from tools.specification import ROOT
from tests import test_request_expressions as fx
from tests.test_trading_data import SavedSession


CLOSE = tuple(b.close for b in fx.REQUESTED.bars)
ALIAS = '''type T
    array<float> child
make_pair() =>
    a = T.new(array.from(close))
    [a,a]
[a,b]=request.security("TEST:EXPRESSIONS","2",make_pair())
if not na(a)
    a.child.set(0,a.child.get(0)+1)
plot(na(b)?na:b.child.get(0))'''


class GapContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = SavedSession(profile_id=HISTORICAL_PROFILE_ID)

    def program(self, v, body, options=''):
        declaration = 'study' if v<5 else 'indicator'
        return self.session.compile(f'//@version={v}\n{declaration}("test"{options})\n{body}')

    def check(self, program, *expected):
        result = fx.RequestExpressionTests.run_program(self,program)
        self.assertEqual(tuple(o.values for o in result.outputs),expected)
        driver = lambda: fx.RequestExpressionTests.driver(self,program)
        saved = []
        driver().run(pause_after=5,checkpoint=lambda d:saved.append(loads(canonical(d.checkpoint()))))
        second = driver()
        second.restore(saved[0])
        second.run()
        self.assertEqual(second.finish(data_identity(fx.DATA)),result)
        return result,saved[0]

    def test_versioned_visibility_and_numeric_result(self):
        for v in range(1,7):
            with self.subTest(v=v):
                api = 'security' if v<5 else 'request.security'
                expr = 'close' if v<3 else '9007199254740993'
                program = self.program(v,f'plot({api}("TEST:EXPRESSIONS","2",{expr}))')
                result,_ = self.check(program,fx.mapped(CLOSE if v<3 else [int(expr)]*6,v))
                self.assertIs(type(result.outputs[0].values[1]),float if v<3 else int)

    def test_legacy_color_and_array(self):
        for v in (3,4):
            name = 'red' if v==3 else 'color.red'
            program = self.program(v,f'a=security("TEST:EXPRESSIONS","2",{name})\nplot(a=={name}?1:0)')
            self.check(program,(0,)+(1,)*11)
        self.check(self.program(4,'a=security("TEST:EXPRESSIONS","2",array.new_float(2,close))\n'
                                'plot(na(a)?na:array.get(a,0))'),fx.mapped(CLOSE,4))

    def test_map_matrix_and_nested_graph(self):
        for v in (5,6):
            program = self.program(v,'''make_map() =>
    m=map.new<string,float>()
    m.put("price",close)
    m
a=request.security("TEST:EXPRESSIONS","2",make_map())
m=request.security("TEST:EXPRESSIONS","2",matrix.new<float>(1,1,close))
plot(na(a)?na:a.get("price"))
plot(na(m)?na:matrix.get(m,0,0))''')
            self.check(program,fx.mapped(CLOSE,v),fx.mapped(CLOSE,v))
            program = self.program(v,ALIAS)
            _,checkpoint = self.check(program,fx.mapped([x+1 for x in CLOSE],v))
            group = next(iter(checkpoint['groups'].values()))
            packet = next(iter(group['records'].values()))['last']
            self.assertEqual(packet['roots'],[1,1])
            self.assertEqual(packet['rows'][0][2],[CLOSE[1]])
            packet['rows'][1][2][0] = 1
            with self.assertRaises(ValueError):
                fx.RequestExpressionTests.driver(self,program).restore(checkpoint)

    def test_replay_graph_across_intrabar_restore(self):
        program = self.program(6,ALIAS)
        def fresh():
            sink = fx.Sink()
            return ReplayEngine(self.session,program,(fx.PRIMARY,fx.HIGHER),'primary',sink),sink
        tape=fx.events()
        full,expected=fresh()
        first,prefix=fresh()
        for event in tape:full.apply(event)
        for event in tape[:16]:first.apply(event)
        resumed,tail=fresh()
        resumed.restore(loads(canonical(first.checkpoint())))
        for event in tape[16:]:resumed.apply(event)
        self.assertTrue(expected.rows)
        self.assertEqual(prefix.rows+tail.rows,expected.rows)
        self.assertEqual(canonical(full.checkpoint()),canonical(resumed.checkpoint()))

    def test_lower_tf_records_containing_arrays_in_a_tuple(self):
        folder=ROOT/'conformance/lower-tf'
        case=next(c for c in json.loads((folder/'cases.json').read_bytes())['cases'] if c['case_id']=='v6-sum')
        for v in (5,6):
            program=self.program(v,'''type T
    array<float> prices
[a,b]=request.security_lower_tf("TEST:LOWER","1",[T.new(array.from(close,high)),open])
plot(a.size()==0?na:array.get(a.get(0).prices,0))
plot(array.sum(b))''')
            data=read_bars(folder/case['bars'])
            def driver():
                return self.session.stream_driver(program,MemorySource(data),None,
                    **context_inputs(folder/case['context_inputs']))
            expected=driver()
            expected.run()
            result=expected.finish(data_identity(data))
            self.assertEqual(result.outputs[0].values,(1,5,9,13))
            self.assertEqual(result.outputs[1].values,(10,26,42,58))
            saved=[]
            driver().run(pause_after=2,checkpoint=lambda d:saved.append(loads(canonical(d.checkpoint()))))
            second=driver()
            second.restore(saved[0])
            second.run()
            self.assertEqual(second.finish(data_identity(data)),result)

    def test_period_is_one_private_execution_in_source_order(self):
        total=tuple(accumulate(CLOSE))
        for v in (4,5,6):
            option=', resolution="2"' if v==4 else ', timeframe="2"'
            program=self.program(v,'''var float n=0.
plot(n)
n:=n+close
plot(n,color=close>open?color.red:color.blue)''',option)
            result,_=self.check(program,fx.mapped((0,*total[:-1]),v,True),fx.mapped(total,v,True))
            red='#F23645FF' if v==6 else '#FF5252FF'
            colors=[red if b.close>b.open else '#2196F3FF' for b in fx.REQUESTED.bars]
            self.assertEqual(result.outputs[1].colors,fx.mapped(colors,v,True))
            program=self.program(v,'''var a=array.new_float(0)
array.push(a,close)
plot(array.sum(a))''',option+(', resolution_gaps=false' if v==4 else ', timeframe_gaps=false'))
            self.check(program,fx.mapped(total,v))

    def test_private_random_resumes_with_the_chart_launch_seed(self):
        from packages.contracts.inputs import settings_for
        program=self.program(6,'var a=math.random()\nplot(a)\nplot(math.random())',', timeframe="2"')
        settings=settings_for(program)
        def fresh():
            sink=fx.Sink()
            return ReplayEngine(self.session,program,(fx.PRIMARY,fx.HIGHER),'primary',sink,settings=settings),sink
        tape=fx.events()
        original,_=fresh()
        for event in tape[:16]:original.apply(event)
        saved=loads(canonical(original.checkpoint()))
        resumed,_=fresh()
        resumed.restore(saved)
        for event in tape[16:]:
            resumed.apply(event)
            original.apply(event)
        self.assertEqual(canonical(original.checkpoint()),canonical(resumed.checkpoint()))

    def test_positional_declaration_uses_archive_order(self):
        for v in (4,5,6):
            options=', "X", false, format.price, 2, scale.right, 0, '+('5, 5, ' if v==4 else '')+'"2", false'
            self.check(self.program(v,'plot(close)',options),fx.mapped(CLOSE,v))

    def test_fresh_constructor_is_replayed_without_shared_chart_handles(self):
        body='a=array.from(close)\nb=request.security("TEST:EXPRESSIONS","2",a)\nplot(na(b)?na:b.get(0))'
        self.check(self.program(6,body),fx.mapped(CLOSE,6))
        with self.assertRaises(OpenPineError) as caught:
            self.program(6,body.replace('b=request','a.set(0,999)\nb=request'))
        self.assertEqual(caught.exception.diagnostic.code,'REQUEST_SCOPE')

    def test_timeframe_external_effects_still_rejected(self):
        for version in (5,6):
            with self.assertRaises(OpenPineError) as caught:
                self.program(version,'label.new(bar_index,close)\nplot(close)',', timeframe="2"')
            self.assertEqual(caught.exception.diagnostic.code,'INDICATOR_PERIOD')
