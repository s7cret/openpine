"""Funding ownership, L2 consumption, rollover and isolated loss boundaries."""
from decimal import Decimal
import tempfile
import unittest

from apps.openpine.bootstrap import local_services
from apps.openpine.history_service import HistoryJobs
from apps.openpine.exchange_center import get,post
from packages.contracts.market import InstrumentKey
from packages.simulation.isolated import replay


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        manager=self.enterContext(local_services(self.enterContext(tempfile.TemporaryDirectory())))
        self.h=self.enterContext(HistoryJobs(manager,start=False))
        self.key=InstrumentKey.from_pine('BYBIT:BTCUSDT.LINEAR')
        self.defaults=dict(symbol=self.key.pine_symbol,start=0,stop=100,as_of=100,execution='depth')
        self.store=self.h.event_store()

    def book(self,t,price=100,qty=3):
        self.store.save(self.key,'book',({'time_ms':t,'bids':[[price-1,qty]],'asks':[[price,qty]]},),t)

    def simulate(self,orders,**options):
        return post(self.h,'replay',{**self.defaults,'orders':orders,**options})['result']

    def test_partial_liquidity_and_maker_priority(self):
        self.book(1,100,2)
        self.book(3,95,2)
        orders=[dict(time_ms=2,quantity=3),dict(time_ms=2,quantity=2,limit=96),dict(time_ms=2,quantity=1,limit=97)]
        result=self.simulate(orders,maker='-.001',taker='.002')
        self.assertEqual([(r['price'],r['role']) for r in result['fills']],[('100','taker'),('97','maker'),('96','maker')])
        self.assertEqual(result['rejections'][0]['quantity'],'1')
        self.assertEqual(result['pending'][0]['quantity'],'1')
        self.assertEqual(Decimal(result['fees']),Decimal('.207'))
        self.assertEqual(result,self.simulate(orders,maker='-.001',taker='.002'))

    def test_collateral_and_forced_liquidation(self):
        self.book(1)
        self.store.save(self.key,'premium',({'time_ms':3,'mark':60},),4)
        result=self.simulate([dict(time_ms=2,quantity=1)],capital=100,leverage=5,taker=0)
        self.assertEqual(result['liquidations'][0]['time_ms'],4)
        self.assertEqual(Decimal(result['insurance']),20)
        self.assertEqual(Decimal(result['equity']),80)
        self.assertEqual(Decimal(result['margin']),0)
        denied=self.simulate([dict(time_ms=2,quantity=1)],capital=10,leverage=5,taker=0)
        self.assertEqual(denied['rejections'][0]['reason'],'insufficient_collateral')
        self.assertFalse(denied['fills'])

    def test_expiry_roll_preserves_quantity(self):
        self.book(1)
        result=self.simulate([dict(time_ms=2,quantity=1)],taker=0,rolls=[
            dict(time_ms=4,price=105,next_price=110,symbol='BYBIT:BTCUSDT-2030.LINEAR'),
            dict(time_ms=7,price=112)])
        self.assertEqual(Decimal(result['equity']),10007)
        self.assertEqual([r['source'] for r in result['fills']],['depth','settlement','roll','settlement'])
        self.assertEqual(Decimal(result['position']),0)

    def test_inverse_delayed_funding_uses_earlier_quantity(self):
        orders=[dict(time_ms=1,price='100',quantity=3),dict(time_ms=2,price='120',quantity=-3)]
        legs=[dict(books=[],marks=[],funding=[dict(time_ms=2,received_at=3,price=100,rate='.1')])]
        result=replay(orders,legs,dict(taker=0,inverse=True),3)
        self.assertEqual(Decimal(result['funding']),Decimal('-.003'))
        self.assertAlmostEqual(float(result['realized']),.005)
        self.assertEqual(Decimal(result['position']),0)
        self.assertEqual(Decimal(replay(orders,legs,dict(taker=0,inverse=True),2)['funding']),0)

    def test_duplicate_snapshot_does_not_replenish_liquidity(self):
        row=dict(time_ms=1,asks=[[100,1]],bids=[[99,1]])
        legs=[dict(books=[row,dict(row,received_at=3)],marks=[],funding=[])]
        result=replay([dict(time_ms=2,quantity=1),dict(time_ms=4,quantity=1)],legs,dict(execution='depth'),4)
        self.assertEqual(len(result['fills']),1)
        self.assertEqual(result['rejections'][0]['reason'],'insufficient_depth')

    def test_invalid_cut_and_gaps(self):
        self.assertEqual(get(self.h,'profile',{})['defaults']['execution'],'journal')
        self.book(6)
        for kwargs in ({'as_of':2},{'leverage':300},{'inverse':True},{'maker':100},{}):
            with self.assertRaises(ValueError):self.simulate([dict(time_ms=5,quantity=1)],**kwargs)
        self.store.save(self.key,'book',({'kind':'gap','time_ms':7},),7)
        with self.assertRaisesRegex(ValueError,'Gap'):self.simulate([dict(time_ms=8,quantity=1)])
