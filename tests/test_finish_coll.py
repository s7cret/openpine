"""Independent observations for the last matrix, string and alert contracts."""
import unittest
from math import isclose

from packages.contracts import OpenPineError
from packages.contracts.alerts import CONDITION_TEMPLATE_PROFILE, valid_message
from packages.contracts.scalar_functions import ScalarBudget, ScalarError
from packages.contracts.string_match import PatternError, search
from packages.contracts.wire import canonical, loads
from packages.runtime.time_format import zone_names
from packages.runtime.zone_labels import LABELS
from packages.storage.alert_journal import validate_event
from tests import test_alerts as alerts, test_all_coll as previous
from tests import test_batch_inputs as samples, test_trading_collections as probes
from tools.all_batch import family
from tools.all_coll import gap


def remaining(session, version, group):
    return [r for r in session.snapshot.references[version]['entries']
            if family(version, r) == group and gap(version,r) is not None]


class MatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        previous.Collections.setUpClass()
        cls.session = previous.Collections.session
        cls.data = previous.Collections.data

    program = previous.Collections.program
    check = previous.Collections.check
    reject = previous.Collections.reject

    def test_eighteen_saved_matrix_contracts(self):
        for v in (5,6):
            expected = []
            script = 'type Item\n    int key\n'
            for i, row in enumerate(remaining(self.session,v,'coll')):
                code, value = probes.matrix_probe(v,row['name'].split('.')[1],row['result_type_spellings'][0],
                                                  int(row['entry_id'].split(':')[-1]))
                setup, _, expr = code.replace('@', str(i)).rpartition('\n')
                script += f'{setup}\nplot({expr})\n'
                expected.append((row['entry_id'],value))
            self.assertEqual(len(expected),9)
            self.check(v,script,expected)

    def test_fraction_free_rectangles_and_mixed_scale_roots(self):
        for v in (5,6):
            script = """
n=9007199254740992
a=matrix.new<int>()
a.add_row(array_id=array.from(n,n+1,0))
a.add_row(array_id=array.from(n+1,n+2,0))
matrix<float> b=a.pinv()
matrix<float> t=a.transpose().pinv()
plot(b.get(0,0))
plot(b.get(1,0))
plot(t.get(1,1))
plot(b.get(2,1))
q=matrix.new<float>()
q.add_row(array_id=array.from(1e200,1e-200))
q.add_row(array_id=array.from(1e200,0.))
plot(q.eigenvalues().get(0))
plot(q.eigenvalues().get(1))
plot(q.eigenvectors().get(1,0))
plot(q.rank())
i=matrix.new<int>()
i.add_row(array_id=array.from(n,n+1))
i.add_row(array_id=array.from(n+1,n+2))
array<float> roots=i.eigenvalues()
plot(roots.get(0))
plot(roots.get(1))
"""
            result=self.session.execute(self.program(v,script),data=self.data)
            n=2**53
            for line,target in zip(result.outputs,[-float(n+2),float(n+1),-float(n),0.,
                                                  -1e-200,1e200,1.,2.,-1/(2*n+2),2*n+2],strict=True):
                for actual in line.values:
                    self.assertTrue(isclose(actual,target,rel_tol=1e-14),(v,actual,target))

    def test_direction_constant_rank_and_axis_boundary(self):
        for v in (5,6):
            self.check(v,"""
a=matrix.new<float>(2,2,1.)
plot(a.rank())
a.set(0,1,0.)
a.set(1,1,0.)
plot(a.is_stochastic()?1:0)
plot(a.transpose().is_stochastic()?1:0)
a.set(1,0,0.999999999999)
plot(a.is_stochastic()?1:0)
plot(matrix.new<int>(100000,0).rows())
z=matrix.new<float>(2,2,1.)
z.set(0,0,1e200)
z.set(1,1,1e200)
q=z.eigenvectors()
plot(q.rank())
""",list(enumerate([1,1,0,0,100000,2])))
            self.reject(v,'a=matrix.new<int>(100001,0)\na.add_col()','MATRIX_SHAPE')

    def test_cancellation_and_singular_pairs(self):
        for v in (5,6):
            self.check(v,"""
a=matrix.new<float>()
a.add_row(array_id=array.from(100000001.,100000000.))
a.add_row(array_id=array.from(100000000.,99999999.))
plot(a.det())
plot(a.rank())
b=a.inv()
plot(b.get(0,0))
plot(b.get(0,1))
plot(b.get(1,1))
plot(a.mult(b).is_identity()?1:0)
m=matrix.new<int>()
m.add_row(array_id=array.from(0,1,1))
m.add_row(array_id=array.from(0,0,1))
z=m.pinv()
plot(m.mult(z).is_identity()?1:0)
plot(z.mult(m).is_symmetric()?1:0)
plot(z.get(1,1))
plot(matrix.new<float>(0,17).pinv().rows())
""",list(enumerate([-1.,1,-99999999.,100000000.,-100000001.,1,1,1,-1,17])))
            for t in ('float','int'):
                base=f'm=matrix.new<{t}>(2,2,1)\nm.set(1,0,0)\n'
                self.reject(v,base+'m.eigenvectors()','MATRIX_EIGENBASIS')
                self.reject(v,base+'m.set(1,0,-1)\nm.eigenvalues()','MATRIX_COMPLEX')


class TextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        previous.Text.setUpClass()
        cls.session = previous.Text.session
        cls.data = previous.Text.data

    saved = previous.Text.saved
    replay = previous.Text.replay
    plots = previous.Text.plots

    def test_fourteen_saved_text_contracts(self):
        ids = []
        for v in range(2,7):
            rows = remaining(self.session,v,'str')
            ids.extend(r['entry_id'] for r in rows)
            scalar = [r for r in rows if not r['name'].startswith('alert')]
            if scalar:
                samples.BatchInputTests.check_scalar(self,v,scalar)
            samples.BatchInputTests.check_alert(self,v,[r for r in rows if r['name'].startswith('alert')])
        self.assertEqual(len(set(ids)),14)

    def test_zero_width_and_repeated_captures(self):
        for v in (5,6):
            self.plots(v,r"""
s=bar_index>=0?"USD:77;77#":""
plot(str.match(s,"(?<=USD:)(\\d+);\\1(?=#)")=="77;77"?1:0)
plot(str.match("abab","(?=(a.))\\1\\1")=="abab"?1:0)
plot(str.match("aaab","(a+?)\\1")=="aa"?1:0)
plot(str.match("xxA7!","(?<![A-Z])A(?!5)")=="A"?1:0)
plot(str.match("xxA7!","(?<!x)A(?!5)")==""?1:0)
""")
        with self.assertRaises(PatternError):
            search('abb',r'(?<x>a)(?<x>b)',ScalarBudget())
        self.assertEqual(search('aa',r'(?:a|b)\1',ScalarBudget()),'')
        self.assertEqual(search('aa',r'(?<x>a|b)\k<x>',ScalarBudget()),'aa')
        self.assertEqual(search('aa',r'(?>aa|a)a',ScalarBudget()),'')
        with self.assertRaises(ScalarError):
            search('a'*70,r'(a|aa)+\1b',ScalarBudget(400))
        self.assertEqual(search('aaab',r'(a?)*\1b',ScalarBudget()),'aaab')

    def test_all_zone_labels_follow_pinned_identifiers(self):
        self.assertEqual(set(LABELS),zone_names())
        for v in (5,6):
            self.plots(v,"""
plot(str.format_time(1704067200000,"zzzz","Europe/Berlin")=="Central European Standard Time"?1:0)
plot(str.format_time(1719792000000,"zzzz","Europe/Berlin")=="Central European Summer Time"?1:0)
plot(str.format_time(1704067200000,"zzzz","Europe/Dublin")=="Greenwich Mean Time"?1:0)
plot(str.format_time(1719792000000,"zzzz","Europe/Dublin")=="Irish Standard Time"?1:0)
plot(str.format_time(1719792000000,"zzzz","Asia/Kathmandu")=="Nepal Time"?1:0)
plot(str.format_time(1719792000000,"zzzz","Europe/Moscow")=="Moscow Standard Time"?1:0)
plot(str.format_time(1719792000000,"zzzz","Asia/Tokyo")=="Japan Standard Time"?1:0)
""")

    def test_named_and_indexed_marker_and_ohlc_replay(self):
        profile = {'alert_condition_profile':CONDITION_TEMPLATE_PROFILE}
        for v in (4,5,6):
            text = ' '.join('{{plot_'+str(i)+'}}' for i in range(7))+' {{plot("A")}}'
            declaration='study' if v==4 else 'indicator'
            source=f"""//@version={v}
{declaration}("Probe")
alertcondition(true,"Probe",'{text}')
plotshape(close>open,title="S")
plotcandle(open,high,low,close)
plotarrow(-close,title="A")
plot(close+1)
"""
            engine,events=self.replay(source,**profile)
            opened,update,closed=alerts.tape(1)
            engine.apply(opened)
            engine.apply(update)
            self.assertEqual(events.rows,[])
            saved=loads(canonical(engine.checkpoint()))
            restored,after=self.replay(source,**profile)
            restored.restore(saved)
            restored.apply(closed)
            engine.apply(closed)
            self.assertEqual(events.rows,[(2,0,'alertcondition','1 10 11 10 11 -11 12 -11')])
            self.assertEqual(after.rows,events.rows)
            self.assertEqual(restored.checkpoint(),engine.checkpoint())

    def test_large_fill_message(self):
        for v in (5,6):
            text = 'x'*5000
            source = alerts.fill_source(v).replace('"Entry " + str.tostring(close)',f'"{text}"')
            engine,events = self.replay(source)
            for event in alerts.tape(2):
                engine.apply(event)
            self.assertEqual(events.rows,[(3,0,'order_fill',text)])
            validate_event(events.events[0])

    def test_message_size_and_journal_validation(self):
        for v in (5,6):
            text='é'*20480
            source=f'//@version={v}\nindicator("Probe")\nalert(str.repeat("é",20480))\nplot(close)'
            engine,events=self.replay(source)
            for event in alerts.tape(1):
                engine.apply(event)
            self.assertEqual(events.rows,[(0,0,'alert',text)])
            validate_event(events.events[0])
            self.assertFalse(valid_message(text))
            with self.assertRaises(ValueError):
                validate_event(dict(events.events[0],message=text+'a'))
            engine,_=self.replay(source.replace('20480','20481'))
            with self.assertRaises(OpenPineError) as error:
                engine.apply(next(iter(alerts.tape(1))))
            self.assertEqual(error.exception.diagnostic.code,'ALERT_MESSAGE')
