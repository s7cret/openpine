"""Instrument versioning across scope changes and SQLite backup."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from packages.contracts.market import InstrumentKey, InstrumentMetadata
from packages.contracts.wire import canonical
from packages.storage.database import Database
from packages.storage.market import MarketRepository


def instrument(symbol='BTCUSDT', observed=10, *, venue='binance', market='spot', kind='trade'):
    key = InstrumentKey(venue, market, symbol, kind)
    return InstrumentMetadata(key, symbol[:-4], 'USDT', 'TRADING', '0.01', '1', observed)


class InstrumentVersionTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.db = Database(self.root / 'catalog.sqlite')
        self.addCleanup(self.db.close)
        self.repo = MarketRepository(self.db)

    def test_existing_metadata_survives_refresh_and_backup(self):
        first = instrument()
        key = first.instrument
        self.db.execute('INSERT INTO market_instruments VALUES (?,?)', (key.key, canonical(first.payload())))
        second = replace(first, tick_size='0.1', observed_at=12)
        self.repo.upsert_instrument(second)
        self.repo.upsert_instrument(second)
        self.repo.first_available(key, 0)
        third = replace(second, observed_at=21, status='DELISTED')
        self.repo.replace_instruments([third])
        self.db.backup(self.root / 'backup.sqlite')
        restored = Database(self.root / 'backup.sqlite', require_current=True)
        self.addCleanup(restored.close)
        repo = MarketRepository(restored)
        self.assertIsNone(repo.instrument(key, as_of=9))
        self.assertEqual(repo.instrument(key, as_of=10), first)
        self.assertEqual(repo.instrument(key, as_of=20).tick_size, '0.1')
        self.assertEqual(repo.instrument(key).first_available_ms, 0)
        self.assertEqual([v['status'] for v in repo.versions(key, 2)], ['DELISTED', 'TRADING'])
        self.assertEqual(repo.search_instruments('btc', as_of=11), [first.payload()])
        self.assertEqual(repo.search_instruments('btc', as_of=9), [])
        self.assertEqual(repo.search_instruments('btc', as_of=21)[0]['status'], 'DELISTED')

    def test_refresh_is_scoped_by_exchange_market_and_price_kind(self):
        a = instrument(market='usdm')
        b = instrument('ETHUSDT', market='usdm')
        others = [instrument(), instrument(venue='bybit'), instrument(market='usdm', kind='mark')]
        for row in others:
            self.repo.upsert_instrument(row)
        self.repo.replace_instruments(iter((a, b)), 'binance/usdm/')
        self.repo.replace_instruments([replace(a, observed_at=11)], 'binance/usdm/')
        for row in others:
            self.assertEqual(self.repo.instrument(row.instrument), row)
        self.assertEqual(self.repo.instrument(b.instrument, as_of=10), b)
        self.assertEqual(self.repo.instrument(b.instrument, as_of=11).status, 'UNAVAILABLE')
        self.repo.replace_instruments([replace(b, observed_at=13)], 'binance/usdm/')
        self.assertEqual(self.repo.instrument(b.instrument).status, 'TRADING')
        self.assertEqual(len(self.repo.search_instruments('USDM', as_of=12)), 3)
        self.assertFalse(self.repo.search_instruments('%', as_of=12))

    def test_invalid_or_stale_refresh_rolls_back(self):
        row = instrument()
        self.repo.upsert_instrument(row)
        for batch in ([], [row, row], [instrument(venue='okx')], [row, instrument('AAAUSDT', 11)],
                      [instrument('AAAUSDT'), replace(row, tick_size='0.5')], [instrument(observed=2)]):
            with self.assertRaises(ValueError):
                self.repo.replace_instruments(batch)
        self.assertEqual(self.repo.search_instruments(), [row.payload()])
        self.assertEqual(len(self.repo.versions(row.instrument)), 1)
        for t in (True, -1, 2**63):
            with self.assertRaises(ValueError):
                self.repo.search_instruments(as_of=t)

    def test_explicit_alias_resolution_is_dated_and_rejects_conflicts(self):
        a, b = instrument(), instrument('XBTUSDT')
        self.repo.replace_instruments([a, b])
        alias = 'BINANCE:BTC_USDT'
        self.assertIsNone(self.repo.resolve_alias(alias))
        for text, at in [('OKX:BTC', 12), ('BTC', 12), (alias, 9)]:
            with self.assertRaises(ValueError):
                self.repo.bind_alias(text, a.instrument, at)
        self.repo.bind_alias(alias, a.instrument, 12)
        self.repo.bind_alias(alias, a.instrument, 12)
        with self.assertRaises(ValueError):
            self.repo.bind_alias(alias, b.instrument, 12)
        self.repo.bind_alias(alias, b.instrument, 15)
        self.assertIsNone(self.repo.resolve_alias(alias, as_of=11))
        self.assertEqual(self.repo.resolve_alias(alias, as_of=14), a.instrument)
        self.assertEqual(self.repo.resolve_alias(alias), b.instrument)
