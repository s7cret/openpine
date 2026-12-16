"""SQLite drafts have independent identities from named layouts and script revisions."""
from pathlib import Path
import tempfile
import unittest

from apps.ui.workspaces import catalogue, change, draft
from packages.storage.database import Database


class DraftTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory)/'db'
        self.db = Database(self.path)
        self.addCleanup(lambda: self.db.close())
        self.uid = '1'*32
        self.state = dict(schema=1, tabs=[dict(name='Demo.pine', text='plot(close)')],
                          layers=dict(items=[dict(id='f'*32)]), editor=dict(layout='right'))
        self.data = dict(name='', revision=None, state=self.state)

    def save(self, revision=None, **data):
        return draft(self.db, dict(action='save', id=self.uid, revision=revision, data=self.data | data))

    def test_roundtrip_reopen_and_conflicting_updates(self):
        initial = self.save()
        self.assertEqual(self.save(), initial)
        self.assertEqual(catalogue(self.db), [])
        self.db.close()
        self.db = Database(self.path)
        self.assertEqual(draft(self.db,dict(action='open', id=self.uid))['data'],self.data)
        head = self.save(initial['revision'], name='Updated')
        self.assertTrue(self.save(initial['revision'], name='Stale').get('conflict'))
        self.assertTrue(draft(self.db,dict(action='delete',id=self.uid,**initial))['conflict'])
        self.assertEqual(draft(self.db,dict(action='list'))[0]['title'],'Updated')
        self.assertTrue(draft(self.db,dict(action='delete',id=self.uid,**head))['deleted'])
        self.assertEqual(draft(self.db,dict(action='list')), [])

    def test_large_drawing_and_shared_validation(self):
        self.state['tools']={'image':'x'*(600*1024)}
        head = self.save()
        request = dict(action='save', name='Workspace',state=self.state)
        change(self.db,request)
        for invalid in [dict(tabs=[]),dict(active=4),dict(tabs=[dict(name='a',text='x'*65537)]),
                        dict(tools={'image':'y'*(8*1024**2)})]:
            with self.assertRaises(ValueError):
                self.save(head['revision'],state=self.state|invalid)
            with self.assertRaises(ValueError):
                change(self.db,dict(request,name='Bad',state=self.state|invalid))
        self.assertEqual(len(catalogue(self.db)),1)

    def test_limit_and_key_validation(self):
        for i in range(16):
            self.uid=f'{i:032x}'
            self.save()
        with self.assertRaises(ValueError):
            self.uid='a'*32
            self.save()
        with self.assertRaises(ValueError):
            draft(self.db,dict(action='open',id='terminal:workspace:Demo'))
