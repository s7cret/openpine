"""Frozen market input, request windows, trade tape and synthetic recovery."""
from dataclasses import replace
import unittest

from packages.contracts import BarFrame, HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.contexts import MarketContext
from packages.contracts.inputs import settings_for
from packages.contracts.prepared_requests import graph
from packages.contracts.synthetic_tickers import CandleView
from packages.contracts.wire import read_json, canonical, loads
from packages.execution.synthetic_candles import SyntheticCandles
from packages.marketdata import read_bars, data_identity
from packages.marketdata.providers import make_snapshot, input_snapshot
from tests.test_trading_data import SavedSession
from tests.test_trading_strategy import market
from tools.conformance import context_inputs, market_source, run_market_case
from tools.specification import ROOT

D = ROOT/'conformance'


class FinishDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s=SavedSession(profile_id=HISTORICAL_PROFILE_ID)

    def test_request_launch_and_expression_types(self):
        for v in (5,6):
            header=f'//@version={v}\nindicator("T",max_bars_back=4)\nsize=input.int(2)\n'
            args=dict(data=market(),primary_context=MarketContext('strategy','TEST:LOTS','1','uploaded-file.1'))
            program=self.s.compile(header+'plot(request.security("TEST:LOTS","1",close,calc_bars_count=size))')
            for size in (2,3):
                result=self.s.execute(program,inputs={'size':size},**args)
                self.assertEqual(result.outputs[0].values,(None,)*(6-size)+(110.,105.,100.)[-size:])
            with self.assertRaises((ValueError,OpenPineError)):
                graph(program,settings_for(program,{'size':0}))
            for expression,predicate,expected in [('close>105?"H":"L"','"H"',(0,0,0,1,0,0)),
                    ('syminfo.tickerid','"TEST:LOTS"',(0,0,0,1,1,1)),
                    ('close>105?color.red:color.green','color.red',(0,0,0,1,0,0))]:
                code=header+f'x=request.security("TEST:LOTS","1",{expression},calc_bars_count=size+1)\nplot(x=={predicate}?1:0)'
                self.assertEqual(self.s.execute(self.s.compile(code),**args).outputs[0].values,expected)
            folder=D/'lower-tf'
            case=next(r for r in read_json(folder/'cases.json')['cases'] if r['case_id']=='v6-sum')
            program=self.s.compile(header+'a=request.security_lower_tf("TEST:LOWER","1",close>0?"yes":"no",calc_bars_count=size)\nplot(array.size(a))')
            result=self.s.execute(program,data=read_bars(folder/case['bars']),inputs={'size':3},
                                  **context_inputs(folder/case['context_inputs']))
            self.assertEqual(result.outputs[0].values,(0,0,0,3))

    def test_pinned_archive_inputs(self):
        d=D/'library-archives'
        for v in (4,5,6):
            context='quandl-contexts.json' if v==4 else 'contexts.json'
            source=('//@version=4\nstudy("T")\nds=input("ARCHIVE/TEST")\nix=input(0)\nplot(quandl(ds,index=ix))'
                    if v==4 else f'''//@version={v}
indicator("T")
ds=input.string("ARCHIVE/TEST")
ix=input.int(0)
src=input.string("seed_demo")
feed=input.string("FEED")
window=input.int(2)
plot(request.quandl(ds,index=ix))
plot(request.seed(src,feed,close,calc_bars_count=window))''')
            args=context_inputs(d/context,market_inputs=True)
            args['inputs']={'ix':1}
            program,result=run_market_case(self.s,source,'archive',input_snapshot(read_json(d/'chart.json')),args)
            self.assertEqual(result.outputs[0].values,(100.,100.,None,None,-5.))
            if v>=5:
                self.assertEqual(result.outputs[1].values,(None,None,30.,None,50.))
            with self.assertRaises((ValueError,OpenPineError)):
                graph(program,settings_for(program,{'ds':'../TEST'}))

    def test_extended_metrics_and_v4_fields(self):
        def series(v,folder,expression,source):
            code=('//@version=4\nstudy("T")\nplot(' if v==4 else f'//@version={v}\nindicator("T")\nplot(request.')
            return self.s.execute(self.s.compile(code+expression+')'),data=read_bars(D/folder/'bars.json'),
                                  corporate_actions=source).outputs[0].values
        for v in (4,5,6):
            source=read_json(D/'financial/events.json')
            for metric,unit in [('TOTAL_DEBT','money'),('CUSTOM_RATIO','ratio')]:
                row=source['streams'][0]
                source['streams']=[dict(row,financial_id=metric,unit=unit,currency='USD' if unit=='money' else None,events=[dict(row['events'][0],value=23)])]
                self.assertEqual(series(v,'financial',f'financial("TEST:B","{metric}","FQ")',source),
                                 (None,None)+(23.,)*28)
            if v>=5:
                source=read_json(D/'economic-data/events.json')
                source['streams']=[dict(source['streams'][0],country_code='ZA',field='TEST_INDEX',unit='index')]
                self.assertEqual(series(v,'economic-data','economic("ZA","TEST_INDEX")',source)[:5],
                                 (None,None,None,None,26000.))
        for family,a,b in [('dividends','net','gross'),('earnings','actual','estimate'),('splits','numerator','denominator')]:
            source=read_json(D/'earnings/events.json')
            formula=family+'("TEST:B",'+family+'.'
            left,right=[series(4,'earnings',formula+field+')',source) for field in (a,b)]
            expr=f'{family}("TEST:B",bar_index%2==0?{family}.{a}:{family}.{b})'
            self.assertEqual(series(4,'earnings',expr,source),tuple((left,right)[i%2][i] for i in range(len(left))))

    def test_footprint_with_trade_sides(self):
        d=D/'footprint'
        args=context_inputs(d/'contexts.json',market_inputs=True)
        binding,_=args['context_sources'][0]
        data=input_snapshot(read_json(d/'lower.json')).data
        tape=[[0,[[10,9.5,5,'sell'],[11,10.5,3,'buy']]]]
        provenance={'provider':binding.context.source,'trade_prints':tape}
        snapshot=make_snapshot(data,provenance)
        args['context_sources']=[(replace(binding,snapshot_id=snapshot.sha256),market_source(snapshot))]
        program=self.s.compile('//@version=6\nindicator("Volume")\nf=request.footprint(2)\nplot(na(f)?na:f.delta())')
        chart=input_snapshot(read_json(d/'primary.json'))
        driver=self.s.stream_driver(program,market_source(chart),None,**args)
        driver.run()
        self.assertEqual(driver.finish(data_identity(chart.data)).outputs[0].values[0],3.-5.-2.+3.-4.)
        tape[0][1][0][2]=6
        with self.assertRaises(OpenPineError):
            make_snapshot(data,provenance)

    def test_synthetic_tape_through_request_and_resume(self):
        data=market([100,100,100])
        rows=[[0,[[i,x,.25,'buy'] for i,x in enumerate((100,101,99,100))]]]
        snapshot=make_snapshot(data,{'provider':'uploaded-file.1','trade_prints':rows})
        program=self.s.compile("""//@version=6
indicator("Tape")
id=ticker.renko("TEST:LOTS","Traditional",1,true,"OHLC")
plot(request.security(id,"1",close))
""")
        def driver():
            return self.s.stream_driver(program,market_source(snapshot),None,
                primary_context=MarketContext('strategy','TEST:LOTS','1','uploaded-file.1'))
        continuous=driver()
        continuous.run()
        expected=continuous.finish(data_identity(data))
        self.assertEqual(expected.outputs[0].values[0],99.)
        saved=[]
        driver().run(pause_after=1,checkpoint=lambda d:saved.append(loads(canonical(d.checkpoint()))))
        resumed=driver()
        resumed.restore(saved[0])
        resumed.run()
        self.assertEqual(resumed.finish(data_identity(data)),expected)

    def test_synthetic_tape_and_swing_restore(self):
        frame=BarFrame('test',0,0,11.,10.,14.,8.,8.)
        prints=[[i,x,2,'buy'] for i,x in enumerate((10,14,8,11))]
        for kind,source in [('renko','ohlc'),('pointfigure','hl')]:
            v=CandleView(kind,source,'Traditional',1.,2,kind=='renko')
            candles=SyntheticCandles(v)
            observed=candles.advance(frame,visible_at=60000,prints=prints)
            self.assertEqual([x.close for x in observed],[11.,12.,13.,14.,12.,11.,10.,9.,8.,10.,11.] if kind=='renko' else [14.,8.])
            restored=SyntheticCandles(v)
            restored.restore(loads(canonical(candles.state())),1,0)
            self.assertEqual(restored.projection(),candles.projection())
            self.assertEqual(restored.state(),candles.state())
        kagi=SyntheticCandles(CandleView('kagi','close','Traditional',2.,1,False))
        for i,x in enumerate((10.,14.,13.,11.)):
            rows=kagi.advance(replace(frame,time=i*60000,close=x),visible_at=(i+1)*60000)
            self.assertEqual([r.close for r in rows],[14.] if i==3 else [])
            if i==2:
                self.assertEqual(kagi.projection(),(10.,14.))
        view=CandleView('linebreak','close','Traditional',1.,10001,False)
        lines=SyntheticCandles(view)
        for i in range(10005):
            lines.advance(replace(frame,time=i*60000,close=float(i)),visible_at=(i+1)*60000)
        restored=SyntheticCandles(view)
        restored.restore(lines.state(),10005,10004*60000)
        self.assertEqual((restored.minima[0],restored.maxima[0]),(3,10004))
        self.assertFalse(restored.linebreak(4))
