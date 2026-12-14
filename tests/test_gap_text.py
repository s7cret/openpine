"""Executable boundary oracles for the six remaining text and matrix forms."""
from copy import deepcopy
import unittest

from packages.contracts.scalar_functions import ScalarBudget, ScalarError
from packages.contracts.string_match import PatternError, search
from packages.contracts.wire import canonical, loads
from packages.execution.driver import MemorySource
from tests import test_all_coll as prior


class MatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prior.Collections.setUpClass()
        cls.session = prior.Collections.session
        cls.data = prior.Collections.data

    program = prior.Collections.program
    check = prior.Collections.check
    reject = prior.Collections.reject

    def test_empty_long_axes_survive_transformations(self):
        for v in (5,6):
            self.check(v, """
m=matrix.new<int>(100001,0)
n=matrix.new<int>(columns=100001,rows=0)
a=m.copy()
m.add_row()
m.fill(2)
n.add_col()
plot(m.rows())
plot(n.columns())
plot(a.rows())
plot(a.elements_count())
plot(n.transpose().rows())
plot(m.transpose().columns())
plot(m.row(100001).size())
plot(n.col(100001).size())
plot(m.remove_row().size())
plot(n.remove_col().size())
m.reshape(0,100002)
plot(m.columns())
plot(n.columns())
""",list(enumerate([100002,100002,100001,0,100002,100002,0,0,0,0,100002,100001])))

    def test_int64_axis_limits_and_atomic_growth_preflight(self):
        for v in (5,6):
            self.check(v, """
m=matrix.new<float>(0,9223372036854775807)
t=m.transpose()
plot(t.rows()==9223372036854775807?1:0)
plot(m.col(9223372036854775806).size())
plot(t.rank())
plot(t.pinv().columns()==m.columns()?1:0)
plot(t.submatrix().rows()==t.rows()?1:0)
""",list(enumerate([1,0,0,1,1])))
            for expression in ('m.add_col()', 'm.add_row()', 'm.concat(m)'):
                self.reject(v,'m=matrix.new<int>(9223372036854775807,0)\n'+expression,'MATRIX_SHAPE')
            self.reject(v,'m=matrix.new<string>(0,100001)\nm.add_row()','MATRIX_SHAPE')
            self.reject(v,'m=matrix.new<int>(100001,1)','MATRIX_SHAPE')

    def test_saved_empty_extent_and_invalid_recovery(self):
        for v in (5,6):
            program = self.program(v, """
var m=matrix.new<int>(100001,0)
m.add_row()
plot(m.rows())
""")
            def driver():
                return self.session.stream_driver(program,MemorySource(self.data),None)
            d=driver()
            d.run(pause_after=2,checkpoint=lambda d:None)
            saved=loads(canonical(d.checkpoint()))
            self.assertEqual(d.evaluation.heap.cells,0)
            restored=driver()
            restored.restore(saved)
            restored.run()
            self.assertEqual(list(restored.evaluation.outputs.values())[0][2],[100002,100003,100004,100005])
            state=d.evaluation.checkpoint()
            for key,value in (('rows',2**63), ('columns',1), ('rows',False)):
                corrupt=deepcopy(state)
                obj=next(x for x in corrupt['heap']['objects'] if 'rows' in x)
                self.assertEqual((obj['rows'],obj['columns'],obj['items']),(100003,0,[]))
                obj[key]=value
                with self.assertRaises(ValueError):
                    driver().evaluation.restore(corrupt)


class PatternTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        prior.Text.setUpClass()
        cls.session = prior.Text.session
        cls.data = prior.Text.data

    saved = prior.Text.saved
    plots = prior.Text.plots

    def test_saved_simple_and_series_overloads(self):
        for v in (5,6):
            self.plots(v,r"""
s=input.string("A NASDAQ:AAPL trade")
sym=str.match(s,"[\\w]+:[\\w]+")
plot(sym=="NASDAQ:AAPL"?1:0)
plot(str.match("42 Привет!","\\p{IsCyrillic}+")=="Привет"?1:0)
plot(str.match("abAA","(?i)(?<key>a)\\k<key>")=="AA"?1:0)
line=bar_index%2==0?"USD-１２":"eur-34"
plot(str.match(line,"(?iU)^(usd|eur)-\\d+$")==line?1:0)
p=bar_index%2==0?"\\p{gc=Lu}+":"(?i:e)ur"
plot(str.match(line,p)==(bar_index%2==0?"USD":"eur")?1:0)
plot(str.match(line,"(?U:\\d+)")== (bar_index%2==0?"１２":"34")?1:0)
plot(str.match("[.]","\\Q[.]\\E")=="[.]"?1:0)
""")

    def test_all_unicode_tables_and_boundaries(self):
        from packages.contracts.regex_unicode_data import BLOCKS,SCRIPTS
        for name,prefix in ((BLOCKS,'Block='),(SCRIPTS,'Script=')):
            previous=0
            intervals=[]
            for key,values in name.items():
                self.assertEqual(len(values)%2,0)
                intervals += [(a,b) for a,b in zip(values[::2],values[1::2],strict=True)]
                first,last = chr(values[0]),chr(values[-1]-1)
                self.assertEqual(search(first+last,r'\p{'+prefix+key+'}+',ScalarBudget()),first+last)
            for start,end in sorted(intervals):
                self.assertEqual(start,previous)
                self.assertLess(start,end)
                previous=end
            self.assertEqual(previous,0x110000)

    def test_classes_flags_boundaries_and_priority(self):
        for source,pattern,expected in [
            ('あたし！',r'\p{Script=Hiragana}+','あたし'),
            ('欧元 EUR',r'\p{IsLatin}+','EUR'),
            ('Є!5',r'\p{InBasicLatin}+','!5'),
            ('$😂😃',r'\p{Block=Emoticons}+','😂😃'),
            ('1́😀',r'\p{M}\p{So}','́😀'),
            ('xΓβ',r'\p{Lu}\p{Ll}','Γβ'),
            ('5Σ９',r'[\p{L}&&[^\p{IsLatin}]]\p{Nd}','Σ９'),
            ('qxabc',r'[a-z&&[^a-s]]+','x'),
            ('ΘΞ',r'\P{L}+',''),
            ('９７x2',r'\p{Digit}+','2'),
            ('９７x2',r'(?U)\p{Digit}+','９７'),
            ('１２Ｅa',r'(?U)\p{XDigit}+','１２Ｅa'),
            ('Н_﹏१',r'(?U)\b\w+\b','Н_﹏१'),
            ('١2',r'(?U)\d(?-U)\d','١2'),
            ('1К2',r'(?U:\w+?)(?-U:\d)','1К2'),
            ('Λλ',r'(?i)λλ',''),
            ('Λλ',r'(?iU)(λ)\1','Λλ'),
            ('abcABC',r'(?i)A(?-i)bC',''),
            ('abcABC',r'(?i:A)bc','abc'),
            ('aaaa',r'a++a',''),
            ('aaaa',r'a{1,2}+a','aaa'),
            ('a\r\nB\n',r'(?mi)^b$','B'),
            ('a\r\nB\n',r'(?s)\Aa.+B\Z','a\r\nB'),
            ('a\r\nB\n',r'B\z',''),
            ('a\r\nB\n',r'B$','B'),
            ('a\r\nB\n',r'a.B',''),
            ('a\r\nB\n',r'a\RB','a\r\nB'),
            ('a\u2028b',r'a.b',''),
            ('a\u2028b',r'(?s)a.b','a\u2028b'),
            (' \t\xa0\u3000X',r'\h+\H',' \t\xa0\u3000X'),
            (' 123a123','(?x)[a-f ] 1 2\n3 # note','a123'),
            (' # ',r'(?x)\Q # \E',' # '),
            ('abcd',r'(?x)a [ b - c ]+ d','abcd'),
            ('5a—😀',r'\x61\u2014\x{0001f600}','a—😀'),
            ('a.b',r'\Q.\E','.'), ('\\Q',r'\\Q','\\Q'),
        ]:
            with self.subTest(pattern=pattern):
                self.assertEqual(search(source,pattern,ScalarBudget()),expected)

    def test_rejections_and_limited_work(self):
        for pattern in (r'\p{}',r'\p{Letter}',r'\p{Invalid}',r'\p{InBasic Latin}',
                        r'\p{Is}',r'\p{Script=Missing}',r'\p{L',r'\p',r'\x{110000}',
                        r'\x{}',r'\u12',r'(?z)a',r'(?i:a',r'(?-)',r'[a&&]',r'[\p{L}-a]'):
            with self.subTest(pattern=pattern),self.assertRaises(PatternError):
                search('input',pattern,ScalarBudget())
        for pattern in ('['*65+'a'+']'*65,r'(?Ui)(\w+|\p{L}+)+\1$',r'[\p{L}&&[^\p{IsGreek}]]+'):
            with self.assertRaises(ScalarError):
                search('a'*200,pattern,ScalarBudget(100))
