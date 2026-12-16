import tempfile
import threading
import unittest
from pathlib import Path

from apps.ui.server import Server
from tools.acceptance_http import request_json


class TerminalLayouts(unittest.TestCase):
    def test_workspace_revision_and_validation(self):
        with tempfile.TemporaryDirectory() as root, Server(('127.0.0.1', 0), Path(root)/'api') as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def request(payload=None):
                    return request_json(f'http://127.0.0.1:{server.server_port}', server.token,
                                        '/api/workspaces', payload)

                state = dict(schema=1, tabs=[dict(name='a.pine', text='plot(close)')], viewStart=60)
                data = dict(action='save', name='Проверка', state=state)
                self.assertEqual(request(), [])
                first = request(data)
                self.assertEqual(request(), [first])
                self.assertEqual(request(dict(action='open', name=data['name']))['state'], state)
                updated = request(dict(data, revision=first['revision'], state=dict(state, viewStart=40)))
                self.assertNotEqual(first, updated)
                for bad in [data, dict(first, action='delete'), dict(data, name='../'),
                            dict(data, name='test', state=dict(state, tabs=[])),
                            dict(data, name='test', state=dict(state, schema=2))]:
                    with self.assertRaisesRegex(AssertionError, 'HTTP /api/workspaces: 4'):
                        request(bad)
                self.assertEqual(request(), [updated])
                request(dict(updated, action='delete'))
                self.assertEqual(request(), [])
            finally:
                server.shutdown()
                thread.join()
