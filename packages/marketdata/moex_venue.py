"""Board-scoped MOEX ISS data. Public access can be delayed.

ISS trading_progress/iss_engines, trading_progress/securities and board candles
(documentation at https://docshub.moex.com/docs/protocols/ISS/). Exchange dates
are Moscow dates. Daily bars use their trading-date label on OpenPine's UTC grid.
"""
import hashlib
import os
from pathlib import Path
import ssl
import urllib.request
from urllib.parse import urlsplit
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
# Certificate transparency log https://ct.tlscc.ru/?id=1&opt=nometadata
ROOT_SHA256 = 'd26d2d0231b7c39f92cc738512ba54103519e4405d68b5bd703e9788ca8ecf31'


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def iss_opener(request, *, timeout):
    """Optional dedicated root for ISS only. No global or system trust changes."""
    parts = urlsplit(request.full_url)
    if parts.scheme != 'https' or parts.netloc != HOST or not parts.path.startswith('/iss/'):
        raise ValueError('Expected HTTPS request to MOEX ISS.')
    path = os.environ.get('OPENPINE_MOEX_CA_FILE')
    if not path:
        return urllib.request.urlopen(request, timeout=timeout)
    with Path(path).open('rb') as stream:
        raw = stream.read(16385)
    if len(raw) > 16384:
        raise ValueError('Expected a single MOEX trusted root PEM file.')
    der = ssl.PEM_cert_to_DER_cert(raw.decode('ascii'))
    if hashlib.sha256(der).hexdigest() != ROOT_SHA256:
        raise ValueError('MOEX trusted root fingerprint mismatch.')
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cadata=der)
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=context))
    return opener.open(request, timeout=timeout)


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
CHANNELS['equities'] += ('dividends', 'auctions', 'splits')
CHANNELS['bonds'] += ('bond_terms', 'coupons', 'amortizations')
CHANNELS['futures'] += ('expiry',)
CHANNELS['options'] += ('expiry',)
CHANNELS['index'] = ('quotes',)
CHANNELS['fx'] = ('quotes',)
RESTRICTED = {'fx': ('trades',)}
UNVERIFIED = {'equities': ('dividends',)}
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
    merged = []
    for lo, hi in sorted(windows):
        # Distinct exchange sessions can share one rounded hourly bucket.
        if merged and merged[-1][1] >= lo:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    payload = {'schema_version': 'openpine.market-schedule.1', 'start_ms': start,
               'end_ms': end, 'open_intervals': merged}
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
        columns = 'SECID,BOARDID,MINSTEP,LOTSIZE,STATUS,CURRENCYID,DECIMALS'
        data = self._fetch(self.path, 'securities', control, **{'securities.columns': columns})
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
        if channel in ('quotes', 'auctions'):
            row = self._marketdata(control)
            quote = {'time_ms': _stamp(row['systime']), 'board': self.board}
            for field, name in (('tradingsession', 'session'), ('tradingstatus', 'trading_status')):
                if row.get(field) is not None:
                    quote[name] = str(row[field])
            fields = {'bid': 'bid', 'offer': 'ask', 'last': 'last', 'currentvalue': 'last',
                      'openposition': 'openposition', 'yield': 'yield_pct', 'duration': 'duration_days'}
            if channel == 'auctions':
                fields = {'closingauctionprice': 'close_price', 'closingauctionvolume': 'close_volume'}
                if all(row.get(field) is None for field in fields):
                    return ()
            for field, name in fields.items():
                if row.get(field) is not None:
                    quote[name] = _number(row[field])
            return (quote,)
        if channel == 'bond_terms':
            data = self._fetch(self.security, 'securities', control)
            row = _one(_rows(data, 'securities', 'secid', 'facevalue', 'faceunit', 'matdate'))
            self._identity(row)
            result = {'time_ms': self.server_time(control), 'board': self.board,
                      'face_value': _number(row['facevalue']), 'face_currency': row['faceunit']}
            if result['face_value'] <= 0 or not result['face_currency']:
                raise ValueError('Missing bond denomination.')
            for field, name in (('couponvalue', 'coupon_value'), ('accruedint', 'accrued_interest'),
                                ('couponpercent', 'coupon_pct'), ('couponperiod', 'coupon_days')):
                if row.get(field) is not None:
                    result[name] = _number(row[field])
            for field, name in (('matdate', 'maturity'), ('nextcoupon', 'next_coupon'),
                                ('settledate', 'settlement')):
                if row.get(field) not in ('0000-00-00', None, ''):
                    result[name] = date.fromisoformat(row[field]).isoformat()
            return (result,)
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
            if row.get('optiontype') is not None:
                if row['optiontype'] not in ('C', 'P'):
                    raise ValueError('Invalid ISS option type.')
                result['option_type'] = {'C': 'call', 'P': 'put'}[row['optiontype']]
            for field, name in (('underlyingasset', 'underlying'), ('assetcode', 'asset_code')):
                if row.get(field):
                    result[name] = row[field]
            if row.get('stepprice') is not None:
                result['step_price'] = _number(row['stepprice'])
            return (result,)
        if channel == 'splits':
            data = self._fetch('/iss/statistics/engines/stock/splits', channel, control)
            rows = _rows(data, channel, 'secid', 'tradedate', 'before', 'after')
            result = []
            for row in rows:
                if row['secid'] != self.instrument.symbol:
                    continue
                if any(type(row[k]) != int or row[k] <= 0 for k in ('before','after')):
                    raise ValueError('Invalid split ratio.')
                result.append(dict(time_ms=_stamp(row['tradedate'],True),date_kind='trade_date',
                                   before=row['before'],after=row['after']))
            return tuple(sorted(result,key=lambda r:r['time_ms']))
        if channel in ('coupons','amortizations'):
            data = self._fetch('/iss/securities/'+self.instrument.symbol+'/bondization',channel,control)
            field = 'coupondate' if channel == 'coupons' else 'amortdate'
            result = []
            for row in _rows(data,channel,'secid',field,'faceunit','value'):
                if row['secid'] != self.instrument.symbol:
                    raise ValueError('Mismatched bond schedule.')
                result.append(dict(time_ms=_stamp(row[field],True),date_kind=field,currency=row['faceunit'],
                                   value=_number(row['value']) if row['value'] is not None else None,
                                   record_date=row.get('recorddate'),scheduled=True))
            return tuple(sorted(result,key=lambda r:r['time_ms']))
        if channel == 'dividends':
            data = self._fetch('/iss/securities/' + self.instrument.symbol + '/dividends',
                               'dividends', control)
            return dividend_schedule(self.instrument,data)
        data = self._fetch(self.security + '/trades', 'trades', control, reversed=1, limit=100)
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
        return tuple(sorted(result, key=lambda item: (item['time_ms'], int(item['trade_id']))))

LIVE_MARKETS = ()
SAMPLE = {'equities': 'SBER', 'index': 'IMOEX', 'bonds': 'SU26238RMFS4', 'fx': 'USD000UTSTOM', 'futures': 'SYMBOL', 'options': 'SYMBOL'}


def dividend_schedule(key,data):
    if key.profile!="moex.equities":raise ValueError("Select MOEX equities.")
    rows = _rows(data, 'dividends', 'secid', 'registryclosedate', 'value', 'currencyid')
    if len(rows)>10000:raise ValueError('Too many dividend records.')
    result = []
    for row in rows:
        if row['secid'] != key.symbol or _number(row['value'])<0 or type(row['currencyid'])!=str or len(row['currencyid'])!=3:
            raise ValueError('ISS dividend instrument mismatch.')
        # Registry close is a date label. No ex-date or publication
        # timestamp can be inferred for a point-in-time strategy.
        result.append({'time_ms': _stamp(row['registryclosedate'], True),
                       'date_kind': 'registry_close', 'currency': row['currencyid'],
                       'value': _number(row['value'])})
    return tuple(sorted(result, key=lambda item: item['time_ms']))
