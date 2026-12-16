"""Independent values for the historical indicator and calendar forms."""
import unittest
from dataclasses import replace

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.alerts import definitions
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from packages.marketdata import read_bars
from tools.pivots_fixtures import source
from tools.specification import ROOT
from tests.test_dynamic_windows import rewrite


class HistoricalPrimitives(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = read_bars(ROOT / 'conformance/pivots/bars.json')

    def program(self, body, version=2):
        return import_program(export_program(self.session.compile(source(version, body))))

    def execute(self, body, version=2):
        return self.session.execute(self.program(body, version), data=self.data).outputs

    def test_archive_time_components_and_exchange_zone(self):
        lines = self.execute('''y=input(2016)
plot(timestamp("GMT+6",y,1,19,9,30))
plot(timestamp("GMT+5:30",2016,1,19,9,30))
plot(timestamp(2016,1,19,9,30))
plot(timestamp(syminfo.timezone,2016,1,19,9,30))
plot(timestamp("Europe/Moscow",2016,1,19,9,30))''')
        # 03:30, 04:00, 09:30, 09:30 and 06:30 UTC.
        for line, value in zip(lines, (1453174200000, 1453176000000, 1453195800000,
                                       1453195800000, 1453185000000), strict=True):
            self.assertEqual(line.values, (value,) * 8)

    def test_strict_wall_time_and_separate_numeric_extension(self):
        for args, code in [('1,1,0,0,1', 'CALENDAR_ZONE_SECONDS'),
                           ('3,10,2,30', 'TIMESTAMP_NONEXISTENT'),
                           ('11,3,1,30', 'TIMESTAMP_AMBIGUOUS')]:
            with self.assertRaises(OpenPineError) as caught:
                self.execute(f'plot(timestamp("America/New_York",2024,{args}))')
            self.assertEqual(caught.exception.diagnostic.code, code)
        self.assertEqual(self.execute('plot(timestamp(2024,1,1,0,0,1))')[0].values,
                         (1704067201000,) * 8)
        with self.assertRaises(OpenPineError):
            self.program('plot(syminfo.timezone=="UTC"?1:0)', 1)

    def test_zone_ir_rejects_an_explicit_second(self):
        def corrupt(node):
            if getattr(node, 'operation', '') == 'environment.timestamp_zone':
                second = replace(node.arguments[-1], origin=node.arguments[0].origin)
                return replace(node, arguments=(*node.arguments[:-1], second))
            return node

        p = self.program('plot(timestamp("GMT+6",2016,1,19,9,30))')
        with self.assertRaises(OpenPineError) as caught:
            self.session.validate_program(rewrite(p, corrupt))
        self.assertEqual(caught.exception.diagnostic.code, 'IR_CALENDAR_DEFAULT')

    def test_two_series_cross_equal_plateaus_and_missing_history(self):
        # Offsets relative to 7 on the fixture are -3,+2,+1,-4,0,0,-5,+1.
        lines = self.execute('''base=close*0+7
plot(crossover(close,base)?1:0)
plot(crossunder(close,base)?1:0)
plot(crossover(base,close)?1:0)
plot(crossunder(close[1],base)?1:0)''')
        self.assertEqual([x.values for x in lines], [
            (0,1,0,0,0,0,0,1), (0,0,0,1,0,0,1,0),
            (0,0,0,1,0,0,1,0), (0,0,0,0,1,0,0,1)])
        for name in ('crossover','crossunder'):
            with self.assertRaises(OpenPineError):
                self.program(f'plot({name}(close)?1:0)')

    def test_color_endpoints_and_branch_selection(self):
        chosen, = self.execute('''c=close>7?color(#123456,0):color(#654321,100)
plot(close,color=c)''')
        self.assertEqual(chosen.colors, tuple('#123456FF' if x > 7 else '#65432100'
                                               for x in (4,9,8,3,7,7,2,8)))

    def test_independent_condition_metadata_and_const_text(self):
        body = '''alertcondition(close>open,title="Up",message="Reversal")
alertcondition(close<open,title="Down",message="Reversal")
alertcondition(close==open)
plot(close)'''
        self.assertEqual([(x['title'],x['message']) for x in definitions(self.program(body))],
                         [('Up','Reversal'),('Down','Reversal'),('Alert','')])
        self.assertEqual(definitions(self.session.compile('//@version=2\nstrategy("S")\n'+body)), [])
        for bad in ['alertcondition()', 'alertcondition(true,close>open?"a":"b")',
                    'alertcondition(true,"M",close>open?"a":"b")']:
            with self.assertRaises(OpenPineError):
                self.program(bad+'\nplot(close)')
