"""Cross-links from the offline manual to packaged execution cases."""
import unittest

from apps.ui.manual_examples import _inventory, extra_examples, spellings
from apps.ui.reference import records, ROOT


class ManualExamples(unittest.TestCase):
    def test_examples_are_real_cases_in_the_selected_language(self):
        for v in range(1,7):
            names = {r['name'] for r in records(v)}
            inventory = {(p, key) for p,key,_ in _inventory()[v]}
            links = set()
            for item in extra_examples(v):
                path = ROOT/item['provenance']
                self.assertIn((path,item['source_id']),inventory)
                self.assertEqual(item['code'],path.read_bytes().decode('utf-8-sig'))
                self.assertLessEqual(len(item['code'].encode()),65536)
                self.assertFalse(links.intersection(item['names']))
                self.assertTrue(set(item['names']) <= names & spellings(item['code']))
                links.update(item['names'])
            self.assertIn('ta.ema' if v>=5 else 'ema', links)

    def test_titles_and_comments_cannot_supply_a_function_example(self):
        names = spellings('plot(ta.sma(close, 5), "ta.rsi(x,3)") // ta.ema(close, 2)')
        self.assertIn('ta.sma',names)
        self.assertNotIn('ta.ema',names)
        self.assertNotIn('ta.rsi',names)
