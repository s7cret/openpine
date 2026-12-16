"""Exercise terminal controls through HTTP with real isolated worker checkpoints."""
import time
import unittest
import uuid

import test_trace_http as http
from test_realtime import configuration, tape, text
import test_trace_modes as modes
import test_intrabar as intrabar
from packages.execution.realtime import ReplayEngine


class VariableTests(unittest.TestCase):
    setUp = modes.TraceModeTests.setUp
    writer = modes.TraceModeTests.writer
    records = modes.TraceModeTests.records

    def test_varip_and_var_are_distinct_on_recorded_updates(self):
        source = intrabar.indicator(6, 'var n=0\nvarip m=0\nn:=n+1\nm:=m+1\nplot(n)\nplot(m)')
        program = self.session.compile(source)
        writer = self.writer(debugger=True)
        engine = ReplayEngine(self.session, program, (intrabar.CONTEXT,), 'primary', intrabar.Sink())
        for event in intrabar.tape():
            engine.apply(event)
        records = self.records(writer)
        self.assertEqual({e['variable']['mode'] for e in records if 'variable' in e}, {'var','varip'})
        self.assertTrue(any(e['kind']=='varip_carry' and e['variable']['mode']=='varip' for e in records))


class TerminalDebugTests(unittest.TestCase):
    setUp = http.TraceHTTPTests.setUp
    close = http.TraceHTTPTests.close
    prepare = http.TraceHTTPTests.prepare

    def wait(self, key):
        for _ in range(1200):
            state = self.server.jobs.get(key)
            if state['status'] in ('succeeded','failed','timed_out','cancelled'):
                self.assertEqual(state['status'], 'succeeded', state)
                return
            time.sleep(.05)
        self.fail('Worker did not finish.')

    def control(self, action, state=None, **args):
        if state:
            args.update(session=state['session'], sequence=state['sequence'])
        return self.client.call('/api/debug/replay', dict(action=action, **args))

    def test_snapshot_checkpoint_no_future_and_comparison(self):
        key = self.prepare()
        self.server.launches.start(key)
        self.wait(key)
        first = self.control('start', job_id=key, target=1)
        self.assertEqual(first['confirmed'], 1)
        self.assertEqual([b['close'] for b in first['bars']], [10])
        self.assertEqual({row[0] for row in first['rows']}, {0})
        with self.assertRaises(http.LocalAPIError):
            self.control('update', first)
        with self.assertRaises(http.LocalAPIError):
            self.control('bar', first, steps=0)
        second = self.control('bar', first)
        self.assertEqual(second['confirmed'], 2)
        with self.assertRaises(http.LocalAPIError):
            self.control('bar', first)
        back = self.control('back', second)
        self.assertEqual(back['checkpoint'], first['checkpoint'])
        self.assertEqual(back['rows'], first['rows'])
        again = self.control('bar', back)
        self.assertEqual(again['rows'], second['rows'])
        comparison = self.control('compare', again)
        self.assertEqual(len(comparison['outputs']), 3)
        self.assertTrue(all(o['equal'] for o in comparison['outputs']), comparison)
        last = self.control('bar', again, steps=10)
        self.assertTrue(last['done'])
        self.assertEqual(last['confirmed'], 4)
        self.control('close', last)
        self.assertFalse(list(self.server.jobs.directory.glob('debug-replay-*')))

    def test_updates_never_advance_the_original_recording(self):
        original = self.server.replays
        key = original.create(configuration(self.server.jobs, text()))['replay_id']
        original.append(key, [e.payload() for e in tape()])
        before = original.status(key)
        zero = self.control('start', replay_id=key, target=0)
        self.assertEqual(zero['bars'], [])
        opened = self.control('update', zero)
        self.assertEqual(opened['event']['kind'], 'open')
        update = self.control('update', opened)
        self.assertEqual(update['bars'][0]['close'], 10.5)
        self.assertFalse(update['rows'])
        closed = self.control('bar', update)
        self.assertEqual(closed['confirmed'], 1)
        self.assertEqual(closed['bars'][0]['close'], 11)
        self.assertEqual(original.status(key), before)

    def test_trace_has_scoped_variables_evaluated_arguments_history_and_conditions(self):
        key = self.prepare()
        digest = self.server.launches.inspection(key)['passport']['binding']['sha256']
        trace = uuid.uuid4().hex
        self.client.call('/api/traces', dict(request_id=trace, launch_id=key, binding_sha256=digest,
                                            options=dict(start_bar=1,end_bar=3,debugger=True)))
        self.wait(trace)
        events = self.client.call(f'/api/traces/{trace}/events?limit=500')['events']
        self.assertEqual({e['primary_bar'] for e in events}, {1,2})
        self.assertTrue(any(e.get('variable', {}).get('mode') == 'var' for e in events))
        self.assertTrue(any(e.get('argument') and e['parent_invocation_id'] for e in events))
        self.assertTrue(any(e.get('previous') and e['previous'][0].get('value') == 10 for e in events))
        self.assertTrue(any(e['kind']=='branch' and e['span']['line']==7 for e in events))
