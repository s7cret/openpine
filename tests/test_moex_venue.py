"""Synthetic ISS wire responses. No network or local timezone dependency."""
import unittest
from datetime import UTC, datetime
from unittest.mock import Mock

from packages.contracts.market import HistoryRequest, InstrumentKey
from packages.contracts.marketdata import DataQuery
from packages.contracts.model import OpenPineError
from packages.marketdata.coverage import coverage_report
from packages.marketdata.moex_venue import Adapter, BOARDS
from packages.marketdata.transport import RequestControl

SBER = InstrumentKey('moex', 'equities', 'SBER')
T = int(datetime(2025, 5, 2, 7, tzinfo=UTC).timestamp() * 1000)
MIN = 60000
DAY = 1440 * MIN


def table(name, fields, *rows):
    return {name: {'columns': fields.split(), 'data': list(rows)}}


def candles(*rows):
    return table('candles', 'close open high low value volume begin end', *rows)


def bar(minute):
    start = f'2025-05-02 10:{minute:02d}:'
    return [101, 100, 103, 99, 12345, 50, start + '00', start + '59']


def marketdata():
    return table('marketdata', 'SECID BOARDID SYSTIME BID OFFER LAST',
                 ['SBER', 'TQBR', '2025-05-02 10:03:00', 101, 102, 101.5])


def securities():
    return table('securities', 'BOARDID SECID MINSTEP LOTSIZE STATUS CURRENCYID',
                 ['TQBR', 'SBER', .01, 10, 'A', 'SUR'])


class MoexAdapterTests(unittest.TestCase):
    def setUp(self):
        self.control = RequestControl()
        self.http = Mock()
        self.adapter = Adapter(SBER, self.http)
        self.request = HistoryRequest(SBER, '1', T, T + 3 * MIN)

    def test_scoped_board_metadata_and_delayed_clock(self):
        self.http.side_effect = [securities(), marketdata(), securities()]
        meta = self.adapter.metadata(self.control)
        self.assertEqual((meta.instrument, meta.tick_size, meta.quantity_step, meta.quote_asset),
                         (SBER, '0.01', '10', 'RUB'))
        self.assertEqual(meta.observed_at, T + 3 * MIN)
        self.assertEqual(list(self.adapter.discover(self.control))[0].instrument, SBER)
        self.assertEqual(self.http.call_args.args[0],
                         '/iss/engines/stock/markets/shares/boards/TQBR/securities.json')

    def test_wrong_board_and_malformed_wire_rejected(self):
        mismatch = securities()
        mismatch['securities']['data'][0][0] = 'TQOB'
        for data in (mismatch, {}, table('securities', 'secid SECID', ['SBER', 'SBER']),
                     table('securities', 'secid', [])):
            self.http.return_value = data
            with self.assertRaises(ValueError):
                self.adapter.metadata(self.control)
        for market, (_, _, board) in BOARDS.items():
            adapter = Adapter(InstrumentKey('moex', market, 'TEST'), self.http)
            self.assertIn('/boards/' + board + '/', adapter.security)

    def test_partial_pages_seek_and_resume_without_filling_gaps(self):
        self.http.side_effect = [marketdata(), candles(bar(0)), candles(bar(2))]
        pages = list(self.adapter.pages(self.request))
        self.assertEqual([(p.start_ms, p.stop_ms) for p in pages],
                         [(T, T + MIN), (T + MIN, T + 3 * MIN)])
        self.assertEqual(self.http.call_args.args[1]['from'], '2025-05-02 10:01:00')
        self.assertEqual([p.bars[0].time for p in pages], [T, T + 2 * MIN])
        self.assertEqual(pages[0].bars[0].volume, 50.)
        self.http.side_effect = [candles(bar(2))]
        self.assertEqual(list(self.adapter.pages(self.request, start=pages[0].stop_ms,
                                                 as_of=T + 3 * MIN)), pages[1:])

    def test_daily_moscow_date_label_on_utc_grid(self):
        day = T - 7 * 60 * MIN
        query = HistoryRequest(SBER, 'D', day, day + DAY)
        self.http.return_value = candles([11, 12, 12, 10, 1000, 100,
                                          '2025-05-02 00:00:00', '2025-05-02 23:59:59'])
        result = list(self.adapter.pages(query, as_of=query.end_ms))
        self.assertEqual(result[0].bars[0].time, day)
        self.assertEqual(self.http.call_args.args[1]['interval'], 24)

    def test_empty_invalid_duplicate_and_cancelled(self):
        self.http.return_value = candles()
        self.assertEqual(list(self.adapter.pages(self.request, as_of=T + DAY))[0].bars, ())
        for data in [candles(bar(3)), candles(bar(0), bar(0)), candles(bar(1), bar(0)),
                     candles([False, *bar(0)[1:]])]:
            self.http.return_value = data
            with self.assertRaises((ValueError, OpenPineError)) as caught:
                list(self.adapter.pages(self.request, as_of=T + DAY))
            self.assertRegex(str(caught.exception), 'ISS|increasing')
        with self.assertRaises(InterruptedError):
            list(self.adapter.pages(self.request, control=RequestControl(cancelled=lambda: True)))
        with self.assertRaises(ValueError):
            list(self.adapter.pages(self.request, as_of=T + 2 * MIN))

    def test_calendar_distinguishes_closed_slots_from_missing_data(self):
        fields = 'date is_work_day start_time stop_time'
        self.http.return_value = table('dailytable', fields,
                                       ['2025-05-02', 1, '10:00:00', '10:00:59'],
                                       ['2025-05-02', 1, '10:02:00', '10:02:59'])
        schedule = self.adapter.schedule(self.request, self.control)
        query = DataQuery(SBER.pine_symbol, '1', T, T + 3 * MIN)
        report = coverage_report(query, (), as_of=T + DAY, market_schedule=schedule)
        self.assertEqual(report['counts']['market_closed'], 1)
        self.assertEqual(report['counts']['missing_candle'], 2)
        self.http.return_value = table('dailytable', fields, ['2025-05-02', 0, None, None])
        self.assertEqual(self.adapter.schedule(self.request, self.control)['open_intervals'], [])
        self.http.return_value = table('dailytable', fields)
        self.assertIsNone(self.adapter.schedule(self.request, self.control))

    def test_quotes_trades_and_registry_dates(self):
        self.http.side_effect = [
            marketdata(),
            table('trades', 'SECID BOARDID TRADENO TRADEDATE TRADETIME QUANTITY PRICE',
                  ['SBER', 'TQBR', 23, '2025-05-02', '10:00:00', 7, 101.5]),
            table('dividends', 'secid registryclosedate value currencyid', ['SBER', '2025-05-02', 5.5, 'RUB'])]
        self.assertEqual(self.adapter.events('quotes', self.control)[0]['ask'], 102.)
        trade = self.adapter.events('trades', self.control)[0]
        self.assertEqual((trade['time_ms'], trade['trade_id'], trade['quantity']), (T, '23', 7.))
        dividend = self.adapter.events('dividends', self.control)[0]
        self.assertEqual(dividend['date_kind'], 'registry_close')
        self.assertNotIn('available_ms', dividend)
        with self.assertRaises(ValueError):
            self.adapter.events('expiry', self.control)

    def test_delivery_is_separate_from_last_trading_day(self):
        key = InstrumentKey('moex', 'futures', 'SEH7')
        adapter = Adapter(key, self.http)
        self.http.side_effect = [
            table('securities', 'SECID BOARDID LASTTRADEDATE LASTDELDATE',
                  ['SEH7', 'RFUD', '2027-03-18', '2027-03-19']),
            table('marketdata', 'SECID BOARDID SYSTIME', ['SEH7', 'RFUD', '2025-05-02 10:03:00'])]
        result = adapter.events('expiry', self.control)[0]
        self.assertEqual(result['last_trade_date'], '2027-03-18')
        self.assertEqual(result['delivery_date'], '2027-03-19')

    def test_sber_history_job_pins_session_and_persists_bars(self):
        from tempfile import TemporaryDirectory
        from apps.openpine.bootstrap import local_services
        from apps.openpine.history_service import HistoryJobs
        fields = 'date is_work_day start_time stop_time'
        self.http.side_effect = [
            marketdata(), securities(), marketdata(),
            table('dailytable', fields, ['2025-05-02', 1, '10:00:00', '10:00:59'],
                  ['2025-05-02', 1, '10:02:00', '10:02:59']),
            candles(bar(0), bar(2))]
        with TemporaryDirectory() as root:
            with local_services(root) as services, HistoryJobs(services, start=False) as jobs:
                jobs.resolve = lambda key: self.adapter
                task = jobs.submit(self.request.payload())
                state = jobs.process(task['task_id'])
                self.assertEqual(state['status'], 'succeeded', state)
                self.assertEqual(state['coverage']['counts']['market_closed'], 1)
                snapshot_id = state['snapshot_id']
            with local_services(root) as services:
                self.assertIn('market_schedule', services.market.manifest(snapshot_id)['provenance'])
                rows = services.market.source(snapshot_id).rows()
                self.assertEqual([row.time for row in rows], [T, T + 2 * MIN])
