"""Independent scalar oracles, resource bounds and closed frozen-target admission."""
import unittest
from dataclasses import replace
from unittest.mock import patch
from packages.contracts import HISTORICAL_PROFILE_ID,OpenPineError,ProgramIR,ValueType
from packages.contracts.codec import encode,decode
from packages.contracts.context_ir import request_nodes
from packages.contracts.contexts import MarketContext
from packages.contracts.inputs import settings_for
from packages.contracts.prepared_requests import graph,target
from packages.contracts.primary_targets import PrimaryRequired,shape
from packages.contracts.computed_targets import evaluate
from packages.contracts.scalar_functions import invoke,ScalarBudget,ScalarError,validate_call
from packages.execution.session import Session
from tools.scalar_targets_spec import source,profile,examples,corpus

def code(v,body):return f'//@version={v}\n'+('study' if v<5 else 'indicator')+'("Scalars")\n'+body
def request(v,symbol='"TEST:A"',tf='"1"'):return 'plot('+('security' if v<5 else 'request.security')+f'({symbol},{tf},close))\n'

class ScalarTargetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.session=Session(profile_id=HISTORICAL_PROFILE_ID)
    def test_match_first_occurrence_greed_and_anchors(self):
        examples=[
            ('bid=12.50 ask=13.75',r'\d+[.]\d+','12.50'),
            ('xxaaab','a+a?b','aaab'),('aaab','a*ab','aaab'),
            ('baaa','a*',''),('xaab','^a+',''),('xaab','a+b$','aab'),
            ('x\nY','x.Y',''),('end\n','end$','end'),('end\n',r'end\z',''),('12A','[^0-9]+','A'),
            ('A9-','[A-Z0-9-]+','A9-'),('a.b',r'\.','.'),
            ('bb','a?b','b'),('aaa','a{2}','aa'),('xaab','a{1,3}b','aab'),('xaab','a{2,}b','aab'),('😀9','..','😀9'),('١',r'\d',''),('','^$',''),
        ]
        for version in (5,6):
            for text,pattern,expected in examples:
                with self.subTest(text=text,pattern=pattern,version=version):
                    self.assertEqual(invoke('scalar.match',(text,pattern),version=version),expected)
            self.assertIsNone(invoke('scalar.match',(None,'a'),version=version))

    def test_match_pattern_and_resource_diagnostics(self):
        from packages.marketdata import read_bars
        from tools.specification import ROOT
        data=read_bars(ROOT/'examples/scalar-targets/b1.json')
        for pattern in ('[ab','a|b)','(ab','(?=a','[z-a]','a{2,1}','a**',r'\k<unknown>'):
            escaped=pattern.replace('\\','\\\\')
            program=self.session.compile(code(6,f'm=str.match("ab","{escaped}")\nplot(str.length(m))\n'))
            with self.assertRaises(OpenPineError) as caught:self.session.execute(program,data=data)
            self.assertEqual(caught.exception.diagnostic.code,'REGEX_PATTERN')
            self.assertEqual(caught.exception.diagnostic.span.line,3)
        self.assertEqual(invoke('scalar.match',('a'*4096,'b$')),'')
        for text,pattern in [('x','a'*257),('x'*4097,'b'),('a'*4096,'a?'*90+'b')]:
            with self.assertRaises(ScalarError) as caught:invoke('scalar.match',(text,pattern))
            self.assertEqual(caught.exception.code,'SCALAR_LIMIT')

    def test_match_ir_qualifiers_and_versions(self):
        for v in (5,6):
            for expr,q in [('str.match("abc","b")','simple'),('str.match(setting,"b")','simple'),
                           ('str.match(regex=setting,source="abc")','simple'),
                           ('str.match(stream,"b")','series'),('str.match("abc",stream)','series')]:
                program=self.session.compile(code(v,'setting=input.string("b")\nstream=close>0 ? "a" : "b"\nm='+expr+'\nplot(close)\n'))
                node=decode(encode(program),ProgramIR).statements[-2].expression
                self.assertEqual(node.value_type,ValueType('string',q))
                validate_call(node,v)
            for args in ('1,"b"','"abc",1'):
                with self.assertRaises(OpenPineError):self.session.compile(code(v,'m=str.match('+args+')\nplot(close)\n'))
        for v in (1,2,3,4):
            with self.assertRaises(OpenPineError):self.session.compile(code(v,'m=str.match("abc","b")\nplot(close)\n'))
    def test_price_text_edge_cases(self):
        for text,expected in [('12',12.0),('-.5',-.5),('+7.',7.),('1e-2',.01),('',None),(' 12',None),
                              ('12,50',None),('١',None),('1_000',None),('inf',None),('1e999',None),(None,None)]:
            self.assertEqual(invoke('scalar.tonumber',(text,)),expected)
        for text,expected in [(None,''),('\t \n',''),('  a b\t','a b')]:
            self.assertEqual(invoke('scalar.trim',(text,)),expected)
        for args,expected in [(('aaab','aa','x',1),'aaab'),(('aaaa','aa','x',1),'aax'),
                              (('ab','','x',2),'abx'),(('ab','','x',3),'ab'),(('a','a','x',0),'x')]:
            self.assertEqual(invoke('scalar.replace',args),expected)
        with self.assertRaises(ScalarError):invoke('scalar.replace',('a','a','x',-1))
        for args,expected in [(('x',0,'-'),''),(('x',1,'-'),'x'),(('',3,'-'),'--'),
                              (('',10**12,''),''),((None,2,'-'),None)]:
            self.assertEqual(invoke('scalar.repeat',args),expected)
        with self.assertRaises(ScalarError):invoke('scalar.repeat',('x',-1,''))
        with self.assertRaises(ScalarError):invoke('scalar.repeat',('x',10**12,''))

    def test_price_text_ir_types_and_defaults(self):
        expressions={'trim':'str.trim(s)','tonumber':'str.tonumber(s)','repeat':'str.repeat(s,2)',
                     'replace':'str.replace(source=s,target=",",replacement=".")'}
        for v in (5,6):
            for name,expr in expressions.items():
                for declaration,qualifier in [('s="1"','const'),('s=input.string("1")','input'),
                                               ('s=syminfo.tickerid','simple'),('s=close>0 ? "1" : "2"','series')]:
                    expected='simple' if name=='replace' and qualifier=='input' else qualifier
                    with self.subTest(version=v,name=name,qualifier=qualifier):
                        program=self.session.compile(code(v,declaration+'\nvalue='+expr+'\nplot(close)\n'))
                        node=decode(encode(program),ProgramIR).statements[-2].expression
                        self.assertEqual(node.value_type,ValueType('float' if name=='tonumber' else 'string',expected))
                        validate_call(node,v)
                        if name in ('repeat','replace'):
                            default=node.arguments[-1]
                            self.assertEqual(default.origin,'default')
                            altered=replace(default,expression=replace(default.expression,value='-' if name=='repeat' else 1))
                            with self.assertRaises(ScalarError):validate_call(replace(node,arguments=(*node.arguments[:-1],altered)),v)
        node=self.session.compile(code(4,'plot(tonumber("3"))\n')).statements[-1].arguments[0].expression
        self.assertEqual(node.value_type,ValueType('float','series'))
        validate_call(node,4)

    def test_price_text_type_and_version_rejections(self):
        for v in range(1,7):
            invalid=['str.trim(1)','str.replace("a","a","b","0")','str.repeat("a",true)','str.tonumber(1)']
            if v<5:invalid+=['str.trim("s")','str.repeat("s",1)','str.replace("s","s","S")','str.tonumber("1")']
            if v!=4:invalid.append('tonumber("1")')
            for expr in invalid:
                with self.subTest(version=v,expr=expr),self.assertRaises(OpenPineError):
                    self.session.compile(code(v,'x='+expr+'\nplot(close)\n'))
    def test_search_and_case_boundaries(self):
        for version in (5,6):
            for name,args,expected in [
                ('lower',('ΟΣ',),'ος'),('upper',('Straße',),'STRASSE'),
                ('pos',('😀aba','a'),1),('pos',('Ab','a'),None),('pos',('',''),0),
                ('startswith',('',''),True),('endswith',('a',''),True),
                ('startswith',('ab','b'),False),('endswith',('ab','a'),False),
            ]:
                with self.subTest(version=version,name=name,args=args):
                    self.assertEqual(invoke('scalar.'+name,args,version=version),expected)
            for name in ('startswith','endswith','pos'):
                for args in ((None,'x'),('x',None)):
                    expected=False if version==6 and name!='pos' else None
                    self.assertIs(invoke('scalar.'+name,args,version=version),expected)
            for name in ('upper','lower'):
                self.assertIsNone(invoke('scalar.'+name,(None,),version=version))
        self.assertEqual(len(invoke('scalar.upper',('ß'*2048,))),4096)
        with self.assertRaises(ScalarError):invoke('scalar.upper',('ß'*2049,))

    def test_string_search_version_and_qualifier_lattice(self):
        for name in ('lower','upper','startswith','endswith','pos'):
            unary=name in ('lower','upper')
            def expression(operand):
                args='source='+operand if unary else 'str='+operand+',source="Ab"'
                call=f'str.{name}({args})'
                if unary:return f'str.length({call})'
                if name=='pos':return call
                return call+' ? 1 : 0'
            for version in (5,6):
                for operand,qualifier in [('"A"','const'),('setting','simple'),
                                           ('syminfo.tickerid','simple'),('close>0 ? "A" : "B"','series')]:
                    with self.subTest(name=name,version=version,operand=operand):
                        program=self.session.compile(code(version,'setting=input.string("A")\nplot('+expression(operand)+')\n'))
                        self.assertEqual(program.statements[-1].arguments[0].expression.value_type.qualifier,qualifier)
                with self.assertRaises(OpenPineError):self.session.compile(code(version,'plot('+expression('1')+')\n'))
                with self.assertRaises(OpenPineError) as caught:
                    self.session.compile(code(version,'f(simple int n) => n\nplot(f('+expression('close>0 ? "A" : "B"')+'))\n'))
                self.assertEqual(caught.exception.diagnostic.code,'FUNCTION_ARGUMENT_QUALIFIER')
            for version in (1,2,3,4):
                with self.assertRaises(OpenPineError):self.session.compile(code(version,'plot('+expression('"A"')+')\n'))

    def test_frozen_request_target_keeps_its_previous_kernel_set(self):
        for version in (5,6):
            with self.assertRaises(OpenPineError):
                self.session.compile(code(version,request(version,symbol='str.upper("test:a")')))
    def test_decimal_formats_half_up_na_and_types_independent_oracle(self):
        for value,fmt,expected in [(3.99,'#','4'),(-1.125,'#.00','-1.13'),(1.005,'0.00','1.01'),(1.2,'#.000','1.200'),(1.25,'#.0#','1.25'),(-0.0001,'#.00','0.00'),(None,'#','NaN')]:
            self.assertEqual(invoke('scalar.tostring.format',(value,fmt)),expected)
        for value,expected in [(False,'false'),(True,'true'),('😀','😀'),(None,'NaN'),(60,'60'),(1.25,'1.25')]:self.assertEqual(invoke('scalar.tostring',(value,)),expected)
        for fmt in ('percent','', '#.###########','#.#0','##.00','0,000'):
            with self.assertRaises(ScalarError):invoke('scalar.tostring.format',(1,fmt))
    def test_unicode_code_points_and_strict_substring_bounds(self):
        self.assertEqual(invoke('scalar.length',('A😀é',)),4)
        self.assertEqual(invoke('scalar.substring.end',('A😀é',1,2)),'😀')
        self.assertEqual(invoke('scalar.substring',('abc',3)),'')
        for indices in ((-1,1),(0,4),(2,1)):
            with self.assertRaises(ScalarError):invoke('scalar.substring.end',('abc',*indices))
    def test_replace_nonoverlap_empty_boundaries_and_contains(self):
        for args,expected in [(('aaaa','aa','b'),'bb'),(('ab','','-'),'-a-b-'),(('','','x'),'x'),(('a','a',''),'')]:self.assertEqual(invoke('scalar.replace_all',args),expected)
        for args,expected in [(('',''),True),(('Abc','a'),False),(('é','é'),False)]:self.assertEqual(invoke('scalar.contains',args),expected)
    def test_preallocation_limit_and_shared_nested_work_budget(self):
        class Guard(str):
            def replace(self,*a):raise AssertionError('Allocated oversized output')
        with self.assertRaisesRegex(ScalarError,'before allocation'):invoke('scalar.replace_all',(Guard('a'*4096),'a','aa'))
        with self.assertRaisesRegex(ScalarError,'before allocation'):invoke('scalar.replace_all',('a'*4096,'','-'))
        budget=ScalarBudget(10);self.assertEqual(invoke('scalar.length',('abc',),budget),3)
        self.assertEqual(invoke('scalar.length',('abc',),budget),3)
        with self.assertRaisesRegex(ScalarError,'work budget'):invoke('scalar.length',('abc',),budget)
    def test_timeframe_examples_boundaries_and_month_independent_oracles(self):
        pairs=[(-1,'1S'),(1,'1S'),(2,'5S'),(46,'1'),(60,'1'),(61,'2'),(86400,'1D'),(86401,'2D'),(604799,'7D'),(604800,'1W'),(2628003,'1M'),(31622401,'12M')]
        for seconds,expected in pairs:self.assertEqual(invoke('scalar.from_seconds',(seconds,)),expected)
        for tf,seconds in [('1',60),('1440',86400),('1S',1),('45S',45),('D',86400),('7D',604800),('W',604800),('12M',31536036),('M',2628003)]:self.assertEqual(invoke('scalar.in_seconds',(tf,)),seconds)
        for tf in ('','0','01','1H','2S','1441','366D','53W','13M'):
            with self.assertRaises(ScalarError):invoke('scalar.in_seconds',(tf,))
    def test_na_contract_and_unsupported_format_collection_boundaries(self):
        self.assertIsNone(invoke('scalar.from_seconds',(None,)))
        self.assertIsNone(invoke('scalar.substring',('abc',None)))
        self.assertFalse(invoke('scalar.contains',(None,'a'),version=6));self.assertIsNone(invoke('scalar.contains',(None,'a'),version=5))
        for v in range(1,7):
            name='tostring' if v<5 else 'str.tostring'
            src = code(v,f'plot({name}(array.new_float(1))=="[NaN]" ? 1 : 0)\n')
            if v < 4:
                with self.assertRaises(OpenPineError):self.session.compile(src)
            else:
                from packages.marketdata import read_bars
                from tools.specification import ROOT
                result=self.session.execute(self.session.compile(src),data=read_bars(ROOT/'examples/scalar-targets/b1.json'))
                self.assertEqual(result.outputs[0].values[0],1)
    def test_pinned_version_names_qualifiers_and_runtime_series(self):
        for v in range(1,7):
            name='tostring' if v<5 else 'str.tostring';p=self.session.compile(code(v,f'plot({name}(close)=="1" ? 1 : 0)\n'))
            self.assertEqual(p.statements[-1].arguments[0].expression.value_type.qualifier,'series')
            absent='str.substring("abc",0)' if v<5 else 'tostring(1)'
            with self.assertRaises(OpenPineError):self.session.compile(code(v,'plot('+absent+'=="abc" ? 1 : 0)\n'))
    def test_default_timeframe_metadata_pending_and_canonical_request_normalization(self):
        for v in (5,6):
            p=self.session.compile(code(v,request(v,tf='timeframe.from_seconds(timeframe.in_seconds())')))
            with self.assertRaises(PrimaryRequired):graph(p)
            for tf in ('1','D','W','M'):
                g=graph(p,primary=MarketContext('p','TEST:A',tf,'recorded.1'));self.assertEqual(g['requests'][0]['timeframe'],tf)
                self.assertEqual(g['requests'][0]['dependencies']['timeframe'],['primary:timeframe'])
            with self.assertRaises(OpenPineError):self.session.compile(code(v,request(v,tf='timeframe.from_seconds(1)')))
    def test_one_saved_ir_two_primary_markets_and_raw_empty_settings(self):
        for v in range(1,7):
            p=decode(encode(self.session.compile(source(v))),ProgramIR);original=encode(p)
            for symbol in ('TEST:A','TEST:B'):
                g=graph(p,settings_for(p),primary=MarketContext('p',symbol,'1','recorded.1'));n=g['requests'][0]
                self.assertEqual(g['schema_version'],'openpine.scalar-targets.1');self.assertEqual(n['symbol'],symbol)
                self.assertEqual(n['raw_targets'],{'symbol':'','timeframe':''});self.assertIn('scalar.tostring.format',n['scalar_dependencies']['symbol'])
            self.assertEqual(encode(p),original)
    def test_all_branches_and_arguments_effects_validated_before_resolution(self):
        for expression in ('true ? str.tostring(1) : str.tostring(close)','str.tostring(ta.sma(close,2))'):
            with self.assertRaises(OpenPineError):self.session.compile(code(6,request(6,tf=expression)))
        bad='f(x) =>\n    ignored=math.sin(close)\n    str.tostring(x)\n'
        with self.assertRaises(OpenPineError):self.session.compile(code(6,bad+request(6,tf='f(1)')))
        p=self.session.compile(code(6,'f(x) => str.tostring(x)\n'+request(6,tf='f(60)')))
        self.assertEqual(graph(p)['requests'][0]['timeframe'],'60')
    def test_old_profiles_reject_new_scalar_calls(self):
        p=self.session.compile(code(6,request(6,tf='str.tostring(60)')));expr=request_nodes(p)[0].arguments[1].expression
        for fn in (lambda:target(p,expr),lambda:target(p,expr,computed=True),lambda:shape(p,expr,allow_functions=True)):
            with self.assertRaises(OpenPineError):fn()
    def test_scalar_call_forgery_and_default_binding_rejected(self):
        p=self.session.compile(code(6,request(6,tf='str.tostring(60)')));expr=request_nodes(p)[0].arguments[1].expression
        for n in (replace(expr,operation='numeric.abs'),replace(expr,effects=('updates_state',)),replace(expr,value_type=ValueType('string','const')),replace(expr,evaluation_order=())):
            with self.assertRaises(ScalarError):validate_call(n,6)
        p=self.session.compile(code(6,request(6,tf='str.tostring(timeframe.in_seconds())')));expr=request_nodes(p)[0].arguments[1].expression.arguments[0].expression
        self.assertEqual(expr.arguments[0].origin,'default');validate_call(expr,6)
        with self.assertRaises(ScalarError):validate_call(replace(expr,arguments=(replace(expr.arguments[0],expression=replace(expr.arguments[0].expression,contract=replace(expr.arguments[0].expression.contract,slot='environment.syminfo.tickerid'))),)),6)
    def test_shared_budget_across_nested_udfs_and_preallocation_concat(self):
        text='s="'+('a'*4000)+'"\nf(x) => str.replace_all(x,"aaaaaaaaaa","aaaaaaaaaa")\n'
        with self.assertRaisesRegex(OpenPineError,'work budget'):self.session.compile(code(6,text+request(6,tf='str.substring(f(f(f(f(f(f(f(f(f(f(s)))))))))),0,1)')))
        text='s="'+('a'*4096)+'"\n'
        with self.assertRaisesRegex(OpenPineError,'before allocation'):self.session.compile(code(6,text+request(6,tf='str.substring(s+str.tostring(0),0,1)')))
    def test_runtime_budget_is_shared_by_nested_calls_and_resets_per_bar(self):
        from packages.marketdata import read_bars
        from tools.specification import ROOT
        p=self.session.compile(code(6,'f(x) => str.length(str.tostring(x))\nplot(f(close))\n'))
        result=self.session.execute(p,data=read_bars(ROOT/'examples/scalar-targets/b1.json'))
        self.assertEqual(result.outputs[0].values,(3,)*8)
    def test_generated_profile_and_independent_corpus_match_pinned_artifacts(self):
        from tools.specification import ROOT,read_json
        self.assertEqual(profile(),read_json(ROOT/'spec/scalar-targets-profile.json'))
        for folder,rows in (('examples/scalar-targets',examples()),('conformance/scalar-targets',corpus())):
            for name,raw in rows.items():self.assertEqual((ROOT/folder/name).read_bytes(),raw)
    def test_runtime_nested_call_work_limit_rejects_before_output_publication(self):
        from packages.marketdata import read_bars
        from tools.specification import ROOT
        nested = 'f('*8 + 's' + ')'*8
        text='f(x) => str.replace_all(x,"aaaaaaaaaa","aaaaaaaaaa")\ns="'+('a'*40_000)+'"\n'
        text+=f'plot(str.length({nested}))\n'
        p=self.session.compile(code(6,text))
        with self.assertRaisesRegex(OpenPineError,'work budget') as caught:self.session.execute(p,data=read_bars(ROOT/'examples/scalar-targets/b1.json'))
        self.assertEqual(caught.exception.diagnostic.code,'SCALAR_LIMIT')

if __name__=='__main__':unittest.main()
