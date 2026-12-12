"""Verify the reviewed inventory separately from the family-specific contract tests."""
from collections import Counter
import hashlib
import json
import unittest

from packages.contracts.wire import read_json
from tools.trading_batch import family
from tools.specification import ROOT


class TradingBatchTests(unittest.TestCase):
    def test_inventory_matches_reviewed_partial_overloads(self):
        snapshot = ROOT / read_json(ROOT / 'spec/lock.json')['snapshot']
        keys = []
        for v in range(1, 7):
            entries = read_json(snapshot / f'reference/v{v}.json')['entries']
            for row in entries:
                group = family(v, row)
                if group is not None:
                    self.assertEqual(row['category'], 'functions')
                    suffix = row['entry_id'].partition(':overload:')[2]
                    keys.append((v, row['name'], suffix or '—', group))
        self.assertEqual(Counter(k[3] for k in keys), {
            'strategy': 153, 'array': 75, 'matrix': 65, 'map': 22, 'visual': 78, 'inputs': 55, 'data': 47})
        self.assertEqual(Counter(k[0] for k in keys), {1: 27, 2: 28, 3: 27, 4: 48, 5: 177, 6: 188})
        # Baseline 27c16b46. Keep the same overload IDs even when verdicts change.
        payload = json.dumps(sorted(keys), separators=(',', ':')).encode()
        self.assertEqual(hashlib.sha256(payload).hexdigest(),
                         'e48fe2bc2dd1c60b38a7c7c57739d3ba93cc6b57a12840aa6bdcb50553244c92')
