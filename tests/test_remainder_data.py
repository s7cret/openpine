"""Independent daily archive, confirmed lower windows and rejection cases."""
from dataclasses import replace
from hashlib import sha256
import unittest

from packages.contracts import BarFrame, HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.contexts import MarketContext
from packages.contracts.synthetic_tickers import CandleView
from packages.contracts.wire import canonical, loads, read_json
from packages.execution.synthetic_candles import SyntheticCandles
from packages.marketdata import data_identity
from packages.marketdata.providers import (data_payload, input_snapshot, snapshot_from_payload,
                                           snapshot_payload)
from tests.test_trading_data import SavedSession
from tests.test_trading_strategy import market
from tools.conformance import context_inputs, market_source, run_market_case
from tools.specification import ROOT

D = ROOT/'conformance'
WINDOW = [[0,100,101,100,101,.25], [30000,101,101,99,100,.75]]


def edition(text, key='a'):
    return dict(revision=key*40, csv=text, sha256=sha256(text.encode()).hexdigest())


def archive(*items, key='a'):
    return dict(schema_version='openpine.pine-seeds-csv.1', source='seed_demo', symbol='FEED',
                revision=key*40, editions=list(items))


def window(rows):
    return dict(schema_version='openpine.market-input.5', data=data_payload(market([100,100,100])),
                intrabar_ohlcv=[[0,rows]])


class ArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = SavedSession(profile_id=HISTORICAL_PROFILE_ID)

    def test_seed_revisions_history_gaps_and_window(self):
        folder = D/'library-archives'
        text = '19700101T,1,10,0,10,20\r\n19700103T,3,30,2,30,60\r\n19700105T,5,50,4,50,100\r\n'
        items = [edition(text), edition(text.replace(',50,4,50,',',51,4,51,'),'b')]
        identities = set()
        for key, final in [('a',50.), ('b',51.)]:
            snap = input_snapshot(archive(*items,key=key))
            identities.add(snap.sha256)
            self.assertEqual(snap, snapshot_from_payload(snapshot_payload(snap)))
            self.assertEqual(snap, input_snapshot(archive(*reversed(items),key=key)))
            for v in (5,6):
                args = context_inputs(folder/'contexts.json', market_inputs=True)
                binding, _ = args['context_sources'][0]
                args['context_sources'] = [(replace(binding,snapshot_id=snap.sha256),market_source(snap))]
                code = f'''//@version={v}
indicator("Revisions")
ignore=input.bool(false)
size=input.int(2)
plot(request.seed("seed_demo","FEED",close,ignore_invalid_symbol=ignore,calc_bars_count=size))'''
                _, result = run_market_case(self.s,code,'seed',input_snapshot(read_json(folder/'chart.json')),args)
                self.assertEqual(result.outputs[0].values,(None,None,30.,None,final))
        self.assertEqual(len(identities),2)

    def test_seed_dynamic_selection_between_pinned_feeds(self):
        folder = D/'library-archives'
        for v in (5,6):
            args = context_inputs(folder/'contexts.json', market_inputs=True)
            binding,_ = args['context_sources'][0]
            args['context_sources'] = []
            for name, value in (('FEED', 1), ('SECOND', 2)):
                text = ''.join(f'1970010{i}T,{value},{value},{value},{value},0\n' for i in range(1,6))
                snap = input_snapshot(dict(archive(edition(text)),symbol=name))
                ctx = replace(binding.context,symbol=snap.data.symbol,context_id=snap.data.context_id)
                args['context_sources'].append((replace(binding,context=ctx,snapshot_id=snap.sha256),market_source(snap)))
            code = f'''//@version={v}
indicator("Archives",dynamic_requests=true)
feed = bar_index%2==0?"FEED":"SECOND"
plot(request.seed("seed_demo",feed,close))'''
            _,result = run_market_case(self.s,code,'feeds',input_snapshot(read_json(folder/'chart.json')),args)
            self.assertEqual(result.outputs[0].values,(1.,2.,1.,2.,1.))

    def test_ignore_invalid_symbol_uses_evidence_and_selected_input(self):
        from packages.contracts.inputs import settings_for
        from packages.contracts.optional_symbols import resolve_nodes
        from packages.contracts.prepared_requests import resolved_requests
        catalog = dict(schema_version='openpine.symbol-catalog.1',source='seed_demo',
                       unknown_symbols=['OPENPINE-SEED:seed_demo/UNKNOWN'])
        for version in (5,6):
            program = self.s.compile(f'''//@version={version}
indicator("Ignore")
opt=input.bool(false)
plot(request.seed("seed_demo","UNKNOWN",close,opt))''')
            for ignore in (True,False):
                nodes = tuple(resolved_requests(program,settings_for(program,{'opt':ignore})))
                with self.assertRaises(ValueError):
                    resolve_nodes(nodes,[],None)
                if ignore:
                    self.assertEqual(resolve_nodes(nodes,[],catalog)[0]['resolution'],'unknown_symbol')
                else:
                    with self.assertRaises(ValueError):
                        resolve_nodes(nodes,[],catalog)

    def test_seed_rejects_bad_files(self):
        row = '20240229T,1,1,1,1,0'
        good = edition(row)
        for payload in [archive(good,key='b'),archive(good,good),archive(dict(good,csv=row+'\n')),
                        *(archive(edition(x)) for x in ('',row+'\n'+row,row+'\n\n',row+' ',
                          row.replace('2024','2023'),row.replace('1,1','1,0'),row[:-1]+'-1',row[:-1]+'nan'))]:
            with self.assertRaises(OpenPineError):
                input_snapshot(payload)

    def test_intrabar_windows_reject_incomplete_or_contradictory_evidence(self):
        for bad in (WINDOW[:1],WINDOW[::-1], [WINDOW[0],[31000,*WINDOW[1][1:]]],
                    [WINDOW[0],WINDOW[1][:-1]+[.76]], [WINDOW[0],[30000,101,102,99,100,.75]]):
            with self.assertRaises(OpenPineError):
                input_snapshot(window(bad))
        with self.assertRaises(OpenPineError):
            input_snapshot(dict(window(WINDOW),trade_prints=[[0,[[0,100,1,'sell']]]]))

    def test_confirmed_renko_request_and_restore(self):
        payload = window(WINDOW)
        payload['intrabar_ohlcv'] = [[60000,[[t+60000,*rest] for t,*rest in WINDOW]]]
        snap = input_snapshot(payload)
        self.assertEqual(snapshot_from_payload(snapshot_payload(snap)),snap)
        program = self.s.compile('''//@version=6
indicator("Lower closes")
id=ticker.renko("TEST:LOTS","Traditional",1,true,"Close")
plot(request.security(id,"1",close))
''')
        def driver():
            return self.s.stream_driver(program,market_source(snap),None,
                primary_context=MarketContext('strategy','TEST:LOTS','1','uploaded-file.1'))
        continuous = driver()
        continuous.run()
        expected = continuous.finish(data_identity(snap.data))
        self.assertEqual(expected.outputs[0].values[:2],(None,101.))
        saved = []
        driver().run(pause_after=1,checkpoint=lambda d:saved.append(loads(canonical(d.checkpoint()))))
        resumed = driver()
        resumed.restore(saved[0])
        resumed.run()
        self.assertEqual(resumed.finish(data_identity(snap.data)),expected)

    def test_renko_fixed_grid_off_boundary_and_reversal(self):
        for sign in (-1, 1):
            c = SyntheticCandles(CandleView('renko','close','Traditional',2.,1,False))
            bricks = []
            for i, x in enumerate((10.4,12.,10.,8.)):
                price = x * sign
                frame = BarFrame('test',i,i*60000,price,price,price,price,1.)
                bricks.extend((b.open,b.close) for b in c.advance(frame,visible_at=(i+1)*60000))
            self.assertEqual(bricks,[(10*sign,12*sign),(10*sign,8*sign)])

    def test_pointfigure_hl_gap_reaches_far_extreme_in_both_directions(self):
        for sign in (-1, 1):
            c = SyntheticCandles(CandleView('pointfigure','hl','Traditional',1.,3,False))
            c.advance(BarFrame('t',0,0,96.*sign,96.*sign,96.*sign,96.*sign),visible_at=60000)
            for i,(high,low) in enumerate(((100,96),(101,90),(96,92)),1):
                hi, lo = (high,low) if sign == 1 else (-low,-high)
                frame = BarFrame('t',i,i*60000,lo,hi,hi,lo)
                bars = c.advance(frame,visible_at=(i+1)*60000)
                self.assertEqual([x.close for x in bars],[101*sign] if i==3 else [])
            self.assertEqual(c.projection(),(100.*sign,92.*sign))

    def test_swing_order_and_publication_clock(self):
        for kind in ('pointfigure','kagi','renko'):
            view = CandleView(kind,'close','Traditional',1.,2,False)
            c = SyntheticCandles(view)
            frame = BarFrame('test',0,0,100.,100.,100.,100.,1.)
            c.advance(frame,visible_at=60000)
            lower = [[60000,100,104,100,104,.5],[90000,104,104,100,100,.5]]
            result = c.advance(replace(frame,time=60000,high=104.),visible_at=120000,lower=lower)
            self.assertEqual([x.close for x in result],
                             [101.,102.,103.,104.,102.,101.,100.] if kind=='renko' else [104.])
            self.assertTrue(all(x.observation_time_ms==120000 for x in result))
            restored = SyntheticCandles(view)
            restored.restore(c.state(),2,60000)
            self.assertEqual(c.state(),restored.state())

    def test_footprint_uses_each_child_direction(self):
        d = D/'footprint'
        args = context_inputs(d/'contexts.json',market_inputs=True)
        binding,_ = args['context_sources'][0]
        rows = [[0,9.5,10.5,9.5,10.5,3],[20000,10.5,10.5,9.5,9.5,4],[40000,9.5,10.5,9.5,10.5,1]]
        snapshot = input_snapshot(dict(schema_version='openpine.market-input.5',
            data=read_json(d/'lower.json'),intrabar_ohlcv=[[0,rows]]))
        args['context_sources'] = [(replace(binding,snapshot_id=snapshot.sha256),market_source(snapshot))]
        program = self.s.compile('//@version=6\nindicator("Volume")\nf=request.footprint(2)\nplot(na(f)?na:f.delta())')
        chart = input_snapshot(read_json(d/'primary.json'))
        driver = self.s.stream_driver(program,market_source(chart),None,**args)
        driver.run()
        self.assertEqual(driver.finish(data_identity(chart.data)).outputs[0].values[0],3.-4.+1.-2.+3.-4.)
