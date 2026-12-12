"""Verify the reviewed inventory separately from the family-specific contract tests."""
from collections import Counter
import hashlib
import json
import unittest

from packages.contracts.wire import read_json
from tools.environment_batch import family
from tools.specification import ROOT


class EnvironmentBatchTests(unittest.TestCase):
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
            'calendar': 95, 'ticker': 61, 'visual': 84, 'objects': 94, 'text': 68, 'scalar': 37, 'inputs': 55})
        self.assertEqual(Counter(k[0] for k in keys), {1: 32, 2: 37, 3: 36, 4: 129, 5: 142, 6: 118})
        # Baseline 9ebec6e2. Keep the same overload IDs even when verdicts change.
        payload = json.dumps(sorted(keys), separators=(',', ':')).encode()
        self.assertEqual(hashlib.sha256(payload).hexdigest(),
                         '4a13e05640a30799f4e324dbc4560cb4ae175590825ca146e2753b88bcc22399')
