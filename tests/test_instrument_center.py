import tempfile
import unittest
from unittest.mock import patch

from apps.openpine.bootstrap import local_services
from apps.openpine.history_service import HistoryJobs
from apps.openpine.instrument_center import get,post,failure,observe_terms
from packages.contracts.market import InstrumentKey,InstrumentMetadata
from packages.marketdata.registry import adapter
from packages.marketdata.transport import RequestControl
from packages.storage import instrument_catalog as catalog
from tools.catalog_growth import run


class InstrumentTests(unittest.TestCase):
    def setUp(self):
        root=self.enterContext(tempfile.TemporaryDirectory())
        manager=self.enterContext(local_services(root))
        self.h=self.enterContext(HistoryJobs(manager,start=False))
        self.repo=self.h.repository

    def add(self,symbol,t=100):
        key=InstrumentKey.from_pine(symbol)
        meta=InstrumentMetadata(key,'BTC','USDT','TRADING','0.01','1',t)
        self.repo.upsert_instrument(meta)
        return key

    def test_offline_binance_never_opens_public_transport(self):
        from packages.marketdata.catalog import binance_catalog
        def offline(path,params,control):
            raise OSError('offline')
        with patch('packages.marketdata.registry.transport',side_effect=AssertionError('unexpected network')):
            with self.assertRaises(OSError):binance_catalog(offline)

    def test_histories_and_rename(self):
        old=self.add('BINANCE:OLD')
        new=self.add('BINANCE:BTCUSDT',200)
        self.add('GATE:BTC_USDT',200)
        self.add('BYBIT:BTCUSDT.LINEAR',200)
        post(self.h,'rename',dict(alias=old.pine_symbol,symbol=new.pine_symbol,observed_at=201))
        params=dict(symbol=old.pine_symbol,as_of='101')
        self.assertEqual(get(self.h,'details',params)['instrument']['symbol'],old.pine_symbol)
        details=get(self.h,'details',dict(params,as_of='201'))
        self.assertEqual(details['instrument']['symbol'],new.pine_symbol)
        self.assertEqual(details['alternatives'],['GATE:BTC_USDT'])
        self.assertEqual(details['related'],['BYBIT:BTCUSDT.LINEAR'])
        self.assertEqual(details['aliases'][0]['alias'],old.pine_symbol)
        self.assertEqual(get(self.h,'catalog',dict(as_of='101',trading='1'))['rows'][0]['symbol'],old.pine_symbol)
        self.assertFalse(get(self.h,'catalog',dict(as_of='201',trading='1',q='OLD'))['rows'])

    def test_contract_history(self):
        key=self.add('BYBIT:BTCUSDT.LINEAR')
        payload=dict(symbol=key.pine_symbol,observed_at=200,terms=dict(expiry_ms=500,listed_ms=150,
            multiplier='1',timezone='Europe/Moscow',sessions=[[1,90,120]],holidays=['2026-01-01']))
        post(self.h,'terms',payload)
        post(self.h,'terms',dict(payload,observed_at=250,terms={'multiplier':'2'}))
        self.assertEqual(catalog.page(self.repo,as_of=199)['rows'][0]['terms'],{})
        self.assertEqual(catalog.page(self.repo,as_of=200)['rows'][0]['terms']['multiplier'],'1')
        self.assertEqual(catalog.page(self.repo,as_of=300)['rows'][0]['terms']['multiplier'],'2')
        self.assertFalse(catalog.page(self.repo,as_of=500,trading=True)['rows'])
        for terms in [dict(expiry_ms=100),dict(multiplier='-1'),dict(sessions=[[1,60,30]])]:
            with self.assertRaises(ValueError):post(self.h,'terms',dict(payload,observed_at=300,terms=terms))
        observe_terms(self.h,key,'expiry',[{'expiry_ms':600,'multiplier':4}],'test')
        self.assertEqual(catalog.revisions(self.repo,key)[0]['terms']['multiplier'],'4')

    def test_matrix_has_separate_negative_evidence(self):
        key=self.add('BYBIT:BTCUSDT.LINEAR')
        task=post(self.h,'probe',dict(profile=key.profile))
        failure(self.h,self.repo.request(task['task_id']),OSError('HTTP 451'),'mock')
        rows=get(self.h,'matrix',{})
        self.assertEqual(len(rows),38)
        self.assertEqual(next(r for r in rows if r['profile']==key.profile)['channels']['quotes']['status'],'RESTRICTED')

    def test_import_never_pretends_to_be_live_data(self):
        data={'columns':['secid','registryclosedate','value','currencyid'],'data':[['SBER','2025-01-01',5.0,'RUB']]}
        result=post(self.h,'dividends',dict(symbol='MOEX:SBER',iss={'dividends':data}))
        self.assertEqual(result['inserted'],1)
        with self.assertRaises(ValueError):post(self.h,'dividends',dict(symbol='MOEX:GAZP',iss={'dividends':data}))
        self.assertFalse(self.h.capabilities()[-6]['observations'])

    def test_kraken_fee_inventory_is_authoritative(self):
        source=adapter(InstrumentKey.from_pine('KRAKEN:XBTUSD'))
        names={f'X{i}USD':{} for i in range(150)}
        def api(name,control,**params):
            if params.get('info')=='fees':return names
            return {k:dict(altname=k,wsname=k[:-3]+'/USD') for k in params['pair'].split(',')}
        with patch.object(source,'_spot',side_effect=api):
            self.assertEqual(len(list(source._spot_batches(None))),150)
        with patch.object(source,'_spot',side_effect=[names,{}]):
            with self.assertRaises(ValueError):list(source._spot_batches(None))

    def test_futures_by_source_inventory(self):
        source=adapter(InstrumentKey.from_pine('KRAKEN:PF_XBTUSD.FUTURES'))
        names=[f'PF_A{i}USD' for i in range(41)]
        def api(name,control,**params):
            if name=='instruments/status':return dict(instrumentStatus=[dict(tradeable=n) for n in names])
            return dict(serverTime='2026-01-01T00:00:00Z',tickers=[dict(symbol=n,last=2,bid=1,ask=3,vol24h=4)
                                                                for n in params['symbol'].split(',')])
        with patch.object(source,'_future',side_effect=api):
            self.assertEqual(len(list(source.quotes())),41)
        with patch.object(source,'_future',side_effect=[api('instruments/status',None),dict(tickers=[])]):
            with self.assertRaises(ValueError):list(source.quotes())

    def test_gate_partial_never_invents_24h_qty(self):
        source=adapter(InstrumentKey.from_pine('GATE:BTC_USDT.LINEAR'))
        rows=[dict(name='BTC_USDT',last_price='100',funding_rate='-0.01',position_size='3')]
        with patch.object(source,'get',return_value=rows):
            row,=list(source.sample_quotes(RequestControl(timeout=200)))
        self.assertEqual(row['last'],100)
        self.assertEqual(row['funding'],-.01)
        self.assertNotIn('volume',row)

    def test_option_restart(self):
        key=self.add('DERIBIT:BTC-26MAR27-40000-C.OPTION')
        self.repo.save_option_part('BTC',100,[self.repo.instrument(key)])
        source=adapter(key)
        source.progress=self.repo
        control=RequestControl()
        with patch.object(control,'wait'),patch.object(source,'server_time',return_value=200),patch.object(
                source,'_catalog',return_value=[]) as calls,patch.object(source,'_get',return_value={'option':['26MAR27']}):
            result=source.discover(control)
        self.assertNotIn('BTC',[c.args[0] for c in calls.call_args_list])
        self.assertEqual(result[0].observed_at,200)
        self.assertIsNone(self.repo.option_part('BTC',200))

    def test_catalogue_reopen(self):
        self.assertEqual(run(1001)['current'],1000)
