from decimal import Decimal
import tempfile
import unittest

from packages.contracts.market import InstrumentKey
from packages.contracts.model import HistoricalBar
from packages.marketdata.futures_roll import continuous
from packages.simulation.derivatives import replay
from packages.storage.venue_events import EventStore


def bar(t,p):
    return HistoricalBar(t,p,p,p,p,10.)


def book(t,bid,ask):
    return {'time_ms':t,'bids':[[bid,3]], 'asks':[[ask,2],[ask+1,2]]}


def order(t,q):
    return {'time_ms':t,'quantity':q}


class RollTests(unittest.TestCase):
    def test_rolls_pin_preceding_closes_and_preserve_earlier_values(self):
        legs=[dict(symbol='A',expiry_ms=30,bars=[bar(0,98),bar(10,100)]),
              dict(symbol='B',expiry_ms=50,bars=[bar(10,110),bar(20,121),bar(30,132)]),
              dict(symbol='C',expiry_ms=70,bars=[bar(30,130),bar(40,140)])]
        raw=continuous(legs,lead_ms=10)
        self.assertEqual([b.close for b in raw['bars']], [98,100,121,132,140])
        adjusted=continuous(legs,'difference',lead_ms=10)
        self.assertEqual([b.close for b in adjusted['bars']], [98,100,111,122,132])
        ratio=continuous(legs,'ratio',lead_ms=10)
        self.assertAlmostEqual(ratio['bars'][2].close,110)
        self.assertAlmostEqual(ratio['bars'][-1].close,120*140/130)
        self.assertEqual([r['anchor_ms'] for r in ratio['rolls']],[10,30])

    def test_missing_overlap_or_late_roll_fails(self):
        a=dict(symbol='A',expiry_ms=20,bars=[bar(10,10)])
        b=dict(symbol='B',expiry_ms=30,bars=[bar(20,11)])
        for rows in ([a,b],[dict(a,roll_ms=21),b],[b,a],[a,a]):
            with self.assertRaises(ValueError):
                continuous(rows,'difference')


class DerivativeReplayTests(unittest.TestCase):
    def test_l2_sweep_quote_fees_and_funding_before_same_time_exit(self):
        result=replay([order(10,3),order(30,-3)],[book(10,99,100),book(20,110,111)],
                      [dict(time_ms=30,rate=.001,price=105)],fee_rate=.001)
        self.assertEqual([f['price'] for f in result['fills']],['100','101','110'])
        self.assertEqual(Decimal(result['fees']),Decimal('.631'))
        self.assertEqual(Decimal(result['funding']),Decimal('-.315'))
        self.assertAlmostEqual(float(result['net']),28.054)

    def test_inverse_short_and_reversal(self):
        result=replay([order(10,-1),order(20,2),order(30,-1)],
                      [book(10,200,201),book(20,99,100),book(30,200,201)],
                      [dict(time_ms=15,rate=.01,price=125)],inverse=True,multiplier=10)
        self.assertEqual(result['settlement_unit'],'base')
        self.assertEqual(Decimal(result['net']),Decimal('.1008'))
        self.assertEqual(result['position'],'0')

    def test_depth_cannot_be_reused_or_known_in_advance(self):
        late=dict(book(10,99,100),received_at=20)
        with self.assertRaises(ValueError):
            replay([order(15,1)],[late],[])
        with self.assertRaises(ValueError):
            replay([order(20,3),order(21,2)],[late,dict(late,received_at=21)],[])
        with self.assertRaises(ValueError):
            replay([order(30,1)],[book(10,110,100)],[])

    def test_saved_rows_as_of_cut_and_offline_restart(self):
        key=InstrumentKey.from_pine('DERIBIT:BTC-PERPETUAL')
        orders=[order(11,1),order(22,-1)]
        with tempfile.TemporaryDirectory() as root:
            store=EventStore(root)
            store.save(key,'book',(book(10,99,100),),11)
            store.save(key,'book',(book(20,120,121),),22)
            store.save(key,'funding',(dict(time_ms=18,rate=.01,price=110),),20)
            store.save(key,'funding',(dict(time_ms=18,rate=.02,price=110),),25)
            def run(storage,cut):
                return replay(orders,storage.read(key,'book',0,30),storage.read(key,'funding',0,30),as_of=cut)
            self.assertEqual(Decimal(run(store,23)['net']),Decimal('18.9'))
            self.assertEqual(Decimal(run(store,26)['net']),Decimal('17.8'))
            self.assertEqual(run(store,23),run(EventStore(root),23))
