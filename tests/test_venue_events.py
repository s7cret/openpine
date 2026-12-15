"""Verify durable, bounded event publication and point-in-time queries."""

from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
import unittest

from packages.contracts.disk import StorageQuota
from packages.contracts.market import InstrumentKey
from packages.storage.venue_events import EventStore


class VenueEventTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = temp.name
        self.store = EventStore(self.root)
        self.key = InstrumentKey('binance', 'usdm', 'BTCUSDT')
        self.rows = ({'time_ms': 9, 'trade_id': 'a', 'quantity': '0.1'},
                     {'time_ms': 9, 'trade_id': 'b', 'quantity': '0.1'},
                     {'time_ms': 15, 'trade_id': 'c', 'quantity': '0.3'})

    def test_overlap_restart_and_availability(self):
        one, two, three = self.rows
        first = self.store.save(self.key, 'trades', (two, one, one), 11)
        self.assertEqual((first['inserted'], first['duplicates']), (2, 1))
        second = EventStore(self.root).save(self.key, 'trades', self.rows, 17)
        self.assertEqual((second['inserted'], second['duplicates']), (1, 2))
        self.assertNotEqual(first['sha256'], second['sha256'])
        replay = self.store.save(self.key, 'trades', self.rows, 21)
        self.assertEqual(replay['inserted'], 0)
        self.assertIsNone(replay['sha256'])
        self.assertEqual(self.store.read(self.key, 'trades', 0, 20, as_of=10), [])
        historical = self.store.read(self.key, 'trades', 0, 20, as_of=11)
        self.assertCountEqual(historical, [dict(one, received_at=11), dict(two, received_at=11)])
        self.assertEqual(self.store.read(self.key, 'trades', 9, 15), historical)
        self.assertEqual(self.store.read(self.key, 'trades', 15, 16), [dict(three, received_at=17)])
        self.assertEqual(self.store.read(self.key, 'trades', 0, 20, limit=1), historical[:1])
        self.assertEqual(self.store.read(self.key, 'funding', 0, 20), [])
        self.assertEqual(self.store.read(InstrumentKey('binance','spot','BTCUSDT'), 'trades', 0, 20), [])

    def test_concurrent_publication(self):
        def save(index):
            return EventStore(self.root).save(self.key, 'trades', self.rows, index + 20)['inserted']
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(save, range(4))), 3)
        self.assertEqual(len(self.store.read(self.key, 'trades', 0, 20)), 3)

    def test_quota_no_eviction_and_integrity(self):
        self.store.save(self.key, 'trades', self.rows, 25)
        limited = EventStore(self.root, quota_bytes=1)
        with self.assertRaises(StorageQuota):
            limited.save(self.key, 'book', ({'time_ms': 10, 'asks': [['3', '4']]},), 25)
        self.assertEqual(self.store.read(self.key, 'book', 0, 11), [])
        self.assertEqual(len(limited.read(self.key, 'trades', 0, 20)), 3)
        block, = self.store.root.glob('*/*.parquet')
        self.assertEqual(block.read_bytes()[:4], b'PAR1')
        block.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            self.store.read(self.key, 'trades', 0, 20)

    def test_invalid_inputs(self):
        for row in ({}, {'time_ms': True}, {'time_ms': -1}, {'time_ms': 1, 'price': float('nan')},
                    {'time_ms': 1, 'received_at': 1}, {'time_ms': 1, 'data': 'a' * 262145}):
            with self.assertRaises(ValueError):
                self.store.save(self.key, 'trades', (row,), 20)
        with self.assertRaises(ValueError):
            self.store.save(self.key, '../trades', self.rows, 20)
        with self.assertRaises(ValueError):
            self.store.read(self.key, 'trades', 0, 20, limit=0)
        self.assertEqual(list(self.store.root.glob('*/*.parquet')), [])

    def test_backup_restore_and_upgrade_snapshot(self):
        from pathlib import Path
        from packages.storage.backup import backup, restore
        from packages.storage.database import Database
        from packages.storage.inspection import ReadDatabase
        from packages.storage.upgrades import exact_backup, verify_backup
        base = Path(self.root)
        live = base / 'live'
        store = EventStore(live)
        store.save(self.key, 'trades', self.rows, 25)
        database = Database(live / 'catalog.sqlite3')
        try:
            backup(database, live, base / 'backup')
        finally:
            database.close()
        with ReadDatabase(live / 'catalog.sqlite3') as reader:
            exact_backup(reader, live, base / 'upgrade', upgrade_id='events')
        for label in ('backup', 'upgrade'):
            origin = base / label
            destination = base / (label + '-restored')
            verify_backup(origin)
            restore(origin, destination)
            self.assertEqual(EventStore(destination).read(self.key, 'trades', 0, 20),
                             store.read(self.key, 'trades', 0, 20))
            block, = origin.glob('venue-events/*/*.parquet')
            block.write_bytes(b'corrupted')
            with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                restore(origin, base / 'rejected')
            self.assertFalse((base / 'rejected').exists())
