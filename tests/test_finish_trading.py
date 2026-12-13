"""Execution order and margin observations after the wire boundary."""
from dataclasses import replace
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID
from packages.contracts.script_operations import header_history
from packages.contracts.trading import BrokerSettings
from packages.contracts.wire import canonical, loads
from packages.execution.driver import MemorySource
from packages.marketdata import data_identity
from tests.test_trading_data import SavedSession
from tests.test_trading_strategy import market, script


class PathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = SavedSession(profile_id=HISTORICAL_PROFILE_ID)

    def test_strategy_history_and_settings(self):
        for v in range(3,7):
            extra = ',max_bars_back=3'
            if v >= 4:
                extra += ',margin_long=50,precision=2'
            if v >= 5:
                extra += ',dynamic_requests=true'
            code = self.session.compile(script(v,'plot(close[1])',extra))
            self.assertEqual(header_history(code.statements[0]),3)
            self.assertEqual(self.session.execute(code,data=market()).outputs[0].values,
                             (None,100.,100.,110.,110.,105.))

    def test_pending_global_exit_rebinds_to_actual_direction_on_resume(self):
        for v in range(3,7):
            for first,second,price,target,sign in [('long','short',110,95,-1),('short','long',90,105,1)]:
                code = self.session.compile(script(v,f'''if bar_index==0
    strategy.entry("far",strategy.{first},1,stop={price})
    strategy.entry("near",strategy.{second},2)
    strategy.exit("any",limit={target})''',',close_entries_rule="ANY"'))
                data = market([100,100,target,target])
                def driver():
                    return self.session.stream_driver(code,MemorySource(data),None)
                saved=[]
                driver().run(pause_after=1,checkpoint=lambda d:saved.append(loads(canonical(d.checkpoint()))))
                resumed=driver()
                resumed.restore(saved[0])
                resumed.run()
                result=resumed.finish(data_identity(data))
                self.assertEqual(result.outputs[0].values,(0,2*sign,0,0))
                self.assertEqual(result,self.session.execute(code,data=data))

    def test_two_legs_and_price_priority(self):
        for v in range(3,7):
            for command in ('entry','order'):
                code=self.session.compile(script(v,f'''if bar_index==0
    strategy.{command}("upper",strategy.long,1,stop=101)
    strategy.{command}("lower",strategy.long,1,limit=99)'''))
                data=market([100,100,100])
                for high,low,expected in [(103,99,['99','101']),(101,97,['101','99'])]:
                    bars=list(data.bars)
                    bars[1]=replace(bars[1],high=float(high),low=float(low))
                    result=self.session.execute(code,data=replace(data,bars=tuple(bars)))
                    self.assertEqual([e['value']['price'] for e in result.simulation['events']
                                      if e['kind']=='fill'],expected)

    def test_intrabar_shortfall_even_when_close_recovers(self):
        for v in (4,5,6):
            code=self.session.compile(script(v,'if bar_index==0\n    strategy.entry("L",strategy.long,20)',
                                             ',margin_long=50'))
            data=market([100,100,100])
            bars=list(data.bars)
            bars[1]=replace(bars[1],low=95.)
            result=self.session.execute(code,data=replace(data,bars=tuple(bars)),broker_settings=BrokerSettings('1','1'))
            self.assertEqual(result.outputs[0].values,(0,16,16))
            self.assertEqual([e['value']['basis'] for e in result.simulation['events']
                              if e['kind']=='margin_call'],['second_extreme'])

    def test_margin_and_bracket_use_same_path(self):
        for v in (4,5,6):
            code=self.session.compile(script(v,'''if bar_index==0
    strategy.entry("L",strategy.long,20)
    strategy.exit("X","L",limit=102)''',',margin_long=50'))
            data=market([100,100,100])
            for high,low,calls in [(102.,95.,0),(106.,95.,1)]:
                bars=list(data.bars)
                bars[1]=replace(bars[1],low=low,high=high)
                result=self.session.execute(code,data=replace(data,bars=tuple(bars)),broker_settings=BrokerSettings('1','1'))
                self.assertEqual(sum(r['kind']=='margin_call' for r in result.simulation['events']),calls)
                self.assertEqual(result.outputs[0].values,(0,0,0))

    def test_numeric_alert_evaluated_on_fill(self):
        from tests import test_alerts
        test_alerts.AlertTests.setUpClass()
        case=test_alerts.AlertTests()
        engine,alerts=case.replay("""//@version=6
strategy("Fill",default_qty_type=strategy.fixed,process_orders_on_close=true)
if bar_index==0
    strategy.entry("L",strategy.long,alert_message="Fill "+str.tostring(math.avg(close,close+2)))
plot(strategy.equity)
""")
        for event in test_alerts.tape(1):
            engine.apply(event)
        self.assertEqual([r[-1] for r in alerts.rows],['Fill 12'])
