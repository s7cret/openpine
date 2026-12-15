"""Binance public REST adapters. Futures volume stays in native units (contracts on COIN-M)."""

from dataclasses import replace
from decimal import Decimal
from urllib.parse import quote

from packages.contracts.calendar import MAX_TIME, UTC_DAY_MS, shift_open
from packages.contracts.market import HistoryRequest, InstrumentKey, InstrumentMetadata, positive_decimal
from packages.contracts.wire import digest
from .history import HistoryPage, normalize_rows
from .stream import normalize
from .timeframes import INTERVALS, check, floor_open
from .transport import RequestControl

HOST = {'spot': 'https://api.binance.com', 'usdm': 'https://fapi.binance.com',
        'coinm': 'https://dapi.binance.com', 'option': 'https://eapi.binance.com'}
PREFIX = {'spot': '/api/v3/', 'usdm': '/fapi/v1/', 'coinm': '/dapi/v1/', 'option': '/eapi/v1/'}
MARKETS = ('usdm', 'coinm', 'option')
TIMEFRAMES = tuple(INTERVALS)
FUTURES = ('usdm', 'coinm')
CHANNELS = {m: ('trades', 'book') for m in HOST}
for _market in FUTURES:
    CHANNELS[_market] += ('funding', 'open_interest', 'premium')
CHANNELS['option'] += ('options',)
WS = {'spot': 'wss://stream.binance.com:9443/ws/', 'usdm': 'wss://fstream.binance.com/market/ws/',
      'coinm': 'wss://dstream.binance.com/ws/'}


def _stamp(value):
    if type(value) is not int or not 0 <= value < MAX_TIME:
        raise ValueError('Invalid Binance timestamp.')
    return value


def _rows(rows, limit):
    if type(rows) is not list or len(rows) > limit or any(type(row) is not dict for row in rows):
        raise ValueError('Invalid Binance response.')
    return rows


def _signed(value):
    if type(value) is not str or len(value) > 64:
        raise ValueError('Invalid Binance decimal.')
    if value in ('0', '-0'):
        return '0'
    unsigned = value.removeprefix('-')
    if unsigned.replace('.', '', 1).strip('0') == '' and unsigned not in ('', '.'):
        return '0'
    return ('-' if value.startswith('-') else '') + positive_decimal(unsigned)


def _levels(rows, descending):
    if type(rows) is not list or len(rows) > 100:
        raise ValueError('Invalid Binance depth.')
    levels = []
    for row in rows:
        if type(row) is not list or len(row) != 2:
            raise ValueError('Invalid Binance depth level.')
        price, size = map(positive_decimal, row)
        if levels and (Decimal(price) >= Decimal(levels[-1][0]) if descending else
                       Decimal(price) <= Decimal(levels[-1][0])):
            raise ValueError('Invalid order of book levels.')
        levels.append([price, size])
    return levels


class Adapter:
    def __init__(self, instrument, transport):
        if (instrument.exchange != 'binance' or instrument.market not in HOST
                or instrument.market not in FUTURES and instrument.price_kind != 'trade'):
            raise ValueError('Unsupported Binance instrument.')
        self.instrument, self.transport = instrument, transport
        self.market = instrument.market

    def _get(self, name, params, control):
        return self.transport(PREFIX[self.market] + name, params, control=control)

    def server_time(self, control=None):
        data = self._get('time', {}, control)
        return _stamp(data.get('serverTime') if type(data) is dict else None)

    def discover(self, control=None):
        observed = self.server_time(control)
        data = self._get('exchangeInfo', {}, control)
        if type(data) is not dict:
            raise ValueError('Invalid Binance exchange information.')
        options = self.market == 'option'
        rows = _rows(data.get('optionSymbols' if options else 'symbols'), 100000)
        bases = {r['underlying']: r['baseAsset'] for r in _rows(data.get('optionContracts', []), 10000)}
        result, seen = [], set()
        for row in rows:
            key = InstrumentKey('binance', self.market, row['symbol'])
            if key in seen:
                raise ValueError('Duplicate Binance symbol.')
            seen.add(key)
            filters = {f['filterType']: f for f in _rows(row['filters'], 128)}
            price = filters['PRICE_FILTER']
            lot = filters.get('LOT_SIZE', price if options else {})
            base = bases[row['underlying']] if options else row['baseAsset']
            status = row.get('contractStatus', row.get('status'))
            result.append(InstrumentMetadata(key, base, row['quoteAsset'], status,
                positive_decimal(price['tickSize']), positive_decimal(lot['stepSize']), observed))
        return tuple(result)

    def metadata(self, control=None):
        for row in self.discover(control):
            if row.instrument.symbol == self.instrument.symbol:
                return replace(row, instrument=self.instrument)
        raise ValueError('Unknown Binance instrument.')

    def pages(self, request, *, start=None, stop=None, as_of=None, control=None):
        if type(request) is not HistoryRequest or request.instrument != self.instrument or request.source != 'rest':
            raise ValueError('Incompatible Binance history request.')
        control = control or RequestControl()
        tf = check(request.timeframe)
        as_of = self.server_time(control) if as_of is None else _stamp(as_of)
        cursor = request.start_ms if start is None else start
        end = request.end_ms if stop is None else stop
        if not request.start_ms <= cursor <= end <= request.end_ms <= as_of:
            raise ValueError('Invalid Binance history range.')
        end = min(end, floor_open(as_of, tf))
        kind = self.instrument.price_kind
        path = {'trade': 'klines', 'index': 'indexPriceKlines', 'mark': 'markPriceKlines'}[kind]
        params = {'symbol': self.instrument.symbol}
        if kind == 'index':
            params = {'pair': self.instrument.symbol.split('_', 1)[0]}
        # COIN-M returns the *last* limit observations. Never span more than
        # limit opens, even when resuming mid-bar or requesting sparse history.
        while cursor < end:
            control.check()
            boundary = min(end, cursor + 200 * UTC_DAY_MS)
            if tf.isdigit():
                boundary = min(boundary, shift_open(cursor, tf, 500))
            raw = self._get(path, dict(params, interval=INTERVALS[tf], startTime=cursor,
                                       endTime=boundary-1, limit=500), control)
            bars = normalize_rows(raw, request, cursor, boundary, as_of, 500)
            if kind != 'trade':
                bars = tuple(replace(bar, volume=None) for bar in bars)
            yield HistoryPage(cursor, boundary, bars, digest(raw))
            cursor = boundary

    def subscription(self, timeframe):
        if self.market not in WS or self.instrument.price_kind != 'trade':
            raise ValueError('Unsupported Binance kline stream.')
        symbol = quote(self.instrument.symbol.lower(), safe='')
        return WS[self.market] + symbol + '@kline_' + INTERVALS[check(timeframe)], None

    def decode(self, payload, timeframe, received_at):
        self.subscription(timeframe)
        return (normalize(payload, self.instrument, timeframe, received_at),)

    def events(self, channel, control=None):
        """One recent public batch. No synthetic reconstruction of missing events."""
        if channel not in CHANNELS[self.market] or self.instrument.price_kind != 'trade':
            raise ValueError('Unsupported Binance event channel.')
        path = {'book': 'depth', 'trades': 'trades', 'funding': 'fundingRate',
                'open_interest': 'openInterest', 'premium': 'premiumIndex', 'options': 'mark'}[channel]
        params = {'symbol': self.instrument.symbol}
        if channel in ('book', 'trades', 'funding'):
            params['limit'] = 100
        raw = self._get(path, params, control)
        if channel == 'book':
            if type(raw) is not dict:
                raise ValueError('Expected Binance book snapshot.')
            bids, asks = _levels(raw['bids'], True), _levels(raw['asks'], False)
            if bids and asks and Decimal(bids[0][0]) >= Decimal(asks[0][0]):
                raise ValueError('Crossed Binance book snapshot.')
            result = {'bids': bids, 'asks': asks}
            if 'lastUpdateId' in raw:
                result['sequence'] = _stamp(raw['lastUpdateId'])
            stamp = raw.get('T', raw.get('E', raw.get('time')))
            if stamp is None:
                result.update(time_ms=self.server_time(control), time_source='observed')
            else:
                result.update(time_ms=_stamp(stamp), time_source='exchange')
            return (result,)

        if channel in ('open_interest', 'premium') and type(raw) is dict:
            raw = [raw]
        rows = _rows(raw, 100 if channel in ('trades', 'funding') else 1)
        result = []
        for row in rows:
            if row.get('symbol', self.instrument.symbol if channel == 'trades' else None) != self.instrument.symbol:
                raise ValueError('Binance event symbol mismatch.')
            if channel == 'trades':
                qty = _signed(row['qty'])
                if self.market == 'option':
                    side = row['side']
                    if type(side) is not int or side not in (-1, 1):
                        raise ValueError('Invalid Binance option side.')
                    buy = side == 1
                    qty = qty.removeprefix('-')
                else:
                    if type(row.get('isBuyerMaker')) is not bool:
                        raise ValueError('Missing Binance trade maker flag.')
                    buy = not row['isBuyerMaker']
                trade_id = row.get('tradeId', row.get('id'))
                if type(trade_id) is not int or trade_id < 0:
                    raise ValueError('Invalid Binance trade identifier.')
                event = dict(time_ms=_stamp(row['time']), trade_id=str(trade_id), price=positive_decimal(row['price']),
                             quantity=positive_decimal(qty), side='buy' if buy else 'sell')
            elif channel == 'funding':
                event = dict(time_ms=_stamp(row['fundingTime']), rate=_signed(row['fundingRate']))
            elif channel == 'open_interest':
                oi = _signed(row['openInterest'])
                if oi.startswith('-'):
                    raise ValueError('Negative open interest.')
                event = dict(time_ms=_stamp(row['time']), open_interest=oi)
            elif channel == 'premium':
                event = dict(time_ms=_stamp(row['time']), mark=positive_decimal(row['markPrice']),
                             index=positive_decimal(row['indexPrice']))
                if row.get('lastFundingRate'):
                    event['last_funding_rate'] = _signed(row['lastFundingRate'])
            else:
                event = {key: _signed(row[key]) for key in ('markPrice', 'markIV', 'delta', 'gamma', 'vega', 'theta')}
                event.update(time_ms=self.server_time(control), time_source='observed')
            result.append(event)
        return tuple(sorted(result, key=lambda event: event['time_ms']))

LIVE_MARKETS = ('spot', 'usdm', 'coinm')
SAMPLE = {'spot': 'BTCUSDT', 'usdm': 'BTCUSDT', 'coinm': 'BTCUSD_PERP', 'option': 'SYMBOL'}
