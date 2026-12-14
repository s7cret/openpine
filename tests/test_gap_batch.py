"""Count implementation gaps independently of the current function status."""
import hashlib
import json
import unittest
from collections import Counter

from tools import finish_batch, finish_coll, finish_num, finish_trading, finish_ui, gap_batch
from tools.specification import load_snapshot


class GapInventoryTests(unittest.TestCase):
    def test_exact_implementation_remainder(self):
        snapshot = load_snapshot()
        keys = []
        prior = dict(coll=finish_coll,str=finish_coll,num=finish_num,strategy=finish_trading,
                     data=finish_trading,ui=finish_ui,time=finish_ui)
        for version in range(1,7):
            for row in snapshot.references[version]['entries']:
                old = finish_batch.family(version,row)
                decision = prior[old].verdict(version,row) if old else None
                group = gap_batch.family(version,row)
                self.assertEqual(group is not None, bool(decision and decision[0]=='IMPLEMENTATION_GAP'))
                if group:
                    keys.append((version,row['name'],row['entry_id'].partition(':overload:')[2] or '—',group))
        self.assertEqual(len(keys),len(gap_batch.SCOPE))
        self.assertEqual(Counter(k[-1] for k in keys),dict(strategy=14,context=11,text=6,random=5))
        self.assertEqual(hashlib.sha256(json.dumps(sorted(keys),separators=(',',':')).encode()).hexdigest(),
                         '79f20475ae8f78e680f40f07611c8280a70f8c580658ef9ad49686cce8dcbbd6')
