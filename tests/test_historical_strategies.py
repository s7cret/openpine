"""Early Pine strategy controls, executed from serialized programs."""
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.trading import BrokerSettings
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from packages.marketdata import from_payload
from packages.storage.trade_index import TradeIndex
from tests.test_remainder_strategy import FLAT, magnifier
from tests.test_trading_strategy import market, script
from tools.trailing_fixtures import bars


class HistoricalStrategyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID, trade_history_factory=TradeIndex)

    def run_body(self, body, data=None, v=2, **options):
        program = import_program(export_program(self.session.compile(script(v, body))))
        return self.session.execute(program, data=data or market(), broker_settings=BrokerSettings(tick_size='1'),
                                    **options)

    def test_v2_cancel_selective_and_all(self):
        for command, args, expected in [('cancel', '"A",', ['cancel']),
                                        ('cancel_all', '', ['cancel_all', 'cancel_all'])]:
            for predicate in ('bar_index==1', 'when=bar_index==1'):
                body = f'''if bar_index==0
    strategy.order("A",strategy.long,1,limit=90)
    strategy.order("B",strategy.long,1,limit=90)
strategy.{command}({args}{predicate})'''
                result = self.run_body(body, market([100,100,90,90]))
                events = [e for e in result.simulation['events'] if e['kind'] == 'cancelled']
                self.assertEqual([e['value']['reason'] for e in events], expected)
                self.assertEqual([e['bar_index'] for e in events], [1]*len(events))
                self.assertEqual(result.outputs[0].values[-1], 2-len(events))

    def test_v2_close_selective_and_all(self):
        for command, args, remaining in [('close', '"A",', 2), ('close_all', '', 0)]:
            for predicate in ('bar_index==3', 'when=bar_index==3'):
                body = f'''strategy.entry("A",strategy.long,1,when=bar_index==0)
strategy.entry("B",strategy.long,2,when=bar_index==1)
strategy.{command}({args}{predicate})'''
                self.assertEqual(self.run_body(body).outputs[0].values, (0,1,3,3,remaining,remaining))

    def test_v2_close_selects_quantity_before_fifo(self):
        body = '''strategy.entry("A",strategy.long,2,when=bar_index==0)
strategy.entry("B",strategy.long,1,when=bar_index==1)
strategy.close("B",bar_index==3)'''
        result = self.run_body(body)
        self.assertEqual(result.outputs[0].values, (0,2,3,3,2,2))
        trades = [e['value'] for e in result.simulation['events'] if e['kind']=='trade']
        self.assertEqual([t['entry_id'] for t in trades], ['A'])

    def test_v2_omitted_predicate_and_repeated_id(self):
        body = '''strategy.entry("A",strategy.long,1,when=bar_index<2)
if bar_index==2
    strategy.{}'''
        for call in ('close(id="A")', 'close_all()'):
            self.assertEqual(self.run_body(body.format(call)).outputs[0].values, (0,1,2,0,0,0))
        for call in ('cancel(id="A")', 'cancel_all()'):
            source = f'''if bar_index==0
    strategy.order("A",strategy.long,1,limit=90)
    strategy.{call}'''
            result = self.run_body(source, market([100,90,90]))
            self.assertEqual(result.outputs[0].values, (0,0,0))
            self.assertEqual(len([e for e in result.simulation['events'] if e['kind']=='cancelled']), 1)

    def test_v2_reject_misbound_commands(self):
        for command in ('cancel','close'):
            for args in ('()', '(1)', '("A",true,when=false)', '("A",condition=true)',
                         '(id="A",true)', '_all("A")', '_all(true,false)', '_all(when=true,when=false)'):
                with self.subTest(command=command,args=args), self.assertRaises(OpenPineError):
                    self.session.compile(script(2, 'strategy.'+command+args))

    def test_v2_position_limit_applies_to_entry_only(self):
        for command, amount in [('entry',2), ('order',3)]:
            body = f'''strategy.{command}("A",strategy.long,3,when=bar_index==0)
strategy.risk.max_position_size(contracts=2)'''
            self.assertEqual(self.run_body(body).outputs[0].values[1], amount)

    def test_v2_frozen_integer_limits(self):
        for first,second in ((2,4),(4,2)):
            body=f'''k=input({first},title="Cap")
strategy.risk.max_position_size(k)
strategy.risk.max_position_size({second})
strategy.risk.max_cons_loss_days(k)
strategy.entry("A",strategy.long,3,when=bar_index==0)'''
            self.assertEqual(self.run_body(body).outputs[0].values[1],2)

    def test_v2_thresholds(self):
        for kind in ('max_drawdown', 'max_intraday_loss'):
            for unit,value in [('cash',10), ('percent_of_equity',1)]:
                body = f'''strategy.risk.{kind}(value={value},type=strategy.{unit})
strategy.entry("L",strategy.long,1,when=bar_index==0)'''
                for price, halted in ((91, False),(90, True)):
                    result = self.run_body(body, market([100,100,price,price]))
                    halt = result.simulation['statistics']['risk']['halt']
                    self.assertEqual(halt and halt['rule'], kind if halted else None)
        for limit in (1,2):
            data = bars([FLAT, FLAT, (90,90,90,90), FLAT])
            data['timeframe'] = 'D'
            for i, row in enumerate(data['bars']):
                row['time'] = i * 86400000
            body = f'''strategy.risk.max_cons_loss_days(count={limit})
strategy.entry("L",strategy.long,1,when=bar_index==0)
strategy.close("L",bar_index==1)'''
            halt = self.run_body(body,from_payload(data)).simulation['statistics']['risk']['halt']
            self.assertEqual(halt and halt['rule'], 'max_cons_loss_days' if limit==1 else None)

    def test_early_integer_risk_types(self):
        for kind in ('max_position_size','max_cons_loss_days'):
            for arg in ('1.5','2.0','1.0+1.0'):
                with self.subTest(kind=kind,arg=arg), self.assertRaises(OpenPineError):
                    self.session.compile(script(2, f'strategy.risk.{kind}({arg})'))

    def test_v2_malformed_and_duplicate_risk(self):
        for kind, good, bad in [('max_position_size','2','0'),('max_cons_loss_days','2','1.5'),
                                ('max_intraday_loss','10,strategy.cash','101,strategy.percent_of_equity'),
                                ('max_drawdown','10,strategy.cash','10,"unknown"')]:
            decl = f'strategy.risk.{kind}({good})'
            cases = [f'strategy.risk.{kind}({bad})', 'if true\n    '+decl]
            if kind in ('max_position_size','max_cons_loss_days'):
                self.session.compile(script(2,decl+'\n'+decl))
            else:
                cases.append(decl+'\n'+decl)
            for body in cases:
                with self.subTest(kind=kind,body=body), self.assertRaises(OpenPineError):
                    self.session.compile(script(2, body))

    def test_legacy_exit_quantity_and_explicit_capital(self):
        for v, side in ((1,'true'), (2,'strategy.long')):
            body = f'''if bar_index==0
    strategy.entry("L",{side},3)
    strategy.exit("X","L",1,profit=5,loss=12)
plot(strategy.equity)'''
            result = self.run_body(body,v=v)
            self.assertEqual(result.outputs[-1].values, (0,3,2,2,2,2))
            self.assertEqual(result.outputs[0].values[0],1000)

    def test_stop_limit_activation_at_open_versus_during_bar(self):
        for v in range(1,7):
            side = 'true' if v==1 else 'strategy.long'
            for command in ('entry','order'):
                body = f'''if bar_index==0
    strategy.{command}("L",{side},1,stop=105,limit=99)'''
                for opening, expected in ((100,0),(106,1)):
                    data = from_payload(bars([FLAT,(opening,106,98,102),(98,100,97,99)]))
                    self.assertEqual(self.run_body(body,data,v).outputs[0].values, (0,expected,1),
                                     (v,command,opening))

    def test_intrabar_stop_limit_follows_only_remaining_segments(self):
        for v in range(1,7):
            for command in ('entry','order'):
                for long in (True,False):
                    side = ('true' if long else 'false') if v==1 else ('strategy.long' if long else 'strategy.short')
                    stop,limit,sign = (105,95,1) if long else (95,105,-1)
                    body = f'if bar_index==0\n    strategy.{command}("L",{side},1,stop={stop},limit={limit})'
                    for high,low,close,fill in [(106,90,100,1),(110,94,100,0),(110,94,95,1)]:
                        candle=(100,high,low,close) if long else (100,200-low,200-high,200-close)
                        data=from_payload(bars([FLAT,candle,FLAT]))
                        with self.subTest(v=v,cmd=command,side=side,candle=candle):
                            self.assertEqual(self.run_body(body,data,v).outputs[0].values[1],sign*fill)

    def test_early_exit_without_entry(self):
        for v in (1,2):
            side='true' if v==1 else 'strategy.long'
            body=f'if bar_index==0\n    strategy.entry("A",{side},1)\nstrategy.exit("X",profit=1,loss=1)'
            data=from_payload(bars([FLAT,(100,110,99,102),FLAT]))
            result=self.run_body(body,data,v)
            self.assertEqual(result.outputs[0].values,(0,0,0))
            self.assertTrue(any(e['kind']=='trade' for e in result.simulation['events']))

    def test_stop_limit_early_lower_paths(self):
        for v, side in ((1,'true'),(2,'strategy.long')):
            for command in ('entry','order'):
                body = f'''if bar_index==0
    strategy.{command}("L",{side},1,stop=105,limit=99)'''
                parent = bars([FLAT, (100,106,98,102)])
                parent['timeframe'] = '4'
                for row in parent['bars']:
                    row['volume'] = 4.
                    row['time'] *= 4
                for a,b,expected in ((106,98,1),(98,106,0)):
                    lower = bars([FLAT]*4 + [(x,x,x,x) for x in (100,a,b,102)])
                    result = self.run_body(body,from_payload(parent),v,lower_data=from_payload(lower),
                                           magnifier=magnifier())
                    self.assertEqual(result.outputs[0].values,(0,expected))

    def test_v2_desktop_order_arguments(self):
        for command in ('entry','order'):
            for side,sign in (('true',1),('false',-1)):
                limit = 120 if sign==1 else 80
                code = f'strategy.{command}("A",{side},1,{limit},na,"g",strategy.oca.cancel,"note",bar_index==0)'
                code += '\nstrategy.exit("X","A",1,100,na,105,na,na,na,na,na,"","win",bar_index==1)'
                result = self.run_body(code, v=2)
                self.assertEqual(result.outputs[0].values, (0,1,0,0,0,0) if sign==1 else (0,-1,-1,-1,0,0))
            for tail in ('true,"wrong"', '"note",true,false', '"note",true,when=false'):
                with self.assertRaises(OpenPineError):
                    self.run_body(f'strategy.{command}("A",true,1,120,na,"g",strategy.oca.cancel,{tail})', v=2)

    def test_early_multiple_exit_targets(self):
        for v in (1,2):
            for emit,expected in [(1,(0,2,0,0)),(2,(0,2,5,0))]:
                code = f'''strategy.entry("A",true,2,when=bar_index==0)
strategy.entry("B",true,3,when=bar_index==1)
strategy.exit("X",stop=200,when=bar_index=={emit})'''
                result = self.run_body(code, market([100]*4), v=v)
                self.assertEqual(result.outputs[0].values, expected)
                trades = [e['value'] for e in result.simulation['events'] if e['kind']=='trade']
                self.assertEqual([(t['entry_id'],t['quantity']) for t in trades],[('A','2'),('B','3')])

    def test_early_global_trailing_activates_for_both_entries(self):
        body = """strategy.entry("A",true,2,when=bar_index==0)
strategy.entry("B",true,3,when=bar_index==1)
strategy.exit("X",trail_price=1,trail_offset=1,when=bar_index==2)"""
        for v in (1,2):
            result = self.run_body(body,v=v)
            self.assertEqual(result.outputs[0].values, (0,2,5,0,0,0))
            trades = [e['value'] for e in result.simulation['events'] if e['kind']=='trade']
            self.assertEqual([(t['entry_id'],t['quantity']) for t in trades],[('A','2'),('B','3')])

    def test_early_header_caption_overlay_and_pyramiding(self):
        for v in (1,2):
            code = f'''//@version={v}
strategy("Title","Nick",true,2,scale.right,2,initial_capital=1000)
strategy.entry("A",true,1,when=bar_index==0)
strategy.entry("B",true,2,when=bar_index==1)
plot(strategy.position_size)'''
            program = import_program(export_program(self.session.compile(code)))
            result = self.session.execute(program, data=market())
            self.assertEqual(result.declaration.shorttitle, 'Nick')
            self.assertEqual(result.declaration.title, 'Title')
            self.assertTrue(result.declaration.overlay)
            self.assertEqual(result.declaration.chart_scale, 'right')
            self.assertEqual(result.declaration.number_format.declaration.precision, 2)
            self.assertEqual(result.outputs[0].values, (0,1,3,3,3,3))

    def test_early_global_quantity_per_entry_and_fifo(self):
        for v in (1,2):
            code = '''strategy.entry("A",true,2,when=bar_index==0)
strategy.entry("B",true,3,when=bar_index==1)
strategy.exit("X",qty=1,stop=200,when=bar_index==2)'''
            result = self.run_body(code, market([100]*4), v=v)
            self.assertEqual(result.outputs[0].values, (0,2,5,3))
            trades = [e['value'] for e in result.simulation['events'] if e['kind']=='trade']
            self.assertEqual([(t['entry_id'],t['quantity']) for t in trades],[('A','1'),('A','1')])

    def test_fifo_global_exit_remainder_survives_checkpoint(self):
        from packages.contracts.wire import canonical, loads
        from packages.execution.driver import HistoricalDriver, MemorySource
        from packages.execution.environment import source_policy
        from packages.marketdata import data_identity

        data = market([100]*7)
        for v in (1,2):
            for first, last, residual in [('A','B',2), ('B','A',1)]:
                body = f'''strategy.entry("A",true,2,when=bar_index==0)
strategy.entry("B",true,3,when=bar_index==1)
strategy.exit("X",qty=1,stop=200,when=bar_index==2)
strategy.close("{first}",when=bar_index==3)
strategy.close("{last}",when=bar_index==5)'''
                program = import_program(export_program(self.session.compile(script(v, body))))
                def driver():
                    src = MemorySource(data)
                    return HistoricalDriver(self.session.validate_program(program).prepare(program),src,
                        simulation_policy=source_policy(program,src),trade_history_factory=TradeIndex)
                saved=[]
                driver().run(pause_after=4, checkpoint=lambda d:saved.append(loads(canonical(d.checkpoint()))))
                resumed=driver()
                resumed.restore(saved[0])
                resumed.run()
                result=resumed.finish(data_identity(data))
                self.assertEqual(result.outputs[0].values, (0,2,5,3,residual,residual,0))
