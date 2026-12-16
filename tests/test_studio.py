"""External CSV alignment, missing observations and versioned offline hints."""
import unittest

from apps.ui.laboratory import compare_page, timestamp
from apps.ui.studio import reference


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.page = dict(start=12, bars=[dict(time=1000,close=1),dict(time=3000,close=2)],
                         outputs=[dict(title='X',values=[None,0.12])])
        self.options = dict(time='UTC',mapping={'close':'Price','#1 X':'Output'},separator=';')
        self.csv = 'UTC;Price;Output\n1;1;na\n1970-01-01T01:00:03+01:00;2;0,12'

    def compare(self, raw, **options):
        return compare_page(self.page,{**self.options, **options, 'csv':raw})

    def test_external_comparison(self):
        report = self.compare(self.csv)
        self.assertEqual(report['matched_times'],2)
        self.assertEqual(report['status'],'equal')
        self.assertEqual(report['visual'],'unverified')
        self.assertEqual(self.compare(self.csv+'1',absolute=.002)['status'],'equal')
        self.assertEqual(self.compare(self.csv+'1',relative=.02)['status'],'equal')
        self.assertEqual(self.compare(self.csv+'1')['first']['bar'],13)
        self.assertEqual(self.compare(self.csv.replace('na','0'))['first']['kind'],'series')
        self.assertEqual(self.compare('UTC;Price;Output\n1;2;na\n2;2;0')['counts'],
                         dict(data=1,extra_reference=1,missing_reference=1))

    def test_ambiguous_and_invalid_inputs(self):
        for raw in [self.csv+'\n1;1;na',self.csv.replace('na','inf'),self.csv.replace('+01:00',''),
                    self.csv.replace('Price','UTC'),self.csv+';4',self.csv+'\n"1;1;2']:
            with self.assertRaises(ValueError):
                self.compare(raw)
        for option in [dict(mapping={}),dict(mapping={'not found':'Price'}),dict(absolute=-1)]:
            with self.assertRaises(ValueError):
                self.compare(self.csv,**option)
        self.assertEqual(timestamp('1700000000'),timestamp('1700000000000'))

    def test_hints_by_version(self):
        for v in range(1,7):
            entries = reference(v)
            self.assertTrue(any(e['name']=='plot' for e in entries))
            self.assertEqual(any(e['name']=='ta.ema' for e in entries),v>=5)
        with self.assertRaises(ValueError):
            reference(7)
