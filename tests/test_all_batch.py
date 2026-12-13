"""Verify the reviewed inventory separately from the family-specific contract tests."""
from collections import Counter
import hashlib
import json
import unittest

from packages.contracts.wire import read_json
from tools.all_batch import family
from tools.specification import ROOT


class AllBatchTests(unittest.TestCase):
    def test_inventory_matches_reviewed_partial_overloads(self):
        snapshot = ROOT / read_json(ROOT / 'spec/lock.json')['snapshot']
        keys = []
        for v in range(1, 7):
            entries = read_json(snapshot / f'reference/v{v}.json')['entries']
            for row in entries:
                group = family(v, row)
                if group == 'strategy':
                    from tools.trading_batch import family as trading_family
                    self.assertEqual(trading_family(v,row), 'strategy')
                if group == 'data':
                    from tools.trading_batch import family as trading_family
                    from tools.environment_batch import family as environment_family
                    self.assertTrue(trading_family(v,row)=='data' or environment_family(v,row)=='ticker', row['name'])
                if group is not None:
                    self.assertEqual(row['category'], 'functions')
                    suffix = row['entry_id'].partition(':overload:')[2]
                    keys.append((v, row['name'], suffix or '—', group))
        self.assertEqual(Counter(k[3] for k in keys),
                         {'num': 216, 'coll': 100, 'str': 37, 'ui': 87, 'time': 57, 'strategy': 53, 'data': 80})
        self.assertEqual(Counter(k[0] for k in keys), {1: 92, 2: 99, 3: 90, 4: 66, 5: 153, 6: 130})
        # Baseline 9a63efca. Keep the same overload IDs even when verdicts change.
        payload = json.dumps(sorted(keys), separators=(',', ':')).encode()
        self.assertEqual(hashlib.sha256(payload).hexdigest(),
                         '6e1ce3f6586221d252cecb700141dd10d58aab359911e327a3eb9dc2c228b3f3')
