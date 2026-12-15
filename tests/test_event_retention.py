"""Policy, restart, backup and destructive operation boundaries for event partitions."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from packages.contracts.disk import StorageQuota
from packages.contracts.market import InstrumentKey
from packages.storage import venue_events as ve
from packages.storage.backup import backup, restore
from packages.storage.database import Database


class EventPolicyTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'live'
        self.store = ve.EventStore(self.root)
        self.key = InstrumentKey('binance', 'spot', 'BTCUSDT')
        self.pair = self.key, 'trades'

    def seed(self):
        return self.store.save_many(*self.pair, [((dict(time_ms=i, price=i+1),), i+10) for i in range(5)])

    def rows(self):
        return self.store.read(*self.pair, 0, 100)

    def test_retention_requires_configuration_and_explicit_apply(self):
        self.seed()
        self.assertEqual(self.store.expire(*self.pair, now_ms=99999, apply=True)['blocks'], 0)
        self.store.configure(*self.pair, retention_ms=10)
        state = self.store.protect(*self.pair, 'run:1', 1, 2)
        self.assertEqual(self.store.protect(*self.pair, 'run:1', 1, 2), state)
        with self.assertRaises(ValueError):
            self.store.protect(*self.pair, 'run:1', 0, 3)
        self.store = ve.EventStore(self.root)
        self.assertEqual(self.store.expire(*self.pair, now_ms=23)['blocks'], 2)
        self.assertEqual(len(self.rows()), 5)
        self.store.expire(*self.pair, now_ms=23, apply=True)
        self.assertEqual([r['time_ms'] for r in self.rows()], [1,3,4])
        self.store.unprotect(*self.pair, 'run:1')
        self.store.expire(*self.pair, now_ms=23, apply=True)
        self.assertEqual([r['time_ms'] for r in self.rows()], [3,4])

    def test_merge_restart_preserves_versions_and_availability(self):
        self.seed()
        self.store.save(*self.pair, ({'time_ms':1,'price':8},), 15)
        before = self.rows()
        early = self.store.read(*self.pair, 0, 10, as_of=11)
        self.store.protect(*self.pair,'run:1',1,2)
        self.assertEqual(self.store.compact(*self.pair)['merged'],4)
        self.assertEqual(self.rows(), before)
        self.assertEqual(self.store.read(*self.pair, 0, 10, as_of=11), early)
        self.assertEqual(sum(r['inserted'] for r in self.seed()), 0)
        self.store.unprotect(*self.pair,'run:1')
        real_recover = ve.recover
        def crash(folder):
            if (folder / '.merge.json').exists():
                raise OSError('simulated restart after publication')
            return real_recover(folder)
        with patch.object(ve, 'recover', crash), self.assertRaises(OSError):
            self.store.compact(*self.pair)
        self.store = ve.EventStore(self.root)
        self.assertEqual(self.rows(), before)
        self.assertEqual(self.store.policy(*self.pair)['blocks'], 1)
        self.assertEqual(self.store.compact(*self.pair)['merged'],0)

    def test_failed_publication_keeps_originals(self):
        self.seed()
        before = self.rows()
        original = ve.os.replace
        def disk_full(src, dst):
            if str(dst).endswith('.parquet'):
                raise OSError('simulated disk full')
            return original(src, dst)
        with patch.object(ve.os,'replace',disk_full), self.assertRaises(OSError):
            self.store.compact(*self.pair)
        self.assertEqual(self.rows(),before)
        self.assertEqual(self.store.policy(*self.pair)['blocks'], 5)

    def test_invalid_budget_stream_quota_and_backup(self):
        for limit in (0,-1,True,'1',2**64):
            with self.assertRaises(ValueError):
                self.store.configure(*self.pair,quota_bytes=limit)
        self.store.configure(*self.pair,quota_bytes=1)
        with self.assertRaises(StorageQuota):
            self.seed()
        self.store.save(self.key,'book',({'time_ms': 7},),8)
        self.store.configure(*self.pair,retention_ms=5)
        self.seed()
        self.store.protect(*self.pair,'run:1',0,2)
        db = Database(self.root / 'catalog.sqlite3')
        try:
            backup(db, self.root, self.root.parent / 'backup')
        finally:
            db.close()
        restored = self.root.parent / 'restored'
        restore(self.root.parent / 'backup', restored)
        clone = ve.EventStore(restored)
        self.assertEqual(clone.policy(*self.pair), self.store.policy(*self.pair))
        self.assertEqual(clone.expire(*self.pair, now_ms=1000, apply=True)['blocks'],3)
        self.assertEqual(len(self.rows()),5)
