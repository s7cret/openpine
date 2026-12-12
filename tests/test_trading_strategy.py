"""Source → wire → historical broker probes for all 153 selected strategy rows."""
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.wire import canonical, loads
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import HistoricalDriver, MemorySource
from packages.execution.environment import source_policy
from packages.execution.session import Session
from packages.marketdata import data_identity, from_payload
from packages.storage.trade_index import TradeIndex
from tools.trading_batch import family


def market(prices=(100, 100, 110, 110, 105, 100)):
    return from_payload({'schema_version': 'openpine.historical-bars.2', 'context_id': 'strategy',
                         'symbol': 'TEST:LOTS', 'timeframe': '1',
                         'bars': [dict(time=i*60000, open=p, close=p, high=p+1, low=p-1, volume=1)
                                  for i, p in enumerate(prices)]})


def script(v, body, extra=''):
    return (f'//@version={v}\nstrategy("Batch",default_qty_type=strategy.fixed,initial_capital=1000'
            f',pyramiding=2{extra})\n' + body + '\nplot(strategy.position_size,title="pos")\n')


class StrategyBatchContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID, trade_history_factory=TradeIndex)

    def wire(self, code):
        return import_program(loads(canonical(export_program(self.session.compile(code)))))

    def execute(self, code, data=None):
        result = self.session.execute(self.wire(code), data=data or market())
        return {o.title: o.values for o in result.outputs}, result.simulation

    def test_selected_rows(self):
        tested = set()
        for v in range(1, 7):
            long = 'true' if v == 1 else 'strategy.long'
            short = 'false' if v == 1 else 'strategy.short'
            when = ',when=true' if v <= 2 else ',true' if v < 5 else ',when=true' if v == 5 else ''
            all_args = when.lstrip(',')
            comment = ',comment="open"' if v >= 3 else ''
            close = ('strategy.close_all("done","closed",disable_alert=false)' if v >= 5
                     else 'strategy.close_all(true,"done","closed")' if v == 4
                     else 'strategy.close_all(true)' if v == 3 else 'strategy.close_all()')
            with self.subTest(v=v, family='orders'):
                body = f'''key = bar_index==0 ? "A" : "B"
if bar_index==0
    strategy.entry(key,bar_index==0 ? {long} : {short},3{comment})
    strategy.order("wait",{long},1,limit=60)
    strategy.cancel(close==100 ? "wait" : "A"{when})
if bar_index==1
    strategy.order(key,{long},2)
    strategy.close(close==100 ? "A" : "B",qty=1)
if bar_index==2
    strategy.exit(key+"X",key,qty=1,limit=140)
    strategy.cancel_all({all_args})
    strategy.entry("S",{short},2)
if bar_index==3
    {close}'''
                values, sim = self.execute(script(v, body, ',commission_value=1'))
                self.assertEqual(values['pos'], (0, 3, 4, -2, 0, 0))
                cancelled = [e['value'] for e in sim['events'] if e['kind']=='cancelled']
                self.assertEqual([x['reason'] for x in cancelled], ['cancel','cancel_all'])
                self.assertEqual(cancelled[1]['exit_id'], 'BX')
                # 3*100 + (2+1+4+2)*110 + 2*105 = 1500 turnover, 40 gross.
                self.assertEqual(sim['statistics']['equity_exact'], '1025')
                for name in ('strategy','strategy.entry','strategy.order','strategy.close','strategy.exit',
                             'strategy.cancel','strategy.cancel_all','strategy.close_all'):
                    tested.add((v,name,'1' if v==5 and name=='strategy.close_all' else '0'))
            if v == 5:
                values, _ = self.execute(script(v, '''if bar_index==0
    strategy.entry("A",strategy.long)
if bar_index==1
    strategy.close_all("done","closed")'''))
                self.assertEqual(values['pos'], (0,1,0,0,0,0))
                tested.add((5,'strategy.close_all','0'))
            with self.subTest(v=v, family='risk'):
                body = f'''strategy.risk.allow_entry_in(strategy.direction.long)
strategy.risk.max_position_size(2)
if bar_index==0
    strategy.entry("L",{long},5)
if bar_index==1
    strategy.entry("S",{short},5)'''
                values, _ = self.execute(script(v, body))
                self.assertEqual(values['pos'], (0,2,0,0,0,0))
                for kind in ('allow_entry_in','max_position_size'):
                    tested.add((v,'strategy.risk.'+kind,'0'))
                for kind, args in [('max_intraday_filled_orders','1'), ('max_drawdown','5,strategy.cash'),
                                   ('max_intraday_loss','5,strategy.cash'), ('max_cons_loss_days','0')]:
                    msg = ',"halt"' if v >= 4 else ''
                    body = f'strategy.risk.{kind}({args}{msg})\nif bar_index==0\n    strategy.entry("A",{long},1)'
                    _, sim = self.execute(script(v, body), market((100,100,90,90)))
                    halt = sim['statistics']['risk']['halt']
                    self.assertEqual((halt['rule'], halt['alert_message']), (kind, 'halt' if msg else ''))
                    self.assertEqual(halt['bar_index'], 0 if kind=='max_cons_loss_days' else 1 if args=='1' else 2)
                    tested.add((v,'strategy.risk.'+kind,'0'))
            if v >= 5:
                self.readers(v, tested)
        rows = {(v,r['name'],r['entry_id'].partition(':overload:')[2] or '0') for v in range(1,7)
                for r in self.session.snapshot.references[v]['entries'] if family(v,r)=='strategy'}
        self.assertEqual(len(rows),153)
        self.assertEqual(tested,rows)

    def readers(self, v, tested):
        body = '''if bar_index==0
    strategy.entry("A",strategy.long,2,comment=close==100 ? "buy" : "wrong")
if bar_index==1
    strategy.close("A",qty=1,comment="part")'''
        common = dict(entry_bar_index=1,entry_price=100,entry_time=60000,entry_id='A',entry_comment='buy',
                      size=1,max_drawdown=1,max_drawdown_percent=1)
        for group, fields in [
                ('opentrades', dict(common,commission=1,profit=9,profit_percent=9,max_runup=11,max_runup_percent=11)),
                ('closedtrades', dict(common,commission=2.1,profit=7.9,profit_percent=7.9,max_runup=10,
                                      max_runup_percent=10,exit_id='A',exit_comment='part',exit_bar_index=2,
                                      exit_time=120000,exit_price=110))]:
            plots = ''
            for field, expected in fields.items():
                expr = f'strategy.{group}.{field}(trade_num=bar_index-2)'
                if isinstance(expected,str):
                    expr += f'=="{expected}" ? 1 : 0'
                plots += f'\nplot({expr},title="{field}")'
            values, _ = self.execute(script(v, body+plots, ',commission_value=1'))
            for field, expected in fields.items():
                with self.subTest(v=v,group=group,field=field):
                    self.assertEqual(values[field][2],1 if isinstance(expected,str) else expected)
                    self.assertEqual(values[field][0],0 if isinstance(expected,str) else None)
                    self.assertEqual(values[field][3],0 if isinstance(expected,str) else None)
                    tested.add((v,f'strategy.{group}.{field}','0'))
        values, _ = self.execute(script(v, '''plot(strategy.convert_to_symbol(close),title="symbol")
plot(strategy.convert_to_account(close),title="account")
plot(strategy.default_entry_qty(close),title="qty")''', ',default_qty_value=7'))
        for name, title in [('convert_to_symbol','symbol'),('convert_to_account','account'),('default_entry_qty','qty')]:
            self.assertEqual(values[title],(7,)*6 if title=='qty' else (100,100,110,110,105,100))
            tested.add((v,'strategy.'+name,'0'))

    def test_cash_sizing_and_conversion_with_inverse_quote_and_missing_days(self):
        from dataclasses import replace
        from packages.contracts.fx import DAY
        from tools.performance_fixtures import INSTRUMENT
        data = market((100,100,100))
        data = replace(data,bars=tuple(replace(b,time=b.time+DAY) for b in data.bars))
        for v in (5,6):
            program = self.wire(f'''//@version={v}
strategy("FX",currency=currency.EUR,default_qty_type=strategy.cash,default_qty_value=250)
plot(strategy.convert_to_symbol(-50),title="symbol")
plot(strategy.convert_to_account(100),title="account")
plot(strategy.default_entry_qty(close),title="qty")''')
            for base, quote, rate in [('USD','EUR',0.5),('EUR','USD',2),('USD','JPY',145)]:
                src = MemorySource(data)
                src.manifest={'provenance':{'environment':{'schema_version':'openpine.instrument-environment.1',
                                                         'instrument':INSTRUMENT}}}
                rates={'schema_version':'openpine.fx.1','source':'wire probe',
                       'pairs':[dict(base=base,quote=quote,start_ms=0,end_ms=2*DAY,
                                     rates=[dict(day_ms=0,available_ms=DAY+60000,rate=rate)])]}
                driver = HistoricalDriver(self.session.validate_program(program).prepare(program),src,
                                          simulation_policy=source_policy(program,src),fx_rates=rates)
                driver.run()
                values = [o.values for o in driver.finish(data_identity(data)).outputs]
                self.assertEqual(values, [(None,None,None)]*3 if quote=='JPY' else
                                 [(None,-100,-100),(None,50,50),(None,5,5)])

    def test_short_partial_exit_before_reversal_splits_both_fees(self):
        for v in (5,6):
            body = '''if bar_index==0
    strategy.entry("S",strategy.short,3)
if bar_index==1
    strategy.close("S",qty=1)
if bar_index==2
    strategy.entry("L",strategy.long,1)
plot(strategy.closedtrades.size(0),title="first")
plot(strategy.closedtrades.size(1),title="rest")
plot(strategy.closedtrades.commission(0),title="fee")
plot(strategy.closedtrades.commission(1),title="fees")
plot(strategy.closedtrades.profit(0),title="loss")
plot(strategy.closedtrades.profit(1),title="gain")
plot(strategy.opentrades.commission(0),title="openfee")'''
            values, _ = self.execute(script(v,body,',commission_value=1'),market((100,100,110,90)))
            self.assertEqual(values['pos'],(0,-3,-2,1))
            self.assertEqual(values['openfee'],(None,3,2,0.9))
            self.assertEqual([values[key][-1] for key in ('first','rest','fee','fees','loss','gain')],
                             [-1,-2,2.1,3.8,-12.1,16.2])

    def test_pending_series_ids_survive_checkpoint(self):
        code = script(6, '''key = bar_index==0 ? "A" : "B"
if bar_index==0
    strategy.entry(key,strategy.long,2,limit=99,oca_name=key+"g",oca_type=strategy.oca.cancel,comment=key)
    strategy.exit(key+"X",key,limit=109,oca_name=key+"take",comment_profit="win")
plot(strategy.closedtrades.exit_comment(0)=="win" ? 1 : 0,title="win")''')
        data = market()
        program = self.wire(code)
        def driver():
            src = MemorySource(data)
            return HistoricalDriver(self.session.validate_program(program).prepare(program),src,
                                    simulation_policy=source_policy(program,src),trade_history_factory=TradeIndex)
        saved = []
        driver().run(pause_after=1, checkpoint=lambda d:saved.append(loads(canonical(d.checkpoint()))))
        resumed = driver()
        resumed.restore(saved[0])
        resumed.run()
        result = resumed.finish(data_identity(data))
        self.assertEqual(result.outputs[0].values, (0,0,1,1,1,1))
        self.assertEqual(result, self.session.execute(program,data=data))

    def test_immediate_partial_and_next_open_have_distinct_prices(self):
        for v in (5,6):
            body = '''if bar_index==0
    strategy.entry("A",strategy.long,3)
if bar_index==1
    strategy.close(close==100 ? "A" : "B","now",1,100,"out",bar_index==1,false)
    strategy.close_all(immediately=false)
plot(strategy.closedtrades.exit_price(0),title="now")
plot(strategy.closedtrades.exit_price(1),title="later")
plot(strategy.closedtrades.exit_comment(0)=="now" ? 1 : 0,title="comment")'''
            values, sim = self.execute(script(v,body))
            self.assertEqual(values['pos'],(0,3,0,0,0,0))
            self.assertEqual((values['now'][2], values['later'][2], values['comment'][2]),(100,110,1))
            self.assertEqual(sim['statistics']['equity_exact'],'1020')
            values, _ = self.execute(script(v,body,',calc_on_order_fills=true'))
            self.assertEqual(values['pos'][1],2)

    def test_immediate_close_replay_after_restore_and_disable(self):
        from tests.test_alerts import Alerts, Output
        from tests.test_realtime import PRIMARY, tape
        from packages.execution.realtime import ReplayEngine
        for disabled in ('true','false'):
            code = script(6,f'''if bar_index==0
    strategy.entry("A",strategy.long,2,disable_alert=true)
if bar_index==1
    strategy.close_all(immediately=true,alert_message="exit "+str.tostring(close),disable_alert={disabled})''')
            program = self.wire(code)
            alerts = Alerts()
            def engine():
                return ReplayEngine(self.session,program,(PRIMARY,),PRIMARY.context_id,Output(),alert_sink=alerts,
                                    broker_profile='openpine.observed-broker.1')
            first = engine()
            events = list(tape(3))
            for event in events[:3]:
                first.apply(event)
            resumed = engine()
            resumed.restore(loads(canonical(first.checkpoint())))
            for event in events[3:]:
                resumed.apply(event)
            self.assertEqual(alerts.rows, [] if disabled=='true' else [(5,0,'order_fill','exit 13')])
            self.assertEqual(resumed.simulation.summary()['statistics']['equity_exact'],'1002')

    def test_immediate_cancellation_and_replacement_before_matching(self):
        body = '''if bar_index==0
    strategy.entry("A",strategy.long,3)
if bar_index==1
    strategy.close("A",immediately=true)
    strategy.cancel("A")
if bar_index==2
    strategy.close_all(immediately=true,when=false)
if bar_index==3
    strategy.close_all(immediately=true)
    strategy.close_all(immediately=false)'''
        values, sim = self.execute(script(5,body))
        self.assertEqual(values['pos'],(0,3,3,3,0,0))
        self.assertEqual(sim['statistics']['equity_exact'],'1015')
        self.assertEqual(sim['statistics']['fills'],2)

    def test_reject_invalid_direction_and_empty_dynamic_id(self):
        for body in ('strategy.entry("A",close>0 ? strategy.long : "short")',
                     'strategy.cancel(close>0 ? "" : "B")'):
            with self.assertRaises(OpenPineError):
                self.execute(script(6,body))
