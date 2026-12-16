"""Committed broker data as used by the terminal."""
import csv
import tempfile
from urllib.request import urlopen
from types import SimpleNamespace
import test_trace_http as http
from test_lots_pipeline import request as lots_request
import unittest
from unittest.mock import patch

from apps.openpine.bootstrap import local_manager
from apps.ui.strategy_routes import strategy_window, Report, report_rows, csv_cell
from test_jobs import wait
from test_protection_pipeline import request


class StrategyWindowTests(unittest.TestCase):
    def test_worker_window_cursor_and_halo(self):
        with tempfile.TemporaryDirectory() as directory, local_manager(directory) as jobs:
            job = jobs.submit(request(jobs))['job_id']
            state = wait(jobs, job)
            self.assertEqual(state['status'], 'succeeded', state)
            overview = Report(jobs, job).summary()
            self.assertEqual(overview['profit'], '-5')
            self.assertEqual(overview['sides']['long']['trades'], 1)
            self.assertEqual(overview['sides']['short']['trades'], 0)
            self.assertEqual(overview['final']['balance'], '995')
            self.assertEqual(overview['max_dd'], '5')
            self.assertEqual(overview['ratios']['months'], 1)
            self.assertIsNone(overview['ratios']['sharpe'])
            self.assertEqual(overview['entries'], overview['exits'])
            self.assertEqual(len(overview['curve']), 12)
            trade, = report_rows(Report(jobs,job), 'trade', side='1', outcome='-1')
            self.assertEqual(trade['mae'], '5')
            self.assertEqual(trade['mfe'], '0')
            fills = list(report_rows(Report(jobs,job), 'journal', kind='fill'))
            self.assertEqual([r['role'] for r in fills], ['entry','exit'])
            month, = Report(jobs,job).rows('month')
            self.assertEqual(month['profit'], '-5')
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

    def test_observed_months_and_reference_curve(self):
        day = 86_400_000
        marks = [dict(kind='mark', bar_index=i, time=d*day,
                      value=dict(equity=str(p),unrealized='0',commission='0',position_size='0'))
                 for i,(d,p) in enumerate([(0,110),(31,88),(365,132)])]
        result = dict(observation_count=3, data=dict(symbol='S',timeframe='D'),
                      simulation=dict(journal={'records':3}, policy={'initial_capital':'100'},
                                      calculation={'risk_free_rate':0}))
        source = SimpleNamespace(rows=lambda: (SimpleNamespace(close=n) for n in (10,12,15)))
        reader = SimpleNamespace(market=SimpleNamespace(source=lambda _:source),objects=None,
                                 read_events=lambda *_:(event for event in marks))
        jobs = SimpleNamespace(queries=reader,summary=lambda _:dict(status='executed',result=result,snapshot_sha256='s'))
        summary = Report(jobs,'job').summary()
        self.assertEqual(summary['max_dd'],'22')
        self.assertEqual(summary['final']['hold'],'150')
        self.assertEqual(summary['ratios']['months'],3)
        self.assertAlmostEqual(summary['ratios']['sortino'],(0.4/3)/(0.04/3)**0.5)
        self.assertAlmostEqual(summary['ratios']['sharpe'],(0.4/3)/(0.3/3-(0.4/3)**2)**0.5)
        for group in ('day','month','year'):
            rows = list(Report(jobs,'job').rows(group))
            self.assertEqual(len(rows),2 if group=='year' else 3)
            self.assertEqual(sum(int(r['profit']) for r in rows),32)
            self.assertEqual(rows[-1]['profit'],'44')

    def test_invalid_ranges(self):
        for args in [(-1,), (0, 0), (0, 5001), (0, 1, -1), (0, 1, 2**63)]:
            with self.assertRaises(ValueError):
                strategy_window(None, 'job', *args)


class StrategyReportHTTPTests(unittest.TestCase):
    setUp = http.TraceHTTPTests.setUp
    close = http.TraceHTTPTests.close

    def test_pyramiding_slices_and_filtered_csv(self):
        jobs = self.server.jobs
        job = jobs.submit(lots_request(jobs))['job_id']
        state = wait(jobs, job)
        self.assertEqual(state['status'], 'succeeded', state)
        path = f'/api/jobs/{job}/strategy-'
        result = self.client.call(path+'report')
        self.assertEqual(result['max_lots'], 2)
        self.assertEqual(result['partials'], 1)
        self.assertEqual(result['profit'], '29')
        self.assertEqual(result['sides']['long']['trades'], 3)
        self.assertEqual(result['sides']['long']['wins'], 2)
        self.assertEqual(result['sides']['long']['losses'], 1)
        rows = self.client.call(path+'report?tab=journal&kind=fill')['rows']
        self.assertEqual([r['role'] for r in rows], ['entry','add','partial','exit'])
        query = '?tab=trade&outcome=-1&side=1'
        trade, = self.client.call(path+'report'+query)['rows']
        self.assertEqual(trade['depth'], 2)
        self.assertEqual(trade['duration_ms'], 120000)
        with urlopen(self.url+path+'csv'+query, timeout=30) as reply:
            self.assertIn('text/csv',reply.headers['Content-Type'])
            data = reply.read().decode('utf-8-sig')
        exported, = csv.DictReader(data.splitlines())
        self.assertEqual(exported['net_profit'],trade['net_profit'])
        self.assertEqual(exported['exit_fill_id'],trade['exit_fill_id'])

    def test_csv_cells(self):
        self.assertEqual(csv_cell('  =1+1'), "'  =1+1")
        self.assertEqual(csv_cell('-3.5'), '-3.5')
