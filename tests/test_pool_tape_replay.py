from pathlib import Path
import tempfile
import unittest

from apps.openpine.bootstrap import local_services
from apps.openpine.history_service import HistoryJobs
from apps.openpine.venue_tools import offline
from packages.contracts import HISTORICAL_PROFILE_ID
from packages.contracts.contexts import MarketContext
from packages.contracts.market import InstrumentKey
from packages.contracts.wire import canonical
from packages.marketdata import data_identity
from packages.storage.backup import backup, restore
from packages.storage.lifecycle import reachable
from tests.test_trading_data import SavedSession


class TapeReplayTests(unittest.TestCase):
    def test_pine_renko_from_large_ordered_tape_after_backup(self):
        session = SavedSession(profile_id=HISTORICAL_PROFILE_ID)
        key = InstrumentKey('binance', 'spot', 'BTCUSDT')
        program = session.compile("""//@version=6
indicator("Tape")
id=ticker.renko("BINANCE:BTCUSDT","Traditional",1,true,"OHLC")
plot(request.security(id,"1",close))
""")

        def replay(market):
            source = market.source(ref)
            context = MarketContext(source.context_id, key.pine_symbol, '1', 'openpine.trade-tape.1')
            driver = session.stream_driver(program, source, None, primary_context=context)
            driver.run()
            return driver.finish(data_identity(market.load(ref).data)).outputs[0].values

        with tempfile.TemporaryDirectory() as temp:
            root, copy, restored = [Path(temp)/name for name in ('root','copy','restored')]
            with local_services(root) as manager, HistoryJobs(manager, start=False) as history:
                prices = [100]*3997+[101, 99, 100]
                rows = tuple(dict(time_ms=10, trade_id=str(i), price=str(price), quantity='1', side='buy')
                             for i, price in enumerate(prices))
                store = history.event_store()
                store.save(key, 'trades', rows[::-1], 5000)
                args = dict(symbol=key.pine_symbol, timeframe='1', start=0, stop=60000, as_of=60000)
                ref = offline(history, 'snapshot', args)['snapshot_id']
                source = manager.market.source(ref)
                part = source.manifest['parts'][0]
                self.assertTrue(part['trade_prints'])
                self.assertNotIn('trade_prints', source.manifest['provenance'])
                self.assertGreater(len(canonical(source.print_windows())), 65536)
                self.assertIn(part['object_id'], reachable(manager.db, manager.objects))
                expected = replay(manager.market)
                self.assertEqual(expected, (99.,))
                store.save(key, 'trades', (dict(kind='gap', time_ms=11),), 60001)
                with self.assertRaisesRegex(ValueError, 'gap'):
                    offline(history, 'snapshot', dict(args, as_of=60001))
                backup(manager.db, root, copy)
            restore(copy, restored)
            with local_services(restored) as manager:
                self.assertEqual(replay(manager.market), expected)
                path = manager.objects.path(part['object_id'])
                path.write_bytes(b'corrupt')
                with self.assertRaises(ValueError):
                    manager.market.source(ref).print_windows()
