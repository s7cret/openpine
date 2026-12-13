"""Verify the reviewed inventory separately from the family-specific contract tests."""
from collections import Counter
import hashlib
import json
import unittest

from packages.contracts.wire import read_json
from tools.depth_batch import family
from tools.specification import ROOT


class DepthBatchTests(unittest.TestCase):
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
                if group is not None:
                    self.assertEqual(row['category'], 'functions')
                    suffix = row['entry_id'].partition(':overload:')[2]
                    keys.append((v, row['name'], suffix or '—', group))
        self.assertEqual(Counter(k[3] for k in keys),
                         {'strings': 53, 'num': 99, 'strategy': 49, 'coll': 122, 'draw': 88, 'visual': 50, 'time': 34})
        self.assertEqual(Counter(k[0] for k in keys), {1: 1, 2: 2, 3: 14, 4: 111, 5: 198, 6: 169})
        # Baseline 59886433. Keep the same overload IDs even when verdicts change.
        payload = json.dumps(sorted(keys), separators=(',', ':')).encode()
        self.assertEqual(hashlib.sha256(payload).hexdigest(),
                         '6537fad974564168793fc80ec04234d78853e79cc933fd9475a59979ed79fa70')
