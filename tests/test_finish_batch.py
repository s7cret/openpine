"""Verify the reviewed inventory separately from the family-specific contract tests."""
from collections import Counter
import hashlib
import json
import unittest

from packages.contracts.wire import read_json
from tools.finish_batch import family
from tools.specification import ROOT


class FinishBatchTests(unittest.TestCase):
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
                    from tools import all_batch, all_num, all_coll, all_trading, all_ui
                    self.assertEqual(group, all_batch.family(v,row))
                    prior = {'num':all_num,'coll':all_coll,'str':all_coll,'ui':all_ui,
                             'time':all_ui,'strategy':all_trading,'data':all_trading}[group]
                    self.assertIsNotNone(prior.gap(v,row))
                    self.assertEqual(row['category'], 'functions')
                    suffix = row['entry_id'].partition(':overload:')[2]
                    keys.append((v, row['name'], suffix or '—', group))
        self.assertEqual(Counter(k[3] for k in keys),
                         {'num': 65, 'coll': 18, 'str': 14, 'ui': 32, 'time': 21, 'strategy': 51, 'data': 53})
        self.assertEqual(Counter(k[0] for k in keys), {1: 37, 2: 43, 3: 23, 4: 31, 5: 56, 6: 64})
        # Baseline 844e6572. Keep the same overload IDs even when verdicts change.
        payload = json.dumps(sorted(keys), separators=(',', ':')).encode()
        self.assertEqual(hashlib.sha256(payload).hexdigest(),
                         'c96aa48404a6c4b2815e90f127052898133cf03d2ee7df327d3ada2d3890773c')
