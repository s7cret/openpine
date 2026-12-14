"""Saved programs, fill-time rollback, collateral and ordered trailing prices."""
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID
from packages.contracts.trading import BrokerSettings
from packages.contracts.wire import canonical, loads
from packages.marketdata import from_payload
from tests import test_alerts
from tests.test_trading_data import SavedSession
from tools.trailing_fixtures import bars


class GapStrategyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from packages.storage.trade_index import TradeIndex
        cls.session = SavedSession(profile_id=HISTORICAL_PROFILE_ID,trade_history_factory=TradeIndex)
        cls.alerts = test_alerts.AlertTests()
        cls.alerts.session = cls.session

    def execute(self, version, header, orders, prices=None):
        source = f'''//@version={version}
strategy("Trading"{header})
if bar_index==0
    {orders}
plot(strategy.position_size)'''
        data = from_payload(bars(prices or [(100,101,99,100)]*3))
        return self.session.execute(self.session.compile(source),data=data,broker_settings=BrokerSettings('1','1'))

    def test_collateral_admission_and_override(self):
        for version in (4,5,6):
            header = ',default_qty_type=strategy.fixed,initial_capital=1000'
            for side in ('long','short'):
                order = f'strategy.entry("L",strategy.{side},11)'
                for suffix, allowed in (('',version==5),(',margin_'+side+'=50',True),
                                        (',margin_'+side+'=100',False),(',pyramiding=2',version==5)):
                    with self.subTest(version=version,side=side,suffix=suffix):
                        r = self.execute(version,header+suffix,order)
                        self.assertEqual(abs(r.outputs[0].values[1]),11 if allowed else 0)

    def test_full_v4_header_and_later_chart_settings(self):
        for version in (4,5,6):
            header=(
                ',"Desk",true,format=format.price,precision=2,scale=scale.right,pyramiding=2'
                ',calc_on_order_fills=false,calc_on_every_tick=false,max_bars_back=8'
                ',backtest_fill_limits_assumption=1,default_qty_type=strategy.fixed,default_qty_value=1'
                ',initial_capital=1000,currency=currency.NONE,max_lines_count=20,max_labels_count=20'
                ',slippage=0,commission_type=strategy.commission.percent,commission_value=0'
                ',process_orders_on_close=true,close_entries_rule="ANY",margin_long=100'
                ',margin_short=100,max_boxes_count=20,explicit_plot_zorder=true')
            if version>=5:
                header+=(
                ',calc_bars_count=0,risk_free_rate=2,use_bar_magnifier=false'
                ',fill_orders_on_standard_ohlc=false,max_polylines_count=20,dynamic_requests=true'
                ',behind_chart=true')
            r=self.execute(version,header,'strategy.entry("L",strategy.long)')
            self.assertEqual(r.declaration.shorttitle,'Desk')
            self.assertEqual(r.declaration.chart_scale,'right')
            self.assertTrue(r.declaration.visual_order.explicit_plot_zorder)
            self.assertEqual(r.declaration.number_format.declaration.precision,2)
            self.assertEqual(r.outputs[0].values,(0.,1.,1.))

    def test_short_collateral_at_high_despite_recovery(self):
        for version in (4,5,6):
            header=',default_qty_type=strategy.fixed,initial_capital=1000'
            r=self.execute(version,header,'strategy.entry("S",strategy.short,9)',
                           [(100,101,99,100),(100,120,99,100),(100,101,99,100)])
            self.assertEqual(r.outputs[0].values[1],-9 if version==5 else 0)
            self.assertEqual(r.simulation['statistics']['equity'],'1000' if version==5 else '820')

    def test_v6_omitted_size_and_shorttitle_combination(self):
        for version in (4,5,6):
            header = ',"Desk",true,initial_capital=1000,max_bars_back=8,precision=2,process_orders_on_close=true'
            if version>=5:
                header+=',explicit_plot_zorder=true,max_lines_count=6,risk_free_rate=2'
            r = self.execute(version,header,'strategy.entry("L",strategy.long)')
            self.assertEqual(r.declaration.shorttitle,'Desk')
            self.assertEqual(r.outputs[0].values[-1],10 if version==6 else 1)

    def test_ordered_trail_after_entry_and_reversal(self):
        for version in (3,4,5,6):
            for side,sign in (('long',1),('short',-1)):
                for entry in ('',f',stop={100+sign*2}'):
                    with self.subTest(version=version,side=side,entry=entry):
                        # First leg reaches 106 (94 for a short). The second leg crosses 104 (96).
                        row = (100,106,91,100) if sign==1 else (100,109,94,100)
                        r=self.execute(version,',default_qty_type=strategy.fixed,initial_capital=1000',
                            f'strategy.entry("L",strategy.{side},1{entry})\n    strategy.exit("X",trail_points=2,trail_offset=2)',
                            [(100,101,99,100),row,(100,101,99,100)])
                        self.assertEqual(r.outputs[0].values,(0.,0.,0.))
                        self.assertEqual(r.simulation['statistics']['trades'],1)
                        self.assertEqual(r.simulation['statistics']['equity_exact'],'1002' if entry else '1004')

    def test_close_series_at_fill_and_recovery(self):
        events=list(test_alerts.tape(4))
        for version in (4,5,6):
            ta = 'ta.' if version>=5 else ''
            convert = 'str.tostring' if version>=5 else 'tostring'
            for call,expr,expected in [('close("L",','close[1]','13'),('close("L",qty=1,','avg','13.5'),
                                       ('close_all(',f'{ta}sma(close,2)','13.5'),('close_all("flat",','f(close)','13.5')]:
                with self.subTest(version=version,call=call):
                    if version == 4 and "flat" in call:
                        call='close_all(comment="flat",'
                    source=f'''//@version={version}
strategy("Alerts",default_qty_type=strategy.fixed)
f(x)=>{ta}sma(x,2)
avg={ta}sma(close,2)
if bar_index==0
    strategy.entry("L",strategy.long)
if bar_index>=1
    strategy.{call}alert_message={convert}({expr}))
plot(avg)'''
                    engine,alerts=self.alerts.replay(source,broker_profile=test_alerts.OBSERVED)
                    for e in events[:6]:
                        engine.apply(e)
                    saved=loads(canonical(engine.checkpoint()))
                    restored,after=self.alerts.replay(source,broker_profile=test_alerts.OBSERVED)
                    restored.sink.events.extend(engine.sink.events)
                    restored.restore(saved)
                    for e in events[6:]:
                        restored.apply(e)
                        engine.apply(e)
                    self.assertEqual(restored.sink.events,engine.sink.events)
                    self.assertEqual(after.rows,[(6,0,'order_fill',expected)])
                    self.assertEqual(alerts.rows[1:],after.rows)
                    self.assertEqual(canonical(engine.checkpoint()),canonical(restored.checkpoint()))
                    same,now=self.alerts.replay(source.replace('strategy.fixed)','strategy.fixed,process_orders_on_close=true)'),broker_profile=test_alerts.OBSERVED)
                    for e in events:
                        same.apply(e)
                    self.assertEqual(now.rows[-1],(5,0,'order_fill',{'avg':'12','close[1]':'11'}.get(expr,'NaN')))
