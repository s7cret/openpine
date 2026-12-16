"""SQLite revisions, optimistic conflicts and the terminal HTTP interface."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest

from apps.openpine.http_client import LocalAPIError
from apps.ui.script_routes import catalogue, change, Conflict, read
from packages.storage.database import Database
import test_trace_http as http


def save(name='Сигнал', code='//@version=6\nindicator("a")', old=None):
    old = old or {}
    return dict(action='save', id=old.get('id'), revision=old.get('revision'), name=name, code=code)


class ScriptTests(unittest.TestCase):
    def test_conflicting_writers_and_reopen(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'db'
            db = Database(path)
            try:
                first = change(db,save())
                def write(index):
                    try:
                        return change(db,save(code=f'plot({index})',old=first))
                    except Conflict:
                        return None
                with ThreadPoolExecutor(4) as pool:
                    results = list(pool.map(write, range(4)))
                current, = [r for r in results if r]
                self.assertEqual(current['revision'],2)
            finally:
                db.close()
            db = Database(path)
            try:
                self.assertEqual(catalogue(db),[current])
                self.assertEqual(read(db,first['id'],1)['code'],save()['code'])
                self.assertEqual(read(db,first['id'])['revision'],2)
                with self.assertRaises(Conflict):
                    change(db,save('сИГНАЛ.PINE'))
            finally:
                db.close()

    def test_invalid_filenames_size_and_versions(self):
        with tempfile.TemporaryDirectory() as root:
            db = Database(Path(root)/'db')
            try:
                for name in ('', ' ', '.pine', '..', 'a/b', 'abc\\def', 'x*', 'a'*101, 'aux'):
                    with self.subTest(name=name), self.assertRaises(ValueError):
                        change(db,save(name))
                with self.assertRaises(ValueError):
                    change(db,save(code='я'*32769))
                self.assertEqual(catalogue(db),[])
                first = change(db,save(code='я'*32768))
                with self.assertRaises(ValueError):
                    change(db,dict(save(old=first),revision=True))
                self.assertEqual(change(db,save(code='я'*32768,old=first)),first)
            finally:
                db.close()


class ScriptHTTPTests(unittest.TestCase):
    setUp = http.TraceHTTPTests.setUp
    close = http.TraceHTTPTests.close

    def test_create_update_open_delete(self):
        call = self.client.call
        path = '/api/scripts'
        first = call(path,save())
        self.assertEqual((first['name'],first['version'],first['kind']),('Сигнал.pine',6,'indicator'))
        self.assertEqual(call(path),[first])
        second = call(path,save(code='//@version=4\nstrategy("a")',old=first))
        self.assertEqual((second['revision'],second['kind']),(2,'strategy'))
        item = path+'/'+first['id']
        self.assertEqual(call(item+'?revision=1')['code'],save()['code'])
        self.assertEqual(call(item)['revision'],2)
        delete = dict(action='delete',id=first['id'],revision=1)
        for payload in (delete,save(old=first),save('СИГНАЛ')):
            with self.assertRaises(LocalAPIError) as error:
                call(path,payload)
            self.assertEqual(error.exception.status,409)
            self.assertEqual(error.exception.response['current'],second)
        call(path,dict(delete,revision=2))
        self.assertEqual(call(path),[])
        for url in (item,item+'?revision=1'):
            with self.assertRaises(LocalAPIError) as error:
                call(url)
            self.assertEqual(error.exception.status,404)
        recreated = call(path,save())
        self.assertNotEqual(first['id'],recreated['id'])
        with self.assertRaises(LocalAPIError) as error:
            call(path,save(old=second))
        self.assertEqual(error.exception.status,409)
