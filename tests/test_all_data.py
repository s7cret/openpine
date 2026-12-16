"""Observe data choices at evaluation time in an immutable snapshot."""
import unittest
from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.wire import read_json
from packages.marketdata import read_bars
from tools.specification import ROOT
from tests.test_trading_data import SavedSession


class MarketSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session=SavedSession(profile_id=HISTORICAL_PROFILE_ID)

    def series(self,v,folder,expression,**kwargs):
        program=self.session.compile(f'//@version={v}\nindicator("Bound")\nplot(request.{expression})')
        return self.session.execute(program,data=read_bars(ROOT/'conformance'/folder/'bars.json'),**kwargs).outputs[0].values

    def test_currency_rate_series_and_inverse(self):
        for v in (5,6):
            rates=read_json(ROOT/'conformance/currency-rates/rates.json')
            result=self.series(v,'currency-rates',
                'currency_rate(bar_index%2==0?"USD":"EUR",bar_index%2==0?"EUR":"USD",bar_index<0)',fx_rates=rates)
            self.assertEqual(result,(.5,2.,.5,1.25,.8,1.25,.8,1.25))

    def test_releases_and_balance_sheet(self):
        for v in (5,6):
            source=read_json(ROOT/'conformance/financial/events.json')
            row=source['streams'][0]
            source['streams']=[dict(row,financial_id=name,events=[dict(row['events'][0],value=value)])
                               for name,value in [('TOTAL_ASSETS',50),('TOTAL_DEBT',20)]]
            values=self.series(v,'financial',
                'financial("TEST:B",bar_index%2==0?"TOTAL_ASSETS":"TOTAL_DEBT","FQ")',corporate_actions=source)
            self.assertEqual(values,(None,None)+(50.,20.)*14)
            with self.assertRaises(OpenPineError):
                self.series(v,'financial','financial("TEST:B","TOTAL_DEBT","TTM")',corporate_actions=source)
            source=read_json(ROOT/'conformance/economic-data/events.json')
            row=source['streams'][0]
            source['streams']=[dict(row,field='CPI',unit='index',country_code=name,
                                      events=[dict(row['events'][0],value=value)])
                               for name,value in [('GB',103),('CA',104)]]
            self.assertEqual(self.series(v,'economic-data','economic(bar_index<6?"GB":"CA","CPI")',
                                         corporate_actions=source),(None,)*4+(103,103,104,104))

    def test_dividend_series(self):
        for v in (5,6):
            source=read_json(ROOT/'conformance/corporate-actions/events.json')
            self.assertEqual(self.series(v,'corporate-actions',
                'dividends(bar_index<3?"TEST:B":"TEST:ABSENT",ignore_invalid_symbol=true)',
                corporate_actions=source),(None,None,2.,None,None,None,None,None))

    def test_ticker_routes_and_heikin_layers(self):
        from dataclasses import replace
        from packages.contracts.contexts import ContextBinding, MarketContext
        from packages.marketdata.providers import make_snapshot
        from packages.execution.driver import MemorySource
        data=read_bars(ROOT/'conformance/synthetic-tickers/bars.json')
        key='TEST:A~pine~regular.splits..'
        alternate=replace(data,context_id='adjusted',symbol=key,bars=tuple(
            replace(b,close=b.high) for b in data.bars))
        context=MarketContext('adjusted',key,'1','uploaded-file.1')
        snapshot=make_snapshot(alternate,{'provider':context.source,'gap_policy':'preserve'})
        routes=[(ContextBinding(context,snapshot.sha256),MemorySource(alternate))]
        for v in (5,6):
            program=self.session.compile(f'''//@version={v}
indicator("Modified")
id=ticker.new("TEST","A",session.regular,adjustment.splits)
base=ticker.modify(id,backadjustment=backadjustment.on)
plot(request.security(id,"1",close))
plot(ticker.standard(base)=="TEST:A"?1:0)
plot(ticker.inherit(base,"TEST:B")=="TEST:B~pine~regular.splits.on."?1:0)''')
            with self.assertRaises(OpenPineError):
                self.session.execute(program,data=data)
            outputs=self.session.execute(program,data=data,context_sources=routes).outputs
            self.assertEqual(outputs[0].values,tuple(b.high for b in data.bars))
            self.assertEqual([o.values for o in outputs[1:]],[(1,)*len(data.bars)]*2)
            for ticker,expected in [
                # HA closes are 9.75, 12.75, 15.75, 14.75, 11.75. The fixed
                # grid starts at 10. After 14, reversal requires a close <= 10.
                ('ticker.renko(ticker.heikinashi("TEST:A"),"Traditional",2)',(None,12.,14.,14.,14.)),
                ('ticker.heikinashi(ticker.renko("TEST:A","Traditional",2))',(None,11.,15.,15.,13.))]:
                self.assertEqual(self.series(v,'synthetic-tickers',f'security({ticker},"1",close)')[:5],expected)

    def test_series_fields(self):
        for v in (5,6):
            source=read_json(ROOT/'conformance/corporate-actions/events.json')
            result=self.series(v,'corporate-actions',
                'dividends("TEST:B",bar_index%2==0?dividends.net:dividends.gross)',
                corporate_actions=source)
            self.assertEqual(result[:4],(None,None,1.5,2.))

    def test_footprint_grid_edges_and_invalid_children(self):
        from packages.runtime.footprint import aggregate, bin_index
        from decimal import Decimal
        totals,rows,*_=aggregate(((-.3,.3,-.3,1,0),(-.3,.3,.3,2,1)),'0.1',1,70,300)
        self.assertEqual(totals,(1.,2.,3.,-1.))
        self.assertEqual([bin_index(r[4],Decimal('0.1')) for r in rows],list(range(-3,3)))
        for bad in [(0,1,2,1,0),(0,1,0,-1,1),(0,1,1,1,2)]:
            with self.assertRaises(ValueError):
                aggregate((bad,),'1',1,70,300)

    def test_split_and_earnings_fields(self):
        for v in (5,6):
            source=read_json(ROOT/'conformance/earnings/events.json')
            result=self.series(v,'corporate-actions',
                'splits("TEST:B",bar_index%2==0?splits.numerator:splits.denominator)',
                corporate_actions=source)
            self.assertEqual(result[:5],(None,None,None,1.,2.))
            result=self.series(v,'corporate-actions',
                'earnings("TEST:B",bar_index<4?earnings.estimate:earnings.actual)',
                corporate_actions=source)
            self.assertEqual(result[:5],(-1.,-1.,-1.,-1.,0.))

    def test_layer_checkpoint_before_and_after_first_brick(self):
        from packages.contracts import BarFrame
        from packages.contracts.synthetic_tickers import LayeredView
        from packages.execution.synthetic_candles import SyntheticCandles
        from packages.contracts.wire import loads,canonical
        for direction in ('before','after'):
            view=LayeredView('renko','close','Traditional',2.,1,False,direction)
            baseline=SyntheticCandles(view)
            resumed=SyntheticCandles(view)
            for i,c in enumerate((10,13,16,14,9,10)):
                frame=BarFrame('market',i,i*60000,c,c-1,c+1,c-1)
                self.assertEqual(baseline.advance(frame,visible_at=(i+1)*60000),
                                 resumed.advance(frame,visible_at=(i+1)*60000))
                state=loads(canonical(resumed.state()))
                resumed=SyntheticCandles(view)
                resumed.restore(state,i+1,i*60000)
                self.assertEqual(resumed.state(),baseline.state())
