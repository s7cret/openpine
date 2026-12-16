"""Regenerate the manual view against the pinned bundle and run all samples."""
import unittest
from urllib.parse import urlsplit

from apps.ui.reference import ROOT, implementation, manual, records
from packages.contracts import HISTORICAL_PROFILE_ID
from packages.contracts.wire import loads
from packages.execution.session import Session
from packages.marketdata import read_bars
import test_trace_http as http
from test_jobs import wait


class ManualTests(unittest.TestCase):
    def test_inventory(self):
        count = functions = 0
        categories = set()
        from tools.wiki_review import verify
        reviewed = verify()
        for v in range(1,7):
            data = manual(v)
            self.assertEqual(data['version'],v)
            rows = data['rows']
            count += len(rows)
            self.assertEqual(len(rows),len({r['id'] for r in rows}))
            for row,raw in zip(rows,records(v),strict=True):
                categories.add(row['category'])
                self.assertEqual(raw['language_version'],v)
                self.assertEqual(row['syntax'],raw['syntax_spellings'])
                self.assertEqual([p['name'] for p in row['params']],[p['name'] for p in raw['parameters']])
                self.assertEqual(row['returns'],raw['result_type_spellings'])
                self.assertEqual(row['tradingview']=='OBSERVED',
                                 any(c['status']=='OBSERVED' for c in row['claims']))
                if row['category']=='functions':
                    functions += 1
                    index = (v,row['name'],row['id'].partition(':overload:')[2] or '—')
                    self.assertEqual(row['tradingview']=='OBSERVED',reviewed[index]['observed'])
                    self.assertIn(row['implementation'],('FULL','PARTIAL','MISSING'))
                self.assertEqual(len(row['sources']),len(raw['sources']))
                for source in row['sources']:
                    url = urlsplit(source['url'])
                    self.assertTrue(url.scheme=='https' and url.hostname and source['label'])
        self.assertEqual(count,loads((ROOT/'spec/coverage.json').read_bytes())['reference_entries'])
        self.assertEqual(functions,len(implementation()))
        ui = (ROOT/'apps/ui/static/reference.js').read_text(encoding='utf-8')
        for category in categories:
            self.assertRegex(ui,rf'{category}:\s*\[\x27[^\x27]+\x27,\s*\x27[^\x27]+\x27\]')

    def test_all_examples_compile_and_run(self):
        session = Session(profile_id=HISTORICAL_PROFILE_ID)
        for v in range(1,7):
            for example in manual(v)['examples']:
                if 'provenance' in example:
                    continue
                with self.subTest(version=v,title=example['title']):
                    name = 'protection' if example['title']=='Strategy' else 'pipeline'
                    bars = read_bars(ROOT/f'examples/{name}/bars.json')
                    program = session.compile(example['code'])
                    self.assertEqual(program.identity.language_version,v)
                    result = session.execute(program,data=bars)
                    self.assertEqual(result.observation_count,len(bars.bars))


class ConsoleHTTPTests(unittest.TestCase):
    setUp = http.TraceHTTPTests.setUp
    close = http.TraceHTTPTests.close

    def test_worker_messages(self):
        src = next(v['code'] for v in manual(6)['examples'] if v['title']=='Log')
        source = self.client.call('/api/compile',dict(source=src,source_name='test.pine'))
        snap = self.client.call('/api/snapshots',dict(provider='demo'))
        jobs = self.server.jobs
        key = jobs.submit(dict(schema_version='openpine.job-request.2',input_ref=source['input_ref'],
                               snapshot_id=snap['sha256'],timeout_seconds=60))['job_id']
        state = wait(jobs,key)
        self.assertEqual(state['status'],'succeeded',state)
        page = self.client.call(f'/api/jobs/{key}/pine-log')
        self.assertFalse(page['truncated'])
        self.assertEqual(page['source']['source'],src)
        self.assertEqual([r['level'] for r in page['rows']],['info','warning','error'])
        self.assertEqual([r['line'] for r in page['rows']],[4,5,6])
        self.assertEqual(page['available'],[key])
        self.assertEqual(self.client.call('/api/studio/manual/1')['rows'],manual(1)['rows'])
