"""Early strategies. Source → typed IR → broker including checkpoint replay."""
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.economics import EconomicsSettings
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.environment import source_policy
from packages.execution.session import Session
from tests.test_risk import data, DAY, FLAT
from tests.test_trading_strategy import market, script


class EarlyStrategyContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.settings = EconomicsSettings("1", "1")

    def wire(self, code):
        return import_program(loads(canonical(export_program(self.session.compile(code)))))

    def execute(self, code, candles):
        return self.session.execute(self.wire(code), data=candles, broker_settings=self.settings)

    def test_negative_header_budget_preserves_profile_diagnostic(self):
        from tools.economics_fixtures import source
        for version in (1, 2):
            for expression in ('-1', '5-6'):
                code = source(version, 'cash').replace('default_qty_value=100', 'default_qty_value='+expression)
                with self.subTest(version=version, expression=expression), self.assertRaises(OpenPineError) as err:
                    self.session.compile(code)
                diagnostic = err.exception.diagnostic
                self.assertEqual((diagnostic.category, diagnostic.code), ('PROFILE_UNCOVERED', 'STRATEGY_PROFILE'))

    def test_header_constants_and_partial_reservations(self):
        for v, side in [(1, "true"), (2, "strategy.long")]:
            code = f'''//@version={v}
strategy("Reserve", initial_capital=500*2, pyramiding=1+1, default_qty_value=2+2)
if bar_index==0
    strategy.entry("L",{side})
    strategy.exit("A","L",2,profit=5)
    strategy.exit("B","L",profit=15)
plot(strategy.position_size)
plot(strategy.equity)
'''
            result = self.execute(code, market([100,100,105,115,115]))
            self.assertEqual(result.outputs[0].values, (0,4,2,0,0))
            self.assertEqual(result.outputs[1].values, (1000,1000,1020,1040,1040))

    def test_entry_and_order_cap_on_reversal(self):
        for kind, destination in [('entry',-2), ('order',-1)]:
            code = script(2, f'''cap = 1+1
strategy.risk.max_position_size(contracts=cap)
strategy.entry("L",strategy.long,3,when=bar_index==0)
strategy.{kind}("S",strategy.short,3,when=bar_index==1)''')
            result = self.execute(code, market([100,100,100,100]))
            self.assertEqual(result.outputs[0].values, (0,2,destination,destination))

    def test_peak_threshold_cancel_liquidate_and_reset(self):
        candles = data([FLAT, FLAT, (110,111,109,110), (100,101,99,100), FLAT, FLAT],
                       [0,60000,120000,180000,DAY,DAY+60000])
        for kind in ('max_drawdown', 'max_intraday_loss'):
            for args, triggered in [('value=5+5,type=strategy.cash',True),
                                    ('1,strategy.percent_of_equity',False)]:
                # The actual loss is 10. The percentage threshold is 10.10
                # from the 1010 peak, not 10 from initial capital.
                source = script(2, f'''strategy.risk.{kind}({args})
strategy.entry("L",strategy.long,1,when=bar_index==0 or bar_index==4)
strategy.order("wait",strategy.long,1,limit=80,when=bar_index==1)''')
                result = self.execute(source, candles)
                halt = result.simulation['statistics']['risk']['halt']
                if not triggered:
                    self.assertIsNone(halt)
                    self.assertEqual(result.outputs[0].values, (0,1,1,1,1,2))
                    continue
                self.assertEqual((halt['reference'], halt['observed'], halt['bar_index']), ('1010','10',3))
                self.assertEqual(halt['permanent'], kind=='max_drawdown')
                self.assertEqual(result.outputs[0].values, (0,1,1,0,0,int(kind=='max_intraday_loss')))
                cancelled = [e for e in result.simulation['events'] if e['kind']=='cancelled']
                self.assertEqual([(e['bar_index'],e['value']['reason']) for e in cancelled], [(3,'risk_halt')])

    def test_deferred_liquidation_survives_checkpoint_and_day_change(self):
        candles = data([FLAT,(100,101,89,90),(85,86,84,85),FLAT],[0,60000,DAY,DAY+60000])
        for rule in ('max_drawdown', 'max_intraday_loss'):
            p = self.wire(script(2, f'''strategy.risk.{rule}(2*5,strategy.cash)
strategy.entry("A",strategy.long,1,when=bar_index==0)'''))
            def driver():
                src = MemorySource(candles)
                return HistoricalDriver(self.session.validate_program(p).prepare(p),src,
                                        simulation_policy=source_policy(p,src,self.settings))
            complete = driver()
            complete.run()
            saved = []
            driver().run(pause_after=2,checkpoint=lambda d:saved.append(loads(canonical(d.checkpoint()))))
            resumed = driver()
            resumed.restore(saved[0])
            self.assertTrue(resumed.simulation.broker.risk.needs_close)
            resumed.run()
            stats = resumed.simulation.broker.statistics()
            self.assertEqual(stats, complete.simulation.broker.statistics())
            self.assertEqual((stats['fills'],stats['equity_exact']), (2,'985'))

    def test_loss_days_constant_and_observed_day_boundary(self):
        candles = data([FLAT,FLAT,(95,96,94,95),FLAT],[0,DAY,2*DAY,5*DAY],'D')
        for count in (1,2):
            code = script(2, f'''strategy.risk.max_cons_loss_days(count={count}+0)
strategy.entry("A",strategy.long,1,when=bar_index==0)
strategy.close("A",when=bar_index==1)''')
            halt = self.execute(code,candles).simulation['statistics']['risk']['halt']
            self.assertEqual(halt and halt['bar_index'], 3 if count==1 else None)

    def test_risk_const_excludes_inputs_series_and_invalid_results(self):
        for rule in ('max_drawdown','max_intraday_loss','max_position_size','max_cons_loss_days'):
            unit = ',strategy.cash' if rule in ('max_drawdown','max_intraday_loss') else ''
            for value in ('input(2)', 'bar_index', '1-2', '1/0'):
                with self.subTest(rule=rule,value=value):
                    code = script(2,f'strategy.risk.{rule}({value}{unit})')
                    if value == 'input(2)' and rule in ('max_position_size','max_cons_loss_days'):
                        self.session.compile(code)
                    else:
                        with self.assertRaises(OpenPineError):
                            self.session.compile(code)

    def test_loss_signatures_match_across_the_archive_gap(self):
        import json
        from packages.contracts.risk import risk_apis
        from tools.specification import ROOT

        ref = ROOT/'spec/bundles/pine-spec-20261020.1/reference'
        records = {v:json.loads((ref/f'v{v}.json').read_bytes())['entries'] for v in (1,2,3)}
        review = json.loads((ROOT/'spec/reviews/pine-review-20261215.6/review.json').read_bytes())
        for entries in records.values():
            self.assertTrue({'strategy.cash','strategy.percent_of_equity'} <= {r['name'] for r in entries})
        api = {name:params for name, _, params in risk_apis(2)}
        for name in ('strategy.risk.max_drawdown','strategy.risk.max_intraday_loss'):
            params = api[name]
            earlier = review['entries']['wiki:v2:functions:'+name]['rules']
            rule, = [item for item in earlier if item['rule']=='repository.spring_loss']
            self.assertEqual(rule['status'],'ARCHIVED')
            self.assertIn('value (Float)',rule['claim'])
            self.assertIn('type (String)',rule['claim'])
            later, = [row for row in records[3] if row['name']==name]
            self.assertEqual([(p['name'],p['type_spellings']) for p in later['parameters']],
                             [(key,[base]) for key,base,_,default in params if default is None])
