"""Committed broker data as used by the terminal."""
import tempfile
import unittest
from unittest.mock import patch

from apps.openpine.bootstrap import local_manager
from apps.ui.strategy_routes import strategy_window
from test_jobs import wait
from test_protection_pipeline import request


class StrategyWindowTests(unittest.TestCase):
    def test_worker_window_cursor_and_halo(self):
        with tempfile.TemporaryDirectory() as directory, local_manager(directory) as jobs:
            job = jobs.submit(request(jobs))['job_id']
            state = wait(jobs, job)
            self.assertEqual(state['status'], 'succeeded', state)
            page = strategy_window(jobs, job, 1, 2)
            self.assertEqual((page['start'], page['end'], page['total']), (1, 3, 12))
            marks = [e for e in page['events'] if e['kind'] == 'mark']
            self.assertEqual([e['bar_index'] for e in marks], [0, 1, 2])
            self.assertIn('protection', marks[0]['value'])
            self.assertEqual(marks[-1]['value']['equity'], '995')
            self.assertEqual(sum(e['kind'] == 'fill' for e in page['events']), 2)
            with patch('apps.ui.strategy_routes._EVENT_LIMIT', 2):
                first = strategy_window(jobs, job, 1, 2)
            rest = strategy_window(jobs, job, 1, 2, first['next'])
            self.assertEqual(first['events'] + rest['events'], page['events'])
            self.assertIsNone(rest['next'])
            self.assertEqual(strategy_window(jobs, job, 11)['end'], 12)
            with self.assertRaises(ValueError):
                strategy_window(jobs, job, 12)

    def test_invalid_ranges(self):
        for args in [(-1,), (0, 0), (0, 5001), (0, 1, -1), (0, 1, 2**63)]:
            with self.assertRaises(ValueError):
                strategy_window(None, 'job', *args)
