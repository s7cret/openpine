"""Revalue the ordered fills of a real, finished Pine strategy job offline."""
from decimal import Decimal
from pathlib import Path
import tempfile
import time
import unittest

from apps.openpine.bootstrap import local_manager, local_services
from apps.openpine.history_service import HistoryJobs
from apps.openpine.venue_tools import offline
from packages.contracts.market import InstrumentKey
from packages.contracts.wire import read_json
from packages.marketdata.providers import input_snapshot


class StrategyReplayTests(unittest.TestCase):
    def test_partial_closes_and_funding_are_reproducible(self):
        folder = Path(__file__).resolve().parents[1]/'examples/account-ledger'
        key = InstrumentKey('bybit', 'inverse', 'BTCUSD')
        bars = read_json(folder/'bars.json')
        bars['data']['symbol'] = key.pine_symbol
        root = self.enterContext(tempfile.TemporaryDirectory())
        with local_manager(root) as manager:
            program = manager.freeze_input(dict(source=(folder/'partial.pine').read_text(), source_name='partial.pine'))
            snapshot = manager.market.save(input_snapshot(bars))
            job = manager.submit(dict(schema_version='openpine.job-request.2', input_ref=program,
                                      snapshot_id=snapshot, timeout_seconds=60))['job_id']
            deadline = time.monotonic()+120
            while time.monotonic() < deadline:
                state = manager.get(job)
                if state['status'] in ('succeeded','failed','timed_out','cancelled'):
                    break
                time.sleep(.05)
            self.assertEqual(state['status'], 'succeeded', state)
        with local_services(root) as services, HistoryJobs(services, start=False) as history:
            store = history.event_store()
            store.save(key, 'funding', (dict(time_ms=200000000, price='100', rate='.01'),), 200000100)
            args = dict(symbol=key.pine_symbol, start=0, stop=400000000, as_of=400000000, job_id=job)
            from apps.openpine.exchange_center import post
            projected = post(history,'replay',dict(args,inverse=True,taker=0))
            self.assertEqual(projected['snapshot_id'],snapshot)
            self.assertEqual(Decimal(projected['result']['funding']),Decimal('-.0004'))
            self.assertEqual([Decimal(r['quantity']) for r in projected['result']['fills']],[4,-2,-2])
            linear = offline(history, 'replay', args)
            self.assertEqual(linear['snapshot_id'], snapshot)
            self.assertEqual(Decimal(linear['result']['funding']), -4)
            self.assertEqual(Decimal(linear['result']['realized']), 0)
            inverse = offline(history, 'replay', dict(args, inverse=True))
            self.assertEqual(inverse, offline(history, 'replay', dict(args, inverse=True)))
            result = inverse['result']
            self.assertEqual([Decimal(f['quantity']) for f in result['fills']], [4,-2,-2])
            self.assertEqual([Decimal(f['price']) for f in result['fills']], [100,110,90])
            self.assertEqual(Decimal(result['funding']), Decimal('-.0004'))
            self.assertAlmostEqual(float(result['realized']), 4/100-2/110-2/90)
            for invalid in [dict(start=200000000), dict(stop=345600000), dict(as_of=300000000),
                            dict(symbol='BYBIT:ETHUSD.INVERSE'), dict(orders=[])]:
                with self.assertRaises(ValueError):
                    offline(history, 'replay', dict(args, **invalid))
