"""Independent values for the last 100 collection and 37 text contracts."""
from collections import Counter
from itertools import batched
import unittest

from packages.contracts import OpenPineError
from packages.contracts.alerts import CONDITION_TEMPLATE_PROFILE
from packages.contracts.scalar_functions import ScalarBudget, ScalarError, invoke
from packages.contracts.string_match import PatternError, search
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.marketdata import read_bars
from tools.all_batch import family
from tools.all_coll import gap
from tools.specification import ROOT
from tools.tick_price_fixtures import instrument
from tests import test_trading_collections as probes, test_batch_inputs as samples, test_alerts as alerts


class Collections(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        probes.TradingCollectionTests.setUpClass()
        cls.session = probes.TradingCollectionTests.session
        cls.data = probes.TradingCollectionTests.data

    def program(self, version, body):
        header = 'study' if version == 4 else 'indicator'
        source = f'//@version={version}\n{header}("Collections")\n{body}\n'
        return import_program(loads(canonical(export_program(self.session.compile(source)))))

    check = probes.TradingCollectionTests.check
    reject = probes.TradingCollectionTests.reject

    def test_collection_contracts(self):
        counts = Counter()
        full = Counter()
        for v in (4, 5, 6):
            rows = [r for r in self.session.snapshot.references[v]['entries'] if family(v, r) == 'coll']
            for batch in batched(rows, 16):
                body = '' if v == 4 else 'type Item\n    int key\n'
                expected = []
                for i, row in enumerate(batch):
                    namespace, op = row['name'].split('.', 1)
                    counts[namespace] += 1
                    reason = gap(v, row)
                    self.assertTrue(reason is None or reason.strip())
                    full[namespace] += int(reason is None)
                    probe = {'array':probes.array_probe, 'matrix':probes.matrix_probe}[namespace]
                    code, value = probe(v, op, row['result_type_spellings'][0], int(row['entry_id'].split(':')[-1]))
                    setup, _, expr = code.replace('@', str(i)).rpartition('\n')
                    body += f'{setup}\nplot({expr})\n'
                    expected.append((row['entry_id'], value))
                self.check(v, body, expected)
        self.assertEqual(counts, {'array':55, 'matrix':45})
        self.assertEqual(full, {'array':55, 'matrix':27})

    def test_integer_result_selection_and_rounding(self):
        self.check(4, """
a=array.from(-3,-8)
int v=array.avg(a)
plot(v)
plot(array.avg(a))
""", [('integer',-5), ('float',-5.5)])
        self.reject(4, 'int x=array.avg(array.from(2.,3.))', 'ASSIGNMENT_TYPE')
        for v in (4,5,6):
            self.check(v, """
a=array.new_int(4)
array.set(a,0,-8)
array.set(a,2,-3)
plot(array.median(a))
plot(array.stdev(a))
plot(array.variance(a))
plot(array.get(array.standardize(a),2))
plot(na(array.get(array.standardize(array.from(7,7)),1)) ? 1 : 0)
b=array.from(1.,3.,5.,8.)
plot(array.covariance(a,b))
""", list(enumerate([-5,2,6,1,1,5.])))
            self.reject(v, 'array.covariance(array.from(1),array.from(1,2))', 'ARRAY_SIZE')

    def test_mixed_matrix_scalar_exact_before_cast(self):
        for v in (5,6):
            self.check(v, """
a=matrix.new<int>()
a.add_row(array_id=array.from(-7,7,9007199254740993))
matrix<int> b=a.sum(0.75)
matrix<int> c=a.diff(0.75)
matrix<int> d=a.mult(0.5)
plot(b.get(0,0))
plot(b.get(0,2))
plot(c.get(0,1))
plot(c.get(0,2))
plot(d.get(0,0))
plot(a.mult(0.5).get(0,0))
plot(a.get(0,0))
""", list(enumerate([-6,9007199254740993,6,9007199254740992,-3,-3.5,-7])))
            for expr in ('matrix.new<float>(1,1,1.).sum(0.1)',
                         'matrix.new<int>(1,1,1).mult(matrix.new<float>(1,1,1.))'):
                self.reject(v,'matrix<int> z='+expr,'ASSIGNMENT_TYPE')
            self.reject(v,'matrix<int> z=matrix.new<int>(1,1,9007199254740992).mult(1024.)','MATRIX_NUMERIC')

    def test_integral_coefficients_before_power_and_pseudoinverse(self):
        for v in (5,6):
            self.check(v, """
n=9007199254740992
a=matrix.new<int>()
a.add_row(array_id=array.from(n,n+1))
a.add_row(array_id=array.from(n+1,n+2))
matrix<float> b=a.pinv()
matrix<float> c=a.pow(-1)
matrix<float> d=a.pow(0)
matrix<float> f=a.pow(1)
plot(b.get(0,0))
plot(c.get(0,0))
plot(b.get(1,1))
plot(d.get(1,1))
plot(f.get(1,1))
plot(a.rank())
q=matrix.new<int>(2,2,1)
matrix<float> x=q.pinv()
plot(math.abs(x.get(1,0)-0.25)<1e-12 ? 1 : 0)
plot(q.rank())
a.set(0,0,na)
matrix<float> y=a.pinv()
plot(na(y.get(1,1)) ? 1 : 0)
""", list(enumerate([-9007199254740994.,-9007199254740994.,-9007199254740992.,1.,9007199254740994.,2,1,1,1])))

    def test_nested_windows_follow_root_indices(self):
        for v in (4,5,6):
            body = """a=array.from(1,2,3,4,5)
b=array.slice(a,1,5)
c=array.slice(b,1,4)
array.shift(a)
"""
            self.reject(v, body+'array.size(c)', 'ARRAY_SLICE_BOUNDS')
            self.check(v, body+"""
array.push(a,9)
plot(array.get(c,0))
plot(array.get(c,2))
array.set(c,1,8)
plot(array.get(b,2))
plot(array.get(a,3))
array.push(c,7)
plot(array.get(a,5))
plot(array.size(b))
""", list(enumerate([4,9,8,8,7,4])))

    def test_statistics_and_order_on_degenerate_inputs(self):
        for v in (4,5,6):
            self.check(v, """
a=array.new_float(3,na)
plot(array.size(array.standardize(a)))
plot(na(array.covariance(a,a)) ? 1 : 0)
plot(na(array.join(a,",")) ? 1 : 0)
plot(array.join(array.from(2.,0.125,-1.25),"/")=="2/0.125/-1.25" ? 1 : 0)
x=array.from("б","a","","a")
array.push(x,na)
array.sort(x)
plot(array.get(x,2)=="б" ? 1 : 0)
plot(array.indexof(x,""))
plot(array.lastindexof(x,na))
plot(array.includes(x,na) ? 1 : 0)
""", list(enumerate([0,1,1,1,1,3,4,1])))
        for v in (5,6):
            self.check(v, """
a=array.from(-7,na,-4,-1)
plot(na(a.mode()) ? 1 : 0)
plot(a.percentile_linear_interpolation(25))
plot(a.percentile_linear_interpolation(0))
plot(a.percentile_linear_interpolation(100))
plot(a.percentrank(2))
plot(na(a.percentrank(1)) ? 1 : 0)
plot(array.from(3.,1.,3.,1.).mode())
plot(array.from(2.,na,6.,10.).percentile_linear_interpolation(12.5))
plot(array.from("", "x","x","a").sort_indices().get(1))
""", list(enumerate([1,-5,-7,-1,66,1,1.,3.,1])))

    def test_matrix_order_equal_keys_and_missing(self):
        for v in (5,6):
            self.check(v, """
m=matrix.new<int>()
m.add_row(array_id=array.from(na,0))
m.add_row(array_id=array.from(3,1))
m.add_row(array_id=array.from(1,2))
m.add_row(array_id=array.from(3,3))
m.sort()
plot(m.get(0,1))
plot(m.get(1,1))
plot(m.get(2,1))
plot(m.get(3,1))
m.sort(order=order.descending)
plot(m.get(0,1))
plot(m.get(1,1))
plot(m.get(2,1))
plot(m.get(3,1))
""", list(enumerate([2,1,3,0,0,1,3,2])))

    def test_scale_and_repeated_roots(self):
        for v in (5,6):
            self.check(v, """
m=matrix.new<float>()
m.add_row(array_id=array.from(1e200,1e-200))
m.add_row(array_id=array.from(1e200,0.))
plot(m.rank())
m.set(1,1,1e-200)
plot(m.rank())
q=matrix.new<int>(3,3,1)
plot(q.eigenvectors().rank())
plot(math.abs(q.eigenvalues().get(2)) < 1e-12 ? 0 : 1)
plot(q.pow(0).is_identity() ? 1 : 0)
plot(q.pow(3).get(1,1))
b=matrix.new<int>()
b.add_row(array_id=array.from(na,-5))
b.add_row(array_id=array.from(-2,na))
plot(b.avg())
plot(b.median())
c=matrix.new<float>(2,2,na)
plot(na(c.avg()) ? 1 : 0)
c.set(1,1,0.125)
plot(c.avg())
""", list(enumerate([2,1,3,0,1,9,-3,-3,1,0.125])))
            self.check(v,'plot(matrix.new<int>(1,1,2).pinv().get(0,0))',[(0,0.5)])
            self.reject(v,'matrix.new<int>(1,1,2).pow(-1)','MATRIX_FRACTIONAL')
            self.check(v,'a=matrix.new<float>(2,2,0.)\na.set(0,1,1.)\na.set(1,0,-1.)\nplot(a.eigenvalues().get(0))',[(0,0.)])

    def test_reference_identity_and_search_buckets(self):
        for v in (5,6):
            self.check(v, """
type Entry
    int k
x=Entry.new(42)
y=Entry.new(42)
z=Entry.new(42)
a=array.from(x,y,x)
a.push(na)
x.k:=43
plot(a.includes(z) ? 1 : 0)
plot(a.indexof(y))
plot(a.lastindexof(x))
plot(a.indexof(na))
plot(a.lastindexof(na))
plot(a.includes(na) ? 1 : 0)
plot(array.new_linefill().size())
plot(array.new_linefill(2).lastindexof(na))
b=array.from(1,1,3)
plot(b.binary_search_leftmost(-2))
plot(b.binary_search_rightmost(4))
""", list(enumerate([0,1,2,3,3,1,0,1,0,3])))
        self.check(6, """
type Item
    int rank
    string key
a=array.from(Item.new(0,"Я"),Item.new(1,"A"),Item.new(2,"A"),Item.new(3,""))
a.sort(sort_field="key")
plot(a.binary_search("Я",sort_field=1))
plot(a.binary_search_leftmost("A",sort_field=1))
plot(a.binary_search_rightmost("A",sort_field="key"))
plot(a.binary_search("",sort_field="key"))
""", list(enumerate([2,0,1,3])))

    def test_empty_axes_insert_and_default_removal(self):
        for v in (5,6):
            self.check(v, """
m=matrix.new<int>(0,2)
m.add_row(array_id=array.from(4,5))
m.add_row(0,array.from(1,2))
plot(m.get(0,1))
plot(m.remove_row().get(0))
plot(m.remove_row().get(0))
plot(m.columns())
n=matrix.new<int>(2,0)
n.add_col(array_id=array.from(4,5))
n.add_col(0,array.from(1,2))
plot(n.get(1,0))
plot(n.remove_col().get(0))
plot(n.remove_col().get(0))
plot(n.rows())
""", list(enumerate([2,4,1,2]*2)))


class Text(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        alerts.AlertTests.setUpClass()
        cls.session = alerts.AlertTests.session
        cls.data = read_bars(ROOT/'conformance/ta-windows/bars.json')

    saved = samples.BatchInputTests.saved
    replay = alerts.AlertTests.replay

    def test_string_contracts(self):
        count = full = 0
        for v in range(2,7):
            rows = [r for r in self.session.snapshot.references[v]['entries'] if family(v,r)=='str']
            count += len(rows)
            for row in rows:
                reason = gap(v, row)
                self.assertTrue(reason is None or reason.strip())
                full += int(reason is None)
            scalar = [r for r in rows if not r['name'].startswith('alert')]
            if scalar:
                samples.BatchInputTests.check_scalar(self,v,scalar)
            samples.BatchInputTests.check_alert(self,v,[r for r in rows if r['name'].startswith('alert')])
        self.assertEqual((count,full),(37,23))

    def plots(self, v, body):
        result = self.session.execute(self.saved(v,body),data=self.data)
        self.assertTrue(result.outputs)
        for out in result.outputs:
            self.assertEqual(set(out.values),{1},out)

    def test_array_formatting_uses_mask_per_element(self):
        for v in (4,5,6):
            self.plots(v, """
a=array.from(1234.125,0.5,-2.5)
b=array.slice(a,1,3)
plot(str.format("{0,number,0000,000.00} {1}",a,true)=="[0,001,234.13, 0,000,000.50, -0,000,002.50] true" ? 1 : 0)
plot(str.format("{0,number,percent}/{0}",b)=="[50%, -250%]/[0.5, -2.5]" ? 1 : 0)
plot(str.format("{0,date,yyyy-MM-dd}",array.from(0,86400000))=="[1970-01-01, 1970-01-02]" ? 1 : 0)
plot(str.format("{0,date,'{'yyyy'}'}",0)=="{1970}" ? 1 : 0)
plot(str.format("{0} '}'",array.from("a","b"))=="[a, b] }" ? 1 : 0)
plot(str.format("{0}",array.new_int(2))=="[NaN, NaN]" ? 1 : 0)
""")

    def test_versioned_braces_and_long_scripts(self):
        for v in (4,5):
            with self.assertRaises(OpenPineError) as error:
                self.session.execute(self.saved(v,'plot(str.format("}{0}",1)=="}1" ? 1 : 0)'),data=self.data)
            self.assertEqual(error.exception.diagnostic.code, 'STRING_FORMAT')
        self.plots(6,'plot(str.format("}{0}",1)=="}1" ? 1 : 0)')
        for v in (5,6):
            self.plots(v, """
s=str.repeat("a",5000)
plot(str.length(str.format("X{0}",s))==5001 ? 1 : 0)
plot(str.length(str.match(s,"a+"))==5000 ? 1 : 0)
plot(str.format("{0,number,0.000000000000}",1.25)=="1.250000000000" ? 1 : 0)
""")

    def test_local_weeks_and_clock_labels(self):
        for v in (5,6):
            self.plots(v, """
plot(str.format_time(0,"DD DDD w ww W zzzz","UTC")=="01 001 1 01 1 Coordinated Universal Time" ? 1 : 0)
plot(str.format_time(0,"DD W zzzz","America/New_York")=="365 5 Eastern Standard Time" ? 1 : 0)
plot(str.format_time(1593561600000,"DD W zzzz","America/New_York")=="182 5 Eastern Daylight Time" ? 1 : 0)
""")

    def test_archived_text_boundaries(self):
        self.assertEqual(invoke('scalar.trim', ('\x13\u0086x\x14y\u2002\x7f',), version=5, script=True), 'x\x14y')
        self.assertEqual(invoke('scalar.trim', ('\u200bx\u200b',), version=5, script=True), '\u200bx\u200b')
        self.plots(4, """
plot(tonumber("-1.25e2")==-125. ? 1 : 0)
plot(na(tonumber("1 2")) ? 1 : 0)
""")
        self.plots(5, r"""
plot(str.trim("\t a \n")=="a" ? 1 : 0)
plot(str.trim(string(na))=="" ? 1 : 0)
plot(str.tonumber("-.75e1")==-7.5 ? 1 : 0)
plot(na(str.tonumber("1e9999")) ? 1 : 0)
plot(str.pos("😃а😃а","а")==1 ? 1 : 0)
plot(na(str.pos("x",string(na))) ? 1 : 0)
plot(str.pos("","")==0 ? 1 : 0)
plot(str.substring("a😊b",1,2)=="😊" ? 1 : 0)
plot(str.substring("a😊b",3)=="" ? 1 : 0)
plot(na(str.substring("a",0,int(na))) ? 1 : 0)
""")
        with self.assertRaises(OpenPineError) as error:
            self.session.execute(self.saved(5,'plot(str.length(str.substring("ab",0,3)))'),data=self.data)
        self.assertEqual(error.exception.diagnostic.code, 'SCALAR_LIMIT')

    def test_grouped_alternatives_and_lazy_quantifiers(self):
        for v in (5,6):
            self.plots(v, r"""
plot(str.match("fooABCABCyx","(ABC|xy)+")=="ABCABC" ? 1 : 0)
plot(str.match("abcabc","(?:abc|a){1,2}?")=="abc" ? 1 : 0)
plot(str.match("XABC_ ABC!","\\b(A|BC)+\\b")=="ABC" ? 1 : 0)
plot(str.match("abb","(a|ab)b")=="ab" ? 1 : 0)
plot(str.match("abbb","(ab|a)b+?")=="abb" ? 1 : 0)
""")
        self.assertEqual(search('a'*1000,'(a|aa)*b',ScalarBudget()),'')
        self.assertEqual(search('aaaa','(a?)*',ScalarBudget()),'aaaa')
        for pattern in ('(?=abc',r'(?<1>ab)','(ab','[x-0]'):
            with self.assertRaises(PatternError):
                search('abc',pattern,ScalarBudget())
        with self.assertRaises(ScalarError):
            search('a','((a|b){256}){256}',ScalarBudget())

    def test_alert_constants_and_currency_replay(self):
        profile = dict(alert_condition_profile=CONDITION_TEMPLATE_PROFILE)
        source = """//@version=6
indicator("Replay")
a=(1+2)*3==9
s=a ? "FX" : "other"
alertcondition(close>0,s+" report",s+" {{syminfo.basecurrency}}/{{syminfo.currency}}")
plot(close)
"""
        for kind, expected in (('forex','EUR'), ('stock','na')):
            metadata = dict(instrument('0.01'),type=kind,basecurrency='EUR')
            settings = dict(profile,environments={'primary':dict(instrument=metadata,history_last_ms=None)})
            engine, events = self.replay(source,**settings)
            self.assertEqual(engine.status()['alerts']['conditions'][0]['title'],'FX report')
            tape = list(alerts.tape(1))
            for event in tape[:-1]:
                engine.apply(event)
            resumed, after = self.replay(source,**settings)
            resumed.restore(loads(canonical(engine.checkpoint())))
            resumed.apply(tape[-1])
            self.assertEqual([x[-1] for x in events.rows + after.rows],[f'FX {expected}/USD'])
