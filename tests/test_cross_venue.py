"""Persist three disjoint feeds, restart, then evaluate request.security offline."""

import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from apps.openpine.bootstrap import local_manager
from apps.openpine.history_service import HistoryJobs
from apps.openpine.launches import Launches
from packages.contracts.market import HistoryRequest, InstrumentKey
from packages.marketdata.history import BinanceHistory


def binance(path, params, *, control):
    if path == '/api/v3/time':
        return {'serverTime': 180000}
    if path == '/api/v3/exchangeInfo':
        return {'symbols': [dict(symbol='BTCUSDT', baseAsset='BTC', quoteAsset='USDT', status='TRADING',
            filters=[dict(filterType='PRICE_FILTER', tickSize='0.1'), dict(filterType='LOT_SIZE', stepSize='1')])]}
    assert path == '/api/v3/klines'
    return [[t, '10', '13', '9', str(10 + i), '1', t + 59999, '1', 1, '0', '0', '0']
            for i, t in enumerate((0, 60000, 120000))][:params['limit']]


def bybit(path, params, *, control):
    if path == '/v5/market/time':
        return dict(retCode=0, result=dict(timeNano='180000000000'))
    if path == '/v5/market/instruments-info':
        rows = [dict(symbol='BTCUSDT', baseCoin='BTC', quoteCoin='USDT', status='Trading',
                     priceFilter=dict(tickSize='0.1'), lotSizeFilter=dict(basePrecision='1'))]
    else:
        assert path == '/v5/market/kline'
        rows = [[str(i * 60000), '20', '23', '19', str(20 + i), '1', '20'] for i in (2, 1, 0)]
    return dict(retCode=0, result=dict(category='spot', symbol='BTCUSDT', list=rows))


def okx(path, params, *, control):
    if path == '/api/v5/public/time':
        rows = [dict(ts='180000')]
    elif path == '/api/v5/public/instruments':
        rows = [dict(instId='BTC-USDT', instType='SPOT', baseCcy='BTC', quoteCcy='USDT', state='live',
                     tickSz='0.1', lotSz='1')]
    else:
        assert path == '/api/v5/market/history-candles'
        rows = [[str(i * 60000), '30', '33', '29', str(30 + i), '1', '30', '30', '1'] for i in (2, 1, 0)]
    return dict(code='0', data=rows)


class CrossVenueTests(unittest.TestCase):
    def acquire(self, directory):
        manager = local_manager(directory)
        try:
            with HistoryJobs(manager, provider=BinanceHistory(binance), start=False) as history:
                snapshots = []
                for symbol in ('BINANCE:BTCUSDT', 'BYBIT:BTCUSDT', 'OKX:BTC-USDT'):
                    key = InstrumentKey.from_pine(symbol)
                    task = history.submit(HistoryRequest(key, '1', 0, 180000).payload())
                    done = history.process(task['task_id'])
                    self.assertEqual(done['status'], 'succeeded', done)
                    snapshots.append(done['snapshot_id'])
                self.assertEqual(len(set(snapshots)), 3)
                return snapshots
        finally:
            manager.close()

    def evaluate(self, directory, snapshots):
        manager = local_manager(directory)
        try:
            with HistoryJobs(manager, start=False) as history:
                launches = Launches(manager, history)
                source = ('//@version=6\nstrategy("Venues")\nplot(close)\n'
                          'plot(request.security("BYBIT:BTCUSDT", "1", close))\n'
                          'plot(request.security("OKX:BTC-USDT", "1", close))\n')
                ref = manager.freeze_input(dict(source=source, source_name='venues.pine'))
                key = uuid.uuid4().hex
                primary, *contexts = [dict(kind='snapshot', snapshot_id=x) for x in snapshots]
                state = launches.create(dict(schema_version='openpine.launch-request.1', request_id=key,
                    input_ref=ref, primary=primary, contexts=contexts, inputs={}, gap_policy='fail', timeout_seconds=120))
                self.assertEqual(state['status'], 'ready', state)
                launches.start(key)
                stop = time.monotonic() + 90
                while time.monotonic() < stop:
                    status = manager.get(key)
                    if status['status'] in ('succeeded', 'failed', 'cancelled', 'timed_out'):
                        break
                    time.sleep(.02)
                self.assertEqual(status['status'], 'succeeded', status)
                return [o['values'] for o in manager.result(key)['result']['outputs']]
        finally:
            manager.close()

    def test_restart_replays_three_disjoint_snapshots_without_network(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = Path(temp) / 'data'
            with patch('packages.marketdata.registry.transport', side_effect={
                    'api.bybit.com': bybit, 'www.okx.com': okx}.__getitem__):
                snapshots = self.acquire(directory)
            with patch.object(HistoryJobs, 'resolve', side_effect=AssertionError('unexpected network')):
                expected = [[10, 11, 12], [20, 21, 22], [30, 31, 32]]
                self.assertEqual(self.evaluate(directory, snapshots), expected)
                self.assertEqual(self.evaluate(directory, snapshots), expected)
