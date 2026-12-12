"""Verify the reviewed inventory separately from the family-specific numerical tests."""
from collections import Counter
import hashlib
import json
import unittest

from packages.contracts.wire import read_json
from tools.numeric_batch import family
from tools.specification import ROOT


class NumericBatchTests(unittest.TestCase):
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
        self.assertEqual(Counter(k[3] for k in keys), {'math': 128, 'ta': 273, 'array': 108})
        self.assertEqual(Counter(k[0] for k in keys), {1: 62, 2: 64, 3: 62, 4: 120, 5: 102, 6: 99})
        # Baseline 51d1a77b. Keep the same overload IDs even when verdicts change.
        payload = json.dumps(sorted(keys), separators=(',', ':')).encode()
        self.assertEqual(hashlib.sha256(payload).hexdigest(),
                         '661f233dc57bed7cd5d809ad9ccb913f795daf2e08d7e933b15b70af29ada671')
