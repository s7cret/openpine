"""Archived Pine declarations and example-specific historical behavior."""

from dataclasses import replace
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.legacy_colors import ARCHIVE
from packages.contracts.pivots import ARCHIVE_SUFFIX, HIGH
from packages.contracts.trading import BrokerSettings
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from packages.marketdata import read_bars
from packages.storage.trade_index import TradeIndex
from tests.test_dynamic_windows import rewrite
from tests.test_trading_strategy import market, script
from tools.pivots_fixtures import source
from tools.specification import ROOT


class HistoricalRemainderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID, trade_history_factory=TradeIndex)
        cls.data = read_bars(ROOT / 'conformance/pivots/bars.json')

    def execute(self, text, data=None):
        program = import_program(export_program(self.session.compile(text)))
        return self.session.execute(program, data=data or self.data, broker_settings=BrokerSettings(tick_size='1'))

    def test_tickerid_variable_and_call_have_different_evidence(self):
        value = 'plot(tickerid=="TEST:PIVOTS"?1:0)'
        call = 'plot(tickerid(syminfo.prefix,ticker)=="TEST:PIVOTS"?1:0)'
        for version, body in ((1, value), (1, call), (2, value), (2, call)):
            self.assertEqual(self.execute(source(version, body)).outputs[0].values, (1,) * 8)

    def test_june_default_colors_titles_and_named_overrides(self):
        text = source(1, '''bgcolor()
bgcolor(transp=20)
a=plot(close)
b=plot(high)
fill(a,b)
fill(a,b,color=#123456,transp=0,title="Custom")
x=hline(1)
y=hline(2)
fill(x,y)''')
        outputs = self.execute(text).outputs
        for index, title, color in [(0, '', '#0000801A'), (1, '', '#000080CC'),
                                    (4, 'Plots Background', '#0000801A'), (5, 'Custom', '#123456FF'),
                                    (8, 'Hlines Background', '#0000801A')]:
            self.assertEqual((outputs[index].title, outputs[index].colors), (title, (color,) * 8))

    def test_old_producer_and_invalid_archived_default(self):
        program = self.session.compile(source(1, 'bgcolor()\nplot(pivothigh(1,1))'))
        contracts = self.session.catalog_for(1).contracts

        def previous(node):
            if node.operation not in ('markers.bgcolor', HIGH):
                return node
            oid = node.overload_id.removesuffix(ARCHIVE).replace(ARCHIVE_SUFFIX, '.implicit')
            previous = contracts[oid]
            args = [replace(arg, parameter_id=pid)
                    for arg, pid in zip(node.arguments, previous.parameter_ids, strict=True)]
            if node.operation == 'markers.bgcolor':
                args[0] = replace(args[0], expression=replace(args[0].expression, value='#2196F3FF'))
            return replace(node, overload_id=oid, symbol_id=previous.symbol_id,
                           assertion_id=previous.assertion_id, signature_sha256=previous.signature_sha256,
                           arguments=tuple(args))

        old = import_program(export_program(rewrite(program, previous)))
        bg, high = self.session.execute(old, data=self.data).outputs
        self.assertEqual(bg.colors, ('#2196F31A',) * 8)
        self.assertEqual(high.values[2], 10.)

        def corrupt(node):
            if node.operation != HIGH:
                return node
            market_arg, left, right = node.arguments
            left = replace(left, expression=replace(left.expression, value=9))
            return replace(node, arguments=(market_arg, left, right))

        with self.assertRaises(OpenPineError) as error:
            self.session.validate_program(rewrite(self.session.compile(source(1, 'plot(pivothigh())')), corrupt))
        self.assertEqual(error.exception.diagnostic.code, 'IR_PIVOT_INPUT')

    def test_implicit_pivot_defaults_and_crossing_directions(self):
        result = self.execute(source(1, '''plot(pivothigh())
plot(pivotlow())
plot(pivothigh(1))
plot(pivotlow(bar_index%2,1))
plot(crossover(close,7)?1:0)
plot(crossunder(close,7)?1:0)'''))
        low = (None, None, None, None, 2., None, None, 1.)
        self.assertEqual([o.values for o in result.outputs], [
            (None,)*6 + (8., None), low, (None, None, 10., None, None, None, 8., None), low,
            (0, 1, 0, 0, 0, 0, 0, 1), (0, 0, 0, 1, 0, 0, 1, 0)])
        for body in ('plot(pivothigh())', 'plot(pivotlow(1))'):
            with self.assertRaises(OpenPineError):
                self.session.compile(source(2, body))

    def test_cancel_and_close_positional_and_named(self):
        result = self.execute(script(1, '''strategy.order("A",true,2,80,condition=bar_index==0)
strategy.cancel("A",bar_index==1)
strategy.order("B",true,2,80,condition=bar_index==2)
strategy.cancel_all(condition=bar_index==3)'''), market())
        self.assertEqual([e['value']['reason'] for e in result.simulation['events']
                          if e['kind'] == 'cancelled'], ['cancel', 'cancel_all'])
        for close in ('strategy.close("L",bar_index==2 ? 1 : 0)', 'strategy.close_all(condition=bar_index==2)'):
            body = 'strategy.entry("L",true,3,na,na,"group",strategy.oca.cancel,"ok",bar_index==0)\n' + close
            self.assertEqual(self.execute(script(1, body), market()).outputs[0].values, (0, 3, 3, 0, 0, 0))
        for version, call in [(1, 'strategy.cancel_all(when=true,condition=1)'),
                              (2, 'strategy.close_all(condition=true)')]:
            with self.assertRaises(OpenPineError):
                self.session.compile(script(version, call))

    def test_archived_limit_comment_survives_fill_and_close(self):
        body = '''if bar_index==0
    strategy.entry("L",true,1,limit=95,comment="x")
if bar_index==1
    strategy.close("L")'''
        for v, direction in ((1, 'true'), (2, 'strategy.long')):
            with self.subTest(version=v):
                text = body.replace('true',direction)
                result = self.execute(script(v,text),market([100,90,90]))
                trade, = (e['value'] for e in result.simulation['events'] if e['kind']=='trade')
                self.assertEqual((trade['entry_comment'],trade['entry_time'],trade['exit_time']),
                                 ('x',60000,120000))
                with self.assertRaises(OpenPineError):
                    self.execute(script(v,text.replace('comment="x"','comment=1')),market([100,90,90]))

    def test_early_partial_exit_quantity(self):
        for v, direction, extra in [(1, 'true', ',comment="first",condition=1'), (2, 'strategy.long', '')]:
            body = f'''if bar_index==0
    strategy.entry("L",{direction},3)
    strategy.exit("X","L",1,profit=5,loss=12{extra})'''
            self.assertEqual(self.execute(script(v, body), market()).outputs[0].values, (0, 3, 2, 2, 2, 2))

    def test_june_risk_declarations(self):
        body = '''strategy.risk.max_position_size(2)
strategy.risk.allow_entry_in(strategy.direction.long)
strategy.entry("L",true,5,condition=bar_index==0)
strategy.entry("S",false,5,condition=bar_index==1)'''
        self.assertEqual(self.execute(script(1, body), market()).outputs[0].values, (0, 2, 0, 0, 0, 0))
        for kind, args in [('max_intraday_filled_orders', '1'), ('max_drawdown', '5,strategy.cash'),
                           ('max_intraday_loss', '5,strategy.cash'), ('max_cons_loss_days', '0')]:
            body = f'strategy.risk.{kind}({args})\nstrategy.entry("L",true,1,condition=bar_index==0)'
            result = self.execute(script(1, body), market((100, 100, 90, 90)))
            self.assertEqual(result.simulation['statistics']['risk']['halt']['rule'], kind)

    def test_v2_official_risk_examples(self):
        body = '''strategy.entry("L",strategy.long,when=strategy.position_size <= 0)
strategy.entry("S",strategy.short,when=strategy.position_size > 0)
strategy.risk.allow_entry_in(strategy.direction.long)'''
        self.assertEqual(self.execute(script(2, body), market()).outputs[0].values, (0, 1, 0, 1, 0, 1))
        for a, b in [(5, 2), (2, 5)]:
            body = f'''strategy.risk.max_intraday_filled_orders({a})
strategy.entry("L",strategy.long)
strategy.risk.max_intraday_filled_orders({b})'''
            declaration = 'strategy("Multi risk",overlay=true,pyramiding=10,calc_on_order_fills=true)'
            result = self.execute(f'//@version=2\n{declaration}\n{body}\nplot(strategy.position_size)\n', market())
            self.assertEqual(result.outputs[0].values, (0, 1, 0, 0, 0, 0))
            self.assertEqual([e['value']['quantity'] for e in result.simulation['events']
                              if e['kind'] == 'fill'], ['1', '1', '2'])
        with self.assertRaises(OpenPineError):
            self.session.compile(script(2, body.replace('(5)', '(1000001)')))
