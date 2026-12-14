"""Durable per-launch randomness and linked public library surfaces."""
from dataclasses import asdict
from pathlib import Path
import tempfile
import time
import unittest

from apps.openpine.bootstrap import local_manager
from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.contexts import MarketContext
from packages.contracts.inputs import settings_for, validate_settings
from packages.contracts.wire import canonical, loads, digest
from packages.execution.artifacts import export_program, import_program
from packages.execution.driver import MemorySource
from packages.execution.realtime import ReplayEngine
from packages.execution.session import Session
from packages.marketdata import data_identity
from packages.marketdata.providers import input_snapshot
from tests.test_jobs import wait
from tests.test_realtime import PRIMARY, Sink, tape
from tests.test_trading_strategy import market
from tools.library_archive_fixtures import bundle

PRIMARY_DATA = MarketContext('strategy', 'TEST:LOTS', '1', 'uploaded-file.1')


class GapRandom(unittest.TestCase):
    def setUp(self):
        self.session = Session(profile_id=HISTORICAL_PROFILE_ID)

    def saved(self, source, **kwargs):
        return import_program(export_program(self.session.compile(source, **kwargs)))

    def test_launch_streams_and_resume(self):
        for v in (4, 5, 6):
            with self.subTest(v=v):
                name = 'random' if v == 4 else 'math.random'
                declaration = 'study' if v == 4 else 'indicator'
                p = self.saved(f'//@version={v}\n{declaration}("R")\nf() => {name}()\n'
                               f'plot(f())\nplot({name}())\nplot({name}(seed=0))\n'
                               f'plot(bar_index < 3 ? na : {name}())')
                a, b = [self.session.execute(p, data=market()) for _ in range(2)]
                self.assertNotEqual(a.settings['random_seed'], b.settings['random_seed'])
                self.assertNotEqual(a.outputs[0].values, b.outputs[0].values)
                self.assertNotEqual(a.outputs[0].values, a.outputs[1].values)
                self.assertEqual(a.outputs[2].values, b.outputs[2].values)
                self.assertTrue(all(0 <= n < 1 for n in a.outputs[0].values))

                def driver(settings):
                    return self.session.stream_driver(p, MemorySource(market()), None, settings=settings)
                saved = []
                driver(a.settings).run(pause_after=2, checkpoint=lambda d: saved.append(d.checkpoint()))
                with self.assertRaises(ValueError):
                    driver(b.settings).restore(saved[0])
                restored = driver(a.settings)
                restored.restore(saved[0])
                restored.run()
                self.assertEqual(restored.finish(data_identity(market())), a)

    def test_seed_admission_and_explicit_seed_compatibility(self):
        p = self.saved('//@version=6\nindicator("R")\nplot(math.random())')
        settings = settings_for(p, random_seed='0'*32)
        for seed in ('A'*32, '1'*31, None, 1):
            payload = {**settings, 'random_seed':seed}
            del payload['sha256']
            with self.assertRaises((ValueError, OpenPineError)):
                validate_settings({**payload, 'sha256':digest(payload)})
        explicit = self.saved('//@version=6\nindicator("R")\nplot(math.random(seed=0))')
        self.assertIsNone(settings_for(explicit))
        with self.assertRaises((ValueError, OpenPineError)):
            settings_for(explicit, random_seed='1'*32)

    def test_replay_and_private_request(self):
        p = self.saved('//@version=6\nindicator("R")\nplot(math.random())')
        selected = settings_for(p)
        def replay(settings):
            return ReplayEngine(self.session, p, (PRIMARY,), 'primary', Sink(), settings=settings)
        original = replay(selected)
        events = list(tape())
        for event in events[:5]:
            original.apply(event)
        saved = original.checkpoint()
        with self.assertRaises(ValueError):
            replay(settings_for(p)).restore(saved)
        resumed = replay(selected)
        resumed.restore(saved)
        for event in events[5:]:
            original.apply(event)
            resumed.apply(event)
        self.assertEqual(original.status(), resumed.status())
        q = self.saved('//@version=6\nindicator("R")\nplot(math.random())\n'
                       'plot(request.security("TEST:LOTS","1",close))')
        out = self.session.execute(q, data=market(), primary_context=PRIMARY_DATA)
        self.assertEqual(out.outputs[1].values[0], 100)

    def test_worker_resume_pins_launch(self):
        with tempfile.TemporaryDirectory() as directory, local_manager(Path(directory)) as manager:
            snapshot = manager.market.save(input_snapshot(loads(canonical(asdict(market())))))
            source = '//@version=6\nindicator("R")\nplot(math.random())'
            ref = manager.freeze_input({'source':source,'source_name':'random.pine'})
            program = import_program(manager.objects.get(manager.objects.get(ref)['artifact_ref']))
            request = {'schema_version':'openpine.job-request.6', 'input_ref':ref,
                       'snapshot_id':getattr(snapshot,'snapshot_id',snapshot), 'timeout_seconds':120, 'inputs':{}}
            job = manager.submit(request, pause_after=2, checkpoint_interval_bars=1)['job_id']
            deadline = time.monotonic()+120
            while time.monotonic()<deadline:
                if manager.get(job)['status'] in ('paused','failed','succeeded','cancelled','timed_out'):
                    break
                time.sleep(.03)
            self.assertEqual(manager.get(job)['status'], 'paused', manager.get(job))
            settings = manager.plan(job).settings
            self.assertEqual(manager.request(job)['settings'], settings)
            manager.resume(job)
            self.assertEqual(wait(manager, job, 120)['status'], 'succeeded', manager.get(job))
            driver = self.session.stream_driver(program, MemorySource(market()), None, settings=settings)
            driver.run()
            expected = driver.finish(data_identity(market()))
            actual = manager.result(job)['result']
            self.assertEqual(actual['outputs'], loads(canonical(asdict(expected)))['outputs'])
            self.assertEqual(actual['settings'], settings)
            other = manager.submit(request)['job_id']
            self.assertNotEqual(manager.plan(other).settings['random_seed'], settings['random_seed'])
            self.assertEqual(wait(manager, other, 120)['status'], 'succeeded', manager.get(other))

    def linked(self, version, body, consumer):
        source = f'//@version={version}\nlibrary("A",dynamic_requests=true)\n'+body
        script = f'//@version={version}\nindicator("T",dynamic_requests=true)\nimport demo/A/1 as a\n'+consumer
        p = self.saved(script, libraries=bundle([('demo/A/1', source)]))
        return [o.values[0] for o in self.session.execute(p,data=market(),primary_context=PRIMARY_DATA).outputs]

    def test_library_exports(self):
        for v in (5, 6):
            with self.subTest(v=v):
                self.assertEqual(self.linked(v,
                    'export enum Op\n    yes\n    no\nexport method val(Op x) => x==Op.yes?1:0',
                    'a.Op x = a.Op.yes\nplot(x.val())\nplot(a.val(a.Op.no))'), [1,0])
                self.assertEqual(self.linked(v,'export enum Op\n    yes\n    no',
                    'array<a.Op> x=array.new<a.Op>(2,a.Op.yes)\nplot(x.get(0)==a.Op.yes?1:0)\n'
                    'matrix<a.Op> y=matrix.new<a.Op>(2,2,a.Op.yes)\nplot(y.get(0,0)==a.Op.yes?1:0)\n'
                    'map<string,a.Op> m=map.new<string,a.Op>()\nm.put("t",a.Op.yes)\n'
                    'plot(m.get("t")==a.Op.yes?1:0)'), [1,1,1])
                self.assertEqual(self.linked(v,
                    'export method mul(int x, int y) => x*y\nexport method mul(float x,int y) => x*y\n'
                    'export method total(array<float> xs) => xs.sum()',
                    'price=2\nplot(price.mul(3))\nplot(a.mul(close,4))\nx=array.from(close,close)\nplot(x.total())'),
                    [6,400,200])
                self.assertEqual(self.linked(v,'export price(string sym) => request.security(sym,"1",close)',
                    'plot(a.price("TEST:LOTS"))\nplot(a.price(bar_index==0?"TEST:LOTS":"TEST:LOTS"))'), [100,100])
        self.assertEqual(self.linked(6,'export const int X=3\nexport const float Y=X*2.5\n'
            'export scale(float x) => x*Y','plot(a.scale(close))\nplot(a.Y)'), [750,7.5])

    def test_private_or_invalid_exports(self):
        for v, body, consumer in (
            (5, 'export const int X=3', 'plot(a.X)'),
            (6, 'export const float X=close', 'plot(a.X)'),
            (6, 'enum Hidden\n    yes\n    no\nexport x(int y)=>y', 'plot(a.Hidden.yes==a.Hidden.no?1:0)'),
            (6, 'export price(float x)=>request.security("TEST:LOTS","1",x)', 'plot(a.price(close))'),
        ):
            with self.subTest(body=body), self.assertRaises(OpenPineError):
                self.linked(v,body,consumer)
