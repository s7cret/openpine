"""Exercise derived event directory migration and publication cuts."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from apps.openpine.bootstrap import local_services
from apps.openpine.history_service import HistoryJobs
from apps.openpine import partition_center
from packages.contracts.market import InstrumentKey
from packages.storage import venue_events as ve
from packages.storage.event_index import Index


class EventDirectoryTests(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store=ve.EventStore(self.home)
        self.index=self.store.root/'index.sqlite3'
        self.key=InstrumentKey.from_pine('BINANCE:BTCUSDT')
        self.pair=self.key,'trades'

    def seed(self,t=1):
        self.store.save(*self.pair,({'time_ms':t,'quantity':t},),t+1)

    def test_migration_restart_and_maintenance(self):
        self.seed()
        self.index.unlink()
        expected=self.store.summary()
        self.assertEqual(expected['blocks'],1)
        self.index.write_bytes(b'broken cache'*222)
        self.assertEqual(self.store.summary(),expected)
        self.assertTrue(list(self.store.root.glob('*.damaged')))
        glob=Path.glob
        def bounded(path,pattern):
            if 'parquet' in pattern:raise AssertionError('unexpected full directory scan')
            return glob(path,pattern)
        with patch.object(Path,'glob',bounded):
            self.seed(3)
            self.seed(1)
            self.assertEqual(self.store.policy(*self.pair)['blocks'],2)
            self.assertEqual(len(self.store.read(*self.pair,0,9)),2)
            self.assertEqual(self.store.compact(*self.pair)['merged'],2)
        self.assertEqual(self.store.maintain('verify')['blocks'],1)
        self.assertEqual(self.store.maintain('rebuild')['blocks'],1)
        self.assertEqual(self.store.summary()['partitions'][0]['last_ms'],3)

    def test_interrupted_index_commit_preserves_new_file(self):
        self.seed()
        with patch.object(Index,'add',side_effect=OSError('simulated disk full')):
            with self.assertRaises(OSError):
                self.seed(3)
        store=ve.EventStore(self.home)
        self.assertEqual(store.summary()['blocks'],2)
        self.assertEqual(store.maintain('verify')['bytes'],sum(p.stat().st_size for p in store.root.glob('*/*.parquet')))
        self.assertEqual([r['time_ms'] for r in store.read(*self.pair,0,10)],[1,3])

    def test_missing_block_is_detected_before_backup(self):
        self.seed()
        block,=self.store.root.glob('*/*.parquet')
        block.unlink()
        with self.assertRaisesRegex(ValueError,'Missing event block'):
            self.store.maintain('verify')
        from packages.storage.backup import event_snapshot
        with self.assertRaisesRegex(ValueError,'Missing indexed'):
            event_snapshot(self.home.resolve())

    def test_merged_pagination_keeps_tied_events_and_visibility(self):
        for i in range(18):
            self.store.save(*self.pair,({'time_ms':1,'seq':i},),i)
        full=self.store.read(*self.pair,1,2)
        self.assertEqual(len(full),18)
        for limit in (1,9,17):
            self.assertEqual(self.store.read(*self.pair,1,2,limit),full[:limit])
        self.assertEqual(self.store.read(*self.pair,1,2,3,as_of=10),[r for r in full if r['seq']<=10][:3])

    def test_candle_revision_cut_includes_empty_correction(self):
        from packages.contracts.marketdata import DataQuery
        from packages.contracts.market import HistoryRequest
        from packages.contracts.model import HistoricalBar
        from packages.marketdata.history import metadata
        with local_services(self.home) as manager, HistoryJobs(manager,start=False) as history:
            req=HistoryRequest(self.key,'1',0,60000)
            data=DataQuery(self.key.pine_symbol,'1',0,60000)
            ref=manager.market.ingest(metadata(req),[HistoricalBar(0,10.,9.,12.,8.,1.)],dict(provider='test'))
            for revision in (ref,None):
                manager.market.cover('binance.spot.rest.1',data,0,60000,revision)
            params=dict(symbol=self.key.pine_symbol,start='0',stop='60000',timeframe='1')
            revisions=partition_center.get(history,'revisions',params)
            self.assertEqual([r['snapshot_id'] for r in revisions],[None,ref])
            self.assertEqual(list(manager.market.source(ref).rows())[0].close,10.)

    def test_background_compaction(self):
        with local_services(self.home) as manager, HistoryJobs(manager,start=False) as history:
            for i in range(3):self.seed(i)
            partition_center.post(history,'maintain',dict(operation='compact'))
            partition_center.close(history)
            result=partition_center.get(history,'summary',{})
            self.assertEqual(result['maintenance']['status'],'succeeded',result)
            self.assertEqual(result['blocks'],1)
            self.assertEqual(result['maintenance']['result']['merged'],3)
