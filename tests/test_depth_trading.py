"""Pine launch settings, broker fills and text conversions through restored IR."""
import unittest
from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.trading import BrokerSettings
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from packages.marketdata import read_bars
from tools.depth_batch import family
from tools.specification import ROOT
from tests import test_batch_inputs as samples, test_alerts as alerts
from tests.test_trading_strategy import market, script


class DepthTradingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = read_bars(ROOT/'conformance/ta-windows/bars.json')

    def wire(self, source):
        return import_program(loads(canonical(export_program(self.session.compile(source)))))

    saved = samples.BatchInputTests.saved

    def test_pinned_strings(self):
        count = 0
        for v in range(1,7):
            rows = [r for r in self.session.snapshot.references[v]['entries'] if family(v,r)=='strings']
            count += len(rows)
            scalar = [r for r in rows if not r['name'].startswith(('log.', 'alert'))]
            samples.BatchInputTests.check_scalar(self,v,scalar)
            if v >= 2:
                samples.BatchInputTests.check_alert(self,v,[r for r in rows if r['name'].startswith('alert')])
            if v >= 5:
                logs = [r for r in rows if r['name'].startswith('log.')]
                self.assertEqual(len(logs),3)
                code = '\n'.join(r['name']+'("list {0}",a)' for r in logs)
                program = self.saved(v,'a=array.from(1,2)\n'+code+'\nplot(close)')
                with self.assertLogs('openpine.pine',level='INFO') as records:
                    self.session.execute(program, data=self.data)
                self.assertEqual([(r.levelname, r.getMessage().split(' ',2)[2]) for r in records.records[-3:]],
                                 [(r['name'].split('.')[1].upper(),'"list [1, 2]"') for r in logs])
        self.assertEqual(count,53)

    def test_date_clock_and_collection_text(self):
        for v in (4,5,6):
            body = '''plot(str.format("{0,date,yyyy-MM-dd}T{0,time,HH:mm:ssZ}", 0)=="1970-01-01T00:00:00+0000" ? 1 : 0)
plot(str.format("{0,date,full}", 0)=="Thursday, January 1, 1970" ? 1 : 0)'''
            if v==4:
                body+='''
a=array.new_int(2,7)
plot(tostring(a)=="[7, 7]" ? 1 : 0)'''
            if v>=5:
                body+=r'''
a=array.from(12,34)
m=matrix.new<float>(2,2,1.25)
plot(str.tostring(a)=="[12, 34]" ? 1 : 0)
plot(str.tostring(a,"0.0")=="[12.0, 34.0]" ? 1 : 0)
plot(str.tostring(m,"0.00")=="[1.25, 1.25]\n[1.25, 1.25]" ? 1 : 0)
plot(str.tostring(array.from(true,false))=="[true, false]" ? 1 : 0)
plot(str.tostring(matrix.new<string>(1,2,"A"))=="[A, A]" ? 1 : 0)
plot(str.format_time(0,"EEE MMM d yyyy h:mm a XXX","UTC")=="Thu Jan 1 1970 12:00 AM Z" ? 1 : 0)
plot(str.match("A12 xyz","\\d{2,3}\\s\\w+")=="12 xyz" ? 1 : 0)'''
            result = self.session.execute(self.saved(v,body),data=self.data)
            self.assertTrue(all(o.values==(1,)*4 for o in result.outputs), result.outputs)

    def test_masks_and_constant_alert_choice(self):
        for v in range(1,7):
            name = 'tostring' if v<5 else 'str.tostring'
            body = f'''plot({name}(1234.125,"#,###.00")=="1,234.13" ? 1 : 0)
plot({name}(0.125,"0.0%")=="12.5%" ? 1 : 0)'''
            if v>=4:
                body+='\nflag=true\nalertcondition(close>0,title=flag ? "A" : "B",message="test")'
                body+=f'\nplot({name}(1500000,format.volume)=="1.5M"?1:0)'
                body+=f'\nplot({name}(12.5,format.percent)=="12.50%"?1:0)'
            program=self.saved(v,body)
            result=self.session.execute(program,data=self.data)
            self.assertTrue(all(o.values==(1,)*4 for o in result.outputs))
            if v>=4:
                from packages.contracts.alerts import definitions
                self.assertEqual(definitions(program)[0]['title'],'A')

    def test_fill_observation_formats_live_values(self):
        for v in (4,5,6):
            code=alerts.fill_source(v).replace('"Entry " + '+('tostring' if v==4 else 'str.tostring')+'(close)',
                                                'str.format("Fill {0,number,integer}",close)')
            engine, emitted=alerts.AlertTests.replay(self,code)
            for event in alerts.tape(3):
                engine.apply(event)
            self.assertEqual([row[-1] for row in emitted.rows],['Fill 12','Close 28'])

    def test_risk_inputs_and_aliases_on_one_program(self):
        for v in range(3,7):
            setting='input.int' if v>=5 else 'input'
            message=',alert_message=cap>1 ? "stop" : "guard"' if v>=4 else ''
            body=f'''cap={setting}(1)
size=cap+1
strategy.risk.max_position_size(size)
strategy.risk.allow_entry_in(cap>1 ? strategy.direction.short : strategy.direction.long)
strategy.risk.max_intraday_loss(40+cap,strategy.cash{message})
strategy.risk.max_drawdown(90-cap,strategy.percent_of_equity{message})
strategy.risk.max_intraday_filled_orders(cap+2{message})
strategy.risk.max_cons_loss_days(cap*2{message})
if bar_index==0
    strategy.entry("L",strategy.long,5)'''
            program=self.wire(script(v,body))
            for cap,qty in ((1,2),(2,0),(1,2)):
                result=self.session.execute(program,data=market(),inputs={'cap':cap})
                self.assertEqual(result.outputs[-1].values,(0,qty,qty,qty,qty,qty))
                limits=result.simulation['policy']['limits']
                self.assertEqual(limits['max_cons_loss_days']['value'],cap*2)
                self.assertEqual(limits['max_intraday_filled_orders']['value'],cap+2)
                self.assertEqual(limits['max_intraday_loss']['value'],str(40+cap))
                self.assertEqual(limits['max_drawdown']['value'],str(90-cap))
                if v>=4:
                    self.assertEqual(limits['max_drawdown']['alert_message'],'stop' if cap>1 else 'guard')
            with self.assertRaises(OpenPineError):
                self.session.execute(program,data=market(),inputs={'cap':-1})
            with self.assertRaises(OpenPineError):
                self.session.compile(script(v,'strategy.risk.max_position_size(close)'))

    def test_all_entry_exit_follows_additions_and_restore(self):
        from packages.execution.driver import HistoricalDriver, MemorySource
        from packages.execution.environment import source_policy
        from packages.marketdata import data_identity
        for v in range(3,7):
            program=self.wire(script(v,'''if bar_index==0
    strategy.entry("a",strategy.long,1)
if bar_index==1
    strategy.exit("all",limit=105)
    strategy.entry("b",strategy.long,1)''',',close_entries_rule="ANY"'))
            data=market([100,100,100,105,105])
            def driver():
                src=MemorySource(data)
                return HistoricalDriver(self.session.validate_program(program).prepare(program),src,
                                        simulation_policy=source_policy(program,src))
            saved=[]
            driver().run(pause_after=3, checkpoint=lambda d:saved.append(loads(canonical(d.checkpoint()))))
            resumed=driver()
            resumed.restore(saved[0])
            resumed.run()
            result=resumed.finish(data_identity(data))
            self.assertEqual(result.outputs[0].values,(0,1,2,0,0))
            self.assertEqual(result.simulation['statistics']['gross_realized'],'10')
            self.assertEqual(result,self.session.execute(program,data=data))

    def test_contract_multiplier_without_ledger_orders(self):
        from packages.execution.driver import HistoricalDriver, MemorySource
        from packages.execution.environment import source_policy
        from packages.marketdata import data_identity
        from tools.performance_fixtures import INSTRUMENT
        data=market((100,100))
        src=MemorySource(data)
        src.manifest={'provenance':{'environment':{'schema_version':'openpine.instrument-environment.1',
                     'instrument':dict(INSTRUMENT,pointvalue='5')}}}
        for v in (5,6):
            for mode,size,qty in [('cash',1250,2.5),('fixed',3,3),('percent_of_equity',50,1)]:
                code=f'''//@version={v}
strategy("Quantity",initial_capital=1000,default_qty_type=strategy.{mode},default_qty_value={size})
plot(strategy.default_entry_qty(close))'''
                program=self.wire(code)
                driver=HistoricalDriver(self.session.validate_program(program).prepare(program),src,
                                        simulation_policy=source_policy(program,src))
                driver.run()
                self.assertEqual(driver.finish(data_identity(data)).outputs[0].values,(qty,qty))
                ordered = self.wire(code+'\nstrategy.entry("L",strategy.long)\nplot(strategy.position_size)')
                driver=HistoricalDriver(self.session.validate_program(ordered).prepare(ordered),src,
                                        simulation_policy=source_policy(ordered,src))
                driver.run()
                # The quantity query ignores funding. The v6 broker requires
                # collateral of price * pointvalue * units at execution.
                funded = v==5 or qty*100*5<=1000
                result = driver.finish(data_identity(data))
                self.assertEqual(result.outputs[-1].values,(0,qty if funded else 0))
                rejected = [e for e in result.simulation['events']
                            if e['kind']=='ignored' and e['value']['reason']=='insufficient_margin']
                self.assertEqual(len(rejected),int(not funded))
                if not funded:
                    self.assertEqual(float(rejected[0]['value']['required']),qty*100*5)

    def test_primary_simple_limit_and_no_series_leakage(self):
        for v in (5,6):
            prog=self.wire(script(v,'strategy.risk.max_position_size(timeframe.multiplier+1)\n'
                                  'if bar_index==0\n    strategy.entry("a",strategy.long,5)'))
            self.assertEqual(self.session.execute(prog,data=market()).outputs[0].values[1],2)

    def test_verified_limit_and_multiple_levels(self):
        for v in range(3,7):
            prog=self.wire(script(v,'''if bar_index==0
    strategy.entry("B",strategy.long,1,limit=98)
    strategy.entry("A",strategy.long,1,limit=99)''',',backtest_fill_limits_assumption=1'))
            with self.assertRaises(OpenPineError):
                self.session.execute(prog,data=market())
            data=market([100,100,98,97])
            result=self.session.execute(prog,data=data,broker_settings=BrokerSettings('1'))
            self.assertEqual(result.outputs[0].values,(0,0,2,2))
            self.assertEqual([e['value']['price'] for e in result.simulation['events'] if e['kind']=='fill'],['99','98'])
            # Both levels touched strictly inside the same candle.
            from dataclasses import replace
            data=replace(data,bars=(data.bars[0],replace(data.bars[1],low=96.)))
            result=self.session.execute(prog,data=data,broker_settings=BrokerSettings('1'))
            self.assertEqual(result.outputs[0].values,(0,2))
            self.assertEqual([e['value']['price'] for e in result.simulation['events'] if e['kind']=='fill'],['99','98'])
