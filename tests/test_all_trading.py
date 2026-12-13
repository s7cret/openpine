"""Launch-time collateral, contract units and filled lot observations."""
import unittest
from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.trading import BrokerSettings
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.environment import source_policy
from packages.execution.session import Session
from packages.marketdata import data_identity
from packages.storage.trade_index import TradeIndex
from tests.test_trading_strategy import market, script
from tools.performance_fixtures import INSTRUMENT


class AccountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID,trade_history_factory=TradeIndex)

    def wire(self, code):
        return import_program(loads(canonical(export_program(self.session.compile(code)))))

    def test_margin_and_insufficient_funds(self):
        for v in (4,5,6):
            for side,prices,sign in [('long',[100,100,75,75],1),('short',[100,100,125,125],-1)]:
                program=self.wire(script(v,f'''if bar_index==0
    strategy.entry("a",strategy.{side},20)''',f',margin_{side}=50'))
                result=self.session.execute(program,data=market(prices),broker_settings=BrokerSettings('1','1'))
                self.assertEqual(result.outputs[0].values,(0,20*sign,0,0))
                self.assertEqual(result.simulation['statistics']['gross_realized'],'-500')
                self.assertEqual(sum(r['kind']=='margin_call' for r in result.simulation['events']),1)
                result=self.session.execute(program,data=market([101,101,100]))
                self.assertEqual(result.outputs[0].values,(0,0,0))
            with self.assertRaises(OpenPineError):
                self.session.compile(script(v,'plot(close)',',margin_short=-1'))

    def test_pointvalue_fees_and_resume(self):
        for v in (5,6):
            data=market([100,100,105,110])
            program=self.wire(script(v,'''if bar_index==0
    strategy.entry("a",strategy.long,2)
if bar_index==2
    strategy.close("a")
plot(strategy.equity)
plot(strategy.closedtrades.profit(0))''',',margin_long=50,commission_value=1,backtest_fill_limits_assumption=1'))
            def driver():
                src=MemorySource(data)
                src.manifest={'provenance':{'environment':{'schema_version':'openpine.instrument-environment.1',
                     'instrument':dict(INSTRUMENT,pointvalue='5')}}}
                return HistoricalDriver(self.session.validate_program(program).prepare(program),src,
                    simulation_policy=source_policy(program,src),trade_history_factory=TradeIndex)
            saved=[]
            driver().run(pause_after=2,checkpoint=lambda d:saved.append(loads(canonical(d.checkpoint()))))
            resumed=driver()
            resumed.restore(saved[0])
            resumed.run()
            result=resumed.finish(data_identity(data))
            self.assertEqual(result.outputs[0].values,(1000,990,1040,1079))
            self.assertEqual(result.outputs[1].values[-1],79)
            self.assertEqual(result.simulation['statistics']['commission'],'21')

    def test_partial_liquidation_and_independent_price_order(self):
        for v in (4,5,6):
            account=self.wire(script(v,'if bar_index==0\n    strategy.entry("a",strategy.long,20)',',margin_long=50'))
            result=self.session.execute(account,data=market([100,100,95,95]),broker_settings=BrokerSettings('1','1'))
            self.assertEqual(result.outputs[0].values,(0,20,16,16))
            code=self.wire(script(v,'if bar_index==0\n    strategy.entry("far",strategy.long,1,limit=99)\n    strategy.entry("near",strategy.long,1,limit=99.5)',',margin_long=50'))
            result=self.session.execute(code,data=market([100,100,100]))
            self.assertEqual(result.outputs[0].values,(0,2,2))
            self.assertEqual([e['value']['price'] for e in result.simulation['events'] if e['kind']=='fill'],['99.5','99'])

    def test_exit_tracks_first_fill_even_when_earliest_submission_waits(self):
        for v in range(3,7):
            code=script(v,'if bar_index==0\n    strategy.entry("far",strategy.long,1,limit=90)\n    strategy.entry("near",strategy.long,2,limit=99)\n    strategy.exit("all",limit=105)',',close_entries_rule="ANY"')
            result=self.session.execute(self.wire(code),data=market([100,100,105,106]))
            self.assertEqual(result.outputs[0].values,(0,2,0,0))
            self.assertEqual([e['value']['price'] for e in result.simulation['events'] if e['kind']=='fill'],['99','105'])
