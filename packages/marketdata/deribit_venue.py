"""Deribit public JSON-RPC v2. Chart volume excludes block trades and block RFQs.

https://docs.deribit.com/api-reference/market-data/public-get_tradingview_chart_data
"""
from dataclasses import replace
from math import isfinite

from packages.contracts.market import CandleObservation, InstrumentMetadata, positive_decimal
from ._asian import Windowed, book, entries, stamp
from .timeframes import floor_open, next_open
from .transport import RequestControl

HOST = 'www.deribit.com'
MARKETS = ('perpetual', 'futures', 'option')
TIMEFRAMES = ('1', '3', '5', '15', '30', '60', '120', '360', '720', 'D')
KINDS = {m: ('trade',) for m in MARKETS}
CHANNELS = {m: ('trades', 'book', 'open_interest', 'premium') for m in MARKETS}
CHANNELS['perpetual'] += ('funding',)
CHANNELS['futures'] += ('expiry',)
CHANNELS['option'] += ('options', 'expiry', 'chain', 'expiry_chain')
# public/get_instruments supports these currency partitions and no expiry filter.
# https://docs.deribit.com/api-reference/market-data/public-get_instruments
OPTION_CURRENCIES = ('BTC','ETH','USDT','EURR','USDC')
UNVERIFIED = {'option':('full_catalog',)}


def _number(value, *, signed=False):
    if type(value) not in (int, float) or not isfinite(value) or not signed and value < 0:
        raise ValueError('Invalid Deribit amount.')
    return float(value)


def _positive(value):
    number = _number(value)
    if not number:
        raise ValueError('Zero Deribit price or amount.')
    return number


def _market(row):
    if row['kind'] == 'option':
        return 'option'
    if row['kind'] != 'future':
        raise ValueError('Unsupported Deribit kind.')
    return 'perpetual' if row['settlement_period'] == 'perpetual' else 'futures'


def _spec(row):
    value = dict(expiry_ms=stamp(row['expiration_timestamp']), settlement=row['settlement_currency'],
                 multiplier=_positive(row['contract_size']), inverse=row['instrument_type'] == 'reversed')
    if row['kind'] == 'option':
        if row['option_type'] not in ('call', 'put'):
            raise ValueError('Invalid option type.')
        value.update(strike=_positive(row['strike']), right=row['option_type'])
    return value


def _resolution(tf):
    if tf not in TIMEFRAMES:
        raise ValueError('Unsupported Deribit chart resolution.')
    return '1D' if tf == 'D' else tf


class Adapter(Windowed):
    exchange, kinds, limit = 'deribit', KINDS, 500
    widths = {'trade': 6}

    def __init__(self, instrument, transport):
        super().__init__(instrument, transport)
        if instrument.price_kind != 'trade':
            raise ValueError('Only trade candles are available.')
        self._previous = None
        self._option_parts = {}
        self.progress = None

    def _get(self, name, params, control):
        envelope = self.transport('/api/v2/public/' + name, params, control=control)
        if (type(envelope) is not dict or envelope.get('jsonrpc') != '2.0' or 'error' in envelope
                or 'result' not in envelope or envelope.get('testnet', False) is not False):
            raise ValueError('Invalid Deribit production response.')
        return envelope['result']

    def _single(self, name, control, **params):
        row = self._get(name, dict(params, instrument_name=self.instrument.symbol), control)
        if type(row) is not dict or row.get('instrument_name') != self.instrument.symbol:
            raise ValueError('Wrong Deribit instrument.')
        if name == 'get_instrument' and _market(row) != self.instrument.market:
            raise ValueError('Wrong Deribit market.')
        return row

    def server_time(self, control=None):
        return stamp(self._get('get_time', {}, control))

    def _meta(self, row, observed):
        key = replace(self.instrument, symbol=row['instrument_name'])
        active = row['is_active']
        if type(active) is not bool:
            raise ValueError('Invalid Deribit trading status.')
        return InstrumentMetadata(key, row['base_currency'], row['quote_currency'],
            'TRADING' if active and row.get('state', 'open') == 'open' else 'UNAVAILABLE',
            positive_decimal(str(row['tick_size'])), positive_decimal(str(row['min_trade_amount'])), observed)

    def metadata(self, control=None):
        return self._meta(self._single('get_instrument', control), self.server_time(control))

    def _catalog(self, currency, control):
        kind = 'option' if self.instrument.market == 'option' else 'future'
        rows = self._get('get_instruments', dict(currency=currency, kind=kind, expired='false'), control)
        seen = set()
        for row in entries(rows, 50000):
            if row['kind'] != kind or row['instrument_name'] in seen:
                raise ValueError('Duplicate or mismatched Deribit contract.')
            seen.add(row['instrument_name'])
            if _market(row) == self.instrument.market:
                yield row

    def discover(self, control=None):
        if self.instrument.market == 'option':
            return self._options(control or RequestControl())
        observed = self.server_time(control)
        return tuple(self._meta(row, observed) for row in self._catalog('any', control))

    def _options(self, control):
        """Resume complete currency responses within Deribit's one-minute cache horizon."""
        observed = self.server_time(control)
        parts = self._option_parts
        previous = None
        for currency in OPTION_CURRENCIES:
            control.check()
            if self.progress and currency not in parts:
                saved=self.progress.option_part(currency,observed)
                if saved is not None:parts[currency]=saved
            if currency in parts and 0 <= observed-parts[currency][0] < 60000:
                continue
            if previous is not None:
                control.wait(max(0, 1-(control.clock()-previous)))
            previous = control.clock()
            rows = tuple(self._catalog(currency,control))
            if any(row['settlement_currency'] != currency for row in rows):
                raise ValueError('Mismatched Deribit currency partition.')
            parts[currency] = (observed, tuple(self._meta(row,observed) for row in rows))
            if self.progress:self.progress.save_option_part(currency,observed,parts[currency][1])
        result = tuple(replace(item,observed_at=observed) for currency in OPTION_CURRENCIES for item in parts[currency][1])
        names = {item.instrument.symbol for item in result}
        labels = self._get('get_expirations',dict(currency='any',kind='option'),control)['option']
        if (len(names)!=len(result) or not names or type(labels) is not list
                or {s.rsplit('-',3)[1] for s in names} != set(labels)):
            raise ValueError('Incomplete or inconsistent Deribit option expirations.')
        parts.clear()
        if self.progress:self.progress.clear_option_parts()
        return result

    def nearby_quotes(self,control):
        # If the bulk BTC options feed times out, mark this slice as partial.
        tick=self._get('ticker',dict(instrument_name='BTC-PERPETUAL'),control)
        if tick['instrument_name']!='BTC-PERPETUAL':raise ValueError('Unexpected index reference.')
        price=_positive(tick['index_price'])
        options=[r for r in self._catalog('BTC',control) if r.get('is_active')]
        options.sort(key=lambda r:(r['expiration_timestamp'],abs(r['strike']-price),r['instrument_name']))
        for r in options[:6]:
            symbol=r['instrument_name']
            row=Adapter(replace(self.instrument,symbol=symbol),self.transport)._single('ticker',control)
            yield dict(symbol=symbol,last=row.get('last_price'),bid=row.get('best_bid_price'),
                       ask=row.get('best_ask_price'),volume=row['stats'].get('volume'),
                       open_interest=row['open_interest'],time_ms=row['timestamp'])

    def fetch(self, tf, start, end, control):
        data = self._get('get_tradingview_chart_data', dict(instrument_name=self.instrument.symbol,
            start_timestamp=start, end_timestamp=end-1, resolution=_resolution(tf)), control)
        if type(data) is not dict or data.get('status') not in ('ok', 'no_data'):
            raise ValueError('Invalid Deribit candle status.')
        fields = [data[k] for k in ('ticks', 'open', 'high', 'low', 'close', 'volume')]
        if (any(type(v) is not list for v in fields) or len(fields[0]) > self.limit
                or data['status'] == 'no_data' and any(fields)):
            raise ValueError('Unexpected chart response.')
        # Windowed validates UTC alignment, chronology and bounds, reverse wire order here.
        return [[stamp(t), *(str(_number(x)) for x in values)] for t, *values in zip(*fields, strict=True)][::-1]

    def subscription(self, timeframe):
        channel = 'chart.trades.' + self.instrument.symbol + '.' + _resolution(timeframe)
        return 'wss://www.deribit.com/ws/api/v2', dict(jsonrpc='2.0', id=1, method='public/subscribe',
                                                       params=dict(channels=[channel]))

    def decode(self, payload, timeframe, received_at):
        channel, = self.subscription(timeframe)[1]['params']['channels']
        if type(payload) is not dict or payload.get('jsonrpc') != '2.0' or 'error' in payload:
            raise ValueError('Invalid Deribit WebSocket envelope.')
        if payload.get('id') == 1 and payload.get('result') == [channel]:
            return ()
        if payload.get('method') != 'subscription' or payload['params']['channel'] != channel:
            raise ValueError('Unexpected Deribit subscription.')
        row = payload['params']['data']
        tick = stamp(row['tick'])
        if tick != floor_open(tick, timeframe):
            raise ValueError('Misaligned Deribit candle.')
        # No exchange event timestamp or final flag. Only the next interval seals this one.
        current = CandleObservation(self.instrument, timeframe, tick, next_open(tick, timeframe)-1,
            received_at, received_at, False, *(_number(row[k]) for k in ('open','high','low','close','volume')))
        previous = self._previous
        if previous is not None and tick < previous.open_time:
            raise ValueError('Deribit chart moved backwards.')
        self._previous = current
        if previous is not None and tick > previous.open_time:
            if tick != previous.close_time + 1:
                from .stream import StreamDisconnected
                raise StreamDisconnected('Missing Deribit interval. Recover via REST.')
            return replace(previous, closed=True, exchange_event_time=received_at, received_at=received_at), current
        return (current,)

    def _chain(self, control, *, by_expiry=False):
        ref = self._single('get_instrument', control)
        settlement = ref['settlement_currency']
        symbols = {row['instrument_name']: row for row in self._catalog(settlement, control)
                   if row['base_currency'] == ref['base_currency'] and row['settlement_currency'] == settlement}
        if self.instrument.symbol not in symbols:
            raise ValueError('Requested option does not belong to an active chain.')
        if by_expiry:
            selected = [r for r in symbols.values() if r['expiration_timestamp'] == ref['expiration_timestamp']]
            if len(selected) > 100:
                raise ValueError('More than 100 options at this expiry. Select the bulk chain instead.')
            result = []
            for item in selected:
                control.check()
                key = replace(self.instrument, symbol=item['instrument_name'])
                row = Adapter(key, self.transport)._single('ticker', control)
                result.append(dict(_risk(row), symbol=key.symbol, **_spec(item),
                                   open_interest=_number(row['open_interest']), mark=_number(row['mark_price'])))
            return tuple(sorted(result, key=lambda x: (x['strike'], x['right'])))
        result, seen = [], set()
        rows = self._get('get_book_summary_by_currency', dict(currency=settlement, kind='option'), control)
        for row in entries(rows, 50000):
            name = row['instrument_name']
            if name not in symbols:
                continue
            if name in seen:
                raise ValueError('Duplicate Deribit option.')
            seen.add(name)
            result.append(dict(time_ms=stamp(row['creation_timestamp']), symbol=name, **_spec(symbols[name]),
                mark=_number(row['mark_price']), iv=_number(row['mark_iv']) / 100 if row.get('mark_iv') is not None else None,
                open_interest=_number(row['open_interest'])))
        return tuple(sorted(result, key=lambda x: (x['expiry_ms'], x['strike'], x['right'])))

    def events(self, channel, control=None):
        control = control or RequestControl()
        symbol = self.instrument.symbol
        if channel not in CHANNELS[self.instrument.market]:
            raise ValueError('Unsupported Deribit channel.')
        if channel in ('chain','expiry_chain'):
            return self._chain(control, by_expiry=channel=='expiry_chain')
        if channel == 'expiry':
            row = self._single('get_instrument', control)
            return (dict(time_ms=self.server_time(control), **_spec(row)),)
        if channel == 'trades':
            rows = self._get('get_last_trades_by_instrument', dict(instrument_name=symbol, count=100,
                             sorting='desc'), control)['trades']
            result = []
            for row in reversed(entries(rows, 100)):
                if row['instrument_name'] != symbol or row['direction'] not in ('buy','sell') or not row['trade_id']:
                    raise ValueError('Invalid Deribit trade.')
                result.append(dict(time_ms=stamp(row['timestamp']), price=_positive(row['price']),
                                   quantity=_positive(row['amount']), side=row['direction'], trade_id=str(row['trade_id'])))
            return tuple(result)
        if channel == 'book':
            row = self._single('get_order_book', control, depth=20)
            data = {k: [[str(_positive(x)) for x in level] for level in row[k]] for k in ('bids','asks')}
            return (dict(book(dict(data, ts=row['timestamp']), 'bids', 'asks'), update_id=row['change_id']),)
        if channel == 'funding':
            end = self.server_time(control)
            rows = self._get('get_funding_rate_history', dict(instrument_name=symbol,
                             start_timestamp=end - 48*3600000, end_timestamp=end), control)
            return tuple(dict(time_ms=stamp(r['timestamp']), rate=_number(r['interest_1h'], signed=True),
                              price=_positive(r['index_price']), period_ms=3600000) for r in entries(rows))
        row = self._single('ticker', control)
        event = dict(time_ms=stamp(row['timestamp']))
        if channel == 'open_interest':
            event.update(open_interest=_number(row['open_interest']))
        elif channel == 'premium':
            event.update(mark=_number(row['mark_price']), index=_positive(row['index_price']))
        else:
            event = _risk(row)
        return (event,)


def _risk(row):
    return dict(time_ms=stamp(row['timestamp']), iv=_number(row['mark_iv']) / 100,
                underlying=_positive(row['underlying_price']),
                **{k: _number(row['greeks'][k], signed=True) for k in ('delta','gamma','vega','theta','rho')})

LIVE_MARKETS = ('perpetual', 'futures')
SAMPLE = {'perpetual': 'BTC-PERPETUAL', 'futures': 'SYMBOL', 'option': 'SYMBOL'}
