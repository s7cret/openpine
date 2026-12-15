"""Board-scoped MOEX ISS data. Public access can be delayed.

ISS trading_progress/iss_engines, trading_progress/securities and board candles
(documentation at https://docshub.moex.com/docs/protocols/ISS/). Exchange dates
are Moscow dates. Daily bars use their trading-date label on OpenPine's UTC grid.
"""
from datetime import UTC, date, datetime
from math import isfinite
from zoneinfo import ZoneInfo

from packages.contracts.calendar import floor_open, next_open, utc_datetime, utc_milliseconds
from packages.contracts.market import InstrumentKey, InstrumentMetadata, positive_decimal
from packages.contracts.market_schedule import MarketSchedule
from packages.contracts.model import HistoricalBar, HistoricalData
from packages.contracts.wire import digest
from . import validate_data
from .history import HistoryPage
from .transport import RequestControl

HOST = 'iss.moex.com'
BOARDS = {
    'equities': ('stock', 'shares', 'TQBR'),
    'bonds': ('stock', 'bonds', 'TQOB'),
    'futures': ('futures', 'forts', 'RFUD'),
    'options': ('futures', 'options', 'ROPD'),
    'fx': ('currency', 'selt', 'CETS'),
    'index': ('stock', 'index', 'SNDX'),
}
MARKETS = tuple(BOARDS)
INTERVALS = {'1': 1, '60': 60, 'D': 24}
TIMEFRAMES = tuple(INTERVALS)
CHANNELS = {market: ('quotes', 'trades') for market in MARKETS}
CHANNELS['equities'] += ('dividends',)
CHANNELS['futures'] += ('expiry',)
CHANNELS['options'] += ('expiry',)
CHANNELS['index'] = ('quotes',)
MSK = ZoneInfo('Europe/Moscow')


def _stamp(value, daily=False):
    if type(value) is not str:
        raise ValueError('Missing ISS date.')
    moment = datetime.fromisoformat(value)
    if moment.tzinfo is not None:
        raise ValueError('Expected Moscow wall time.')
    if daily:
        moment = datetime.combine(moment.date(), datetime.min.time(), UTC)
    else:
        moment = moment.replace(tzinfo=MSK)
    result = utc_milliseconds(moment)
    if result < 0 or not daily and utc_datetime(result).astimezone(MSK) != moment:
        raise ValueError('Invalid Moscow timestamp.')
    return result


def _rows(payload, name, *required):
    table = payload.get(name) if type(payload) is dict else None
    if type(table) is not dict or type(table.get('data')) is not list:
        raise ValueError(f'Missing ISS table {name}.')
    columns = table.get('columns')
    if type(columns) is not list or not all(type(c) is str for c in columns):
        raise ValueError('Invalid ISS columns.')
    names = [c.lower() for c in columns]
    if len(set(names)) != len(names) or not set(required).issubset(names):
        raise ValueError(f'Invalid ISS schema for {name}.')
    result = []
    for row in table['data']:
        if type(row) is not list:
            raise ValueError('Malformed ISS row.')
        result.append(dict(zip(names, row, strict=True)))
    return result


def _number(value):
    if type(value) not in (int, float) or not -1e308 < value < 1e308 or not isfinite(value):
        raise ValueError('Invalid ISS numeric field.')
    return float(value)


def _one(rows):
    if len(rows) != 1:
        raise ValueError('Expected one board-specific ISS row.')
    return rows[0]


def session_schedule(request, rows):
    """Pin only dated engine windows. Weekly defaults cannot prove a holiday."""
    tf = request.timeframe
    if tf not in ('1', '60'):
        return None
    start = floor_open(request.start_ms, tf)
    end = next_open(request.end_ms - 1, tf)
    first = utc_datetime(start).astimezone(MSK).date()
    last = utc_datetime(end - 1).astimezone(MSK).date()
    dates, windows = {}, []
    for row in rows:
        day = date.fromisoformat(row['date'])
        if not first <= day <= last:
            continue
        if type(row['is_work_day']) is not int or row['is_work_day'] not in (0, 1):
            raise ValueError('Invalid ISS session status.')
        active = row['is_work_day']
        if day in dates and (not active or not dates[day]):
            raise ValueError('Conflicting ISS sessions.')
        dates[day] = active
        if active:
            a = _stamp(f"{day} {row['start_time']}")
            b = _stamp(f"{day} {row['stop_time']}")
            if b <= a:
                raise ValueError('Invalid ISS session interval.')
            # Include grid slots partially intersecting the engine session.
            a, b = max(start, floor_open(a, tf)), min(end, next_open(b - 1, tf))
            if a < b:
                windows.append([a, b])
    if len(dates) != (last - first).days + 1:
        return None
    payload = {'schema_version': 'openpine.market-schedule.1', 'start_ms': start,
               'end_ms': end, 'open_intervals': sorted(windows)}
    return MarketSchedule.from_payload(payload, tf).payload()


class Adapter:
    def __init__(self, instrument, transport):
        if (instrument.exchange != 'moex' or instrument.market not in BOARDS
                or instrument.price_kind != 'trade'):
            raise ValueError('Unsupported MOEX instrument.')
        self.instrument, self.transport = instrument, transport
        self.engine, market, self.board = BOARDS[instrument.market]
        self.path = f'/iss/engines/{self.engine}/markets/{market}/boards/{self.board}/securities'
        self.security = self.path + '/' + instrument.symbol

    def _fetch(self, path, table, control, **params):
        control.check()
        return self.transport(path + '.json', {'iss.meta': 'off', 'iss.only': table, **params},
                              control=control)

    def _identity(self, row, *, all_symbols=False):
        if (row.get('boardid', row.get('boardname')) != self.board
                or not all_symbols and row.get('secid') != self.instrument.symbol):
            raise ValueError('ISS instrument or board mismatch.')

    def _marketdata(self, control):
        data = self._fetch(self.security, 'marketdata', control)
        row = _one(_rows(data, 'marketdata', 'secid', 'systime'))
        self._identity(row)
        return row

    def server_time(self, control):
        # Pin the last ISS observation, including the public feed's delay.
        return _stamp(self._marketdata(control)['systime'])

    def _metadata(self, row, as_of):
        self._identity(row, all_symbols=True)
        symbol = row['secid']
        market = self.instrument.market
        key = InstrumentKey('moex', market, symbol)
        quote = row.get('currencyid') or 'RUB'
        tick = row.get('minstep')
        if tick is None and market == 'index' and type(row.get('decimals')) is int and 0 <= row['decimals'] <= 16:
            tick = f"1e-{row['decimals']}"
        quantity = 1 if market in ('index', 'futures', 'options') else row.get('lotsize')
        return InstrumentMetadata(key, symbol, 'RUB' if quote == 'SUR' else quote,
                                  row.get('status') or 'UNKNOWN', positive_decimal(str(tick)),
                                  positive_decimal(str(quantity)), as_of)

    def metadata(self, control):
        data = self._fetch(self.security, 'securities', control)
        row = _one(_rows(data, 'securities', 'secid'))
        self._identity(row)
        return self._metadata(row, self.server_time(control))

    def discover(self, control):
        data = self._fetch(self.path, 'securities', control)
        observed = utc_milliseconds(datetime.now(UTC))
        seen = set()
        for row in _rows(data, 'securities', 'secid'):
            control.check()
            if row['secid'] in seen:
                raise ValueError('Duplicate ISS instrument.')
            seen.add(row['secid'])
            yield self._metadata(row, observed)

    def schedule(self, request, control):
        if request.instrument != self.instrument:
            raise ValueError('ISS schedule instrument mismatch.')
        if request.timeframe == 'D':
            return None
        data = self._fetch('/iss/engines/' + self.engine, 'dailytable', control)
        if type(data) is dict and 'dailytable' not in data:
            return None
        return session_schedule(request, _rows(data, 'dailytable', 'date', 'is_work_day',
                                              'start_time', 'stop_time'))

    def pages(self, request, *, start=None, stop=None, as_of=None, control=None):
        tf = request.timeframe
        if request.instrument != self.instrument or request.source != 'rest' or tf not in TIMEFRAMES:
            raise ValueError('Unsupported ISS request.')
        control = control or RequestControl()
        as_of = self.server_time(control) if as_of is None else as_of
        cursor = request.start_ms if start is None else start
        stop = request.end_ms if stop is None else stop
        if not request.start_ms <= cursor <= stop <= request.end_ms <= as_of:
            raise ValueError('Invalid ISS range or future request.')
        stop = min(stop, floor_open(as_of, tf))
        zone = UTC if tf == 'D' else MSK
        def label(timestamp):
            return utc_datetime(timestamp).astimezone(zone).strftime('%Y-%m-%d %H:%M:%S')
        while cursor < stop:
            lo = cursor if floor_open(cursor, tf) == cursor else next_open(cursor, tf)
            if lo >= stop:
                yield HistoryPage(cursor, stop, (), digest([]))
                return
            params = {'from': label(lo), 'till': label(stop - 1),
                      'interval': INTERVALS[tf], 'limit': 500, 'start': 0}
            data = self._fetch(self.security + '/candles', 'candles', control, **params)
            rows = _rows(data, 'candles', 'begin', 'end', 'open', 'close', 'high', 'low', 'volume')
            if len(rows) > 500:
                raise ValueError('Oversized ISS page.')
            bars = []
            for row in rows:
                t = _stamp(row['begin'], tf == 'D')
                if not lo <= t < stop or floor_open(t, tf) != t or not t <= _stamp(row['end']) < next_open(t, tf):
                    raise ValueError('Invalid ISS candle boundary.')
                bars.append(HistoricalBar(t, *(_number(row[k]) for k in ('close','open','high','low','volume'))))
            if bars:
                validate_data(HistoricalData(self.instrument.key, self.instrument.pine_symbol, tf,
                                             tuple(bars), schema_version='openpine.historical-bars.2'))
            # ISS may cap a page below the requested limit. Seek by candle
            # boundary until an empty response, including after a restart.
            end = min(stop, next_open(bars[-1].time, tf)) if bars else stop
            yield HistoryPage(cursor, end, tuple(bars), digest(data))
            cursor = end

    def events(self, channel, control):
        """Snapshot observations, not a reconstruction of missed tick history."""
        if channel not in CHANNELS[self.instrument.market]:
            raise ValueError('Unsupported ISS event channel.')
        if channel == 'quotes':
            row = self._marketdata(control)
            quote = {'time_ms': _stamp(row['systime']), 'board': self.board}
            for field in ('bid', 'offer', 'last', 'currentvalue', 'openposition'):
                if row.get(field) is not None:
                    quote[{'offer': 'ask', 'currentvalue': 'last'}.get(field, field)] = _number(row[field])
            return (quote,)
        if channel == 'expiry':
            data = self._fetch(self.security, 'securities', control)
            row = _one(_rows(data, 'securities', 'secid', 'lasttradedate'))
            self._identity(row)
            result = {'time_ms': self.server_time(control), 'board': self.board,
                      'last_trade_date': date.fromisoformat(row['lasttradedate']).isoformat()}
            if row.get('lastdeldate'):
                result['delivery_date'] = date.fromisoformat(row['lastdeldate']).isoformat()
            if row.get('strike') is not None:
                result['strike'] = _number(row['strike'])
            return (result,)
        if channel == 'dividends':
            data = self._fetch('/iss/securities/' + self.instrument.symbol + '/dividends',
                               'dividends', control)
            rows = _rows(data, 'dividends', 'secid', 'registryclosedate', 'value', 'currencyid')
            result = []
            for row in rows:
                if row['secid'] != self.instrument.symbol:
                    raise ValueError('ISS dividend instrument mismatch.')
                # Registry close is a date label. No ex-date or publication
                # timestamp can be inferred for a point-in-time strategy.
                result.append({'time_ms': _stamp(row['registryclosedate'], True),
                               'date_kind': 'registry_close', 'currency': row['currencyid'],
                               'value': _number(row['value'])})
            return tuple(sorted(result, key=lambda item: item['time_ms']))
        data = self._fetch(self.security + '/trades', 'trades', control, **{'iss.reverse': 'true', 'limit': 100})
        result, seen = [], set()
        for row in _rows(data, 'trades', 'secid', 'tradeno', 'price', 'quantity', 'tradetime'):
            self._identity(row)
            quantity = _number(row['quantity'])
            if quantity <= 0:
                raise ValueError('Invalid ISS trade quantity.')
            if row.get('tradedate'):
                timestamp = _stamp(f"{row['tradedate']} {row['tradetime']}")
            elif row.get('systime'):
                # Some stock tables omit the trading date. Do not mix the
                # Moscow wall clock of a trade with a different session date.
                timestamp = _stamp(row['systime'])
            else:
                raise ValueError('Undated ISS trade.')
            trade_id = row['tradeno']
            if type(trade_id) not in (int, str) or not str(trade_id).isdigit() or str(trade_id) in seen:
                raise ValueError('Missing or duplicate ISS trade ID.')
            seen.add(str(trade_id))
            side = row.get('buysell')
            if side not in (None, '', 'B', 'S'):
                raise ValueError('Invalid ISS trade direction.')
            result.append({'time_ms': timestamp, 'board': self.board, 'trade_id': str(trade_id),
                           'time_source': 'exchange' if row.get('tradedate') else 'observed',
                           'price': _number(row['price']), 'quantity': quantity, 'quantity_unit': 'lots',
                           'side': {'B': 'buy', 'S': 'sell'}.get(side)})
        return tuple(sorted(result, key=lambda item: item['time_ms']))
