"""Bybit V5 public REST and cumulative trade candles. Native volume units."""

from dataclasses import replace

from packages.contracts.market import CandleObservation, InstrumentMetadata, positive_decimal
from ._asian import TIMEFRAMES, Windowed, book, entries, number, signed, stamp, trade
from .timeframes import floor_open, next_open
from .transport import RequestControl

HOST = 'api.bybit.com'
MARKETS = ('spot', 'linear', 'inverse', 'option')
KINDS = {'spot': ('trade',), 'option': ('mark',),
         'linear': ('trade', 'mark', 'index'), 'inverse': ('trade', 'mark', 'index')}
CHANNELS = {market: ('trades', 'book') for market in MARKETS}
for _market in ('linear', 'inverse'):
    CHANNELS[_market] += ('funding', 'open_interest')
CHANNELS['option'] += ('options',)
_CANDLES = {'trade': 'kline', 'mark': 'mark-price-kline', 'index': 'index-price-kline'}


class Adapter(Windowed):
    exchange, kinds, limit = 'bybit', KINDS, 500
    widths = {'trade': 7, 'mark': 5, 'index': 5}

    def _get(self, name, params, control):
        response = self.transport('/v5/market/' + name, params, control=control)
        if (type(response) is not dict or type(response.get('retCode')) is not int or response['retCode'] != 0
                or type(response.get('result')) is not dict):
            raise ValueError('Invalid or unsuccessful Bybit response.')
        data = response['result']
        if (data.get('category', self.instrument.market) != self.instrument.market
                or data.get('symbol', self.instrument.symbol) != self.instrument.symbol):
            raise ValueError('Bybit response belongs to a different instrument.')
        return data

    def server_time(self, control=None):
        value = self._get('time', {}, control).get('timeNano')
        if type(value) is not str or not value.isdecimal() or len(value) > 21:
            raise ValueError('Invalid Bybit server time.')
        return stamp(int(value) // 1_000_000)

    def fetch(self, tf, start, end, control):
        key = self.instrument
        row = self._get(_CANDLES[key.price_kind], dict(category=key.market, symbol=key.symbol,
                        interval=tf, start=start, end=end - 1, limit=self.limit), control)
        if row.get('symbol') != key.symbol or row.get('category') != key.market:
            raise ValueError('Missing Bybit candle identity.')
        return row.get('list')

    def _catalog(self, control, single):
        key = self.instrument
        observed = self.server_time(control)
        query = {'category': key.market}
        if single:
            query['symbol'] = key.symbol
        elif key.market == 'option':
            query['baseCoin'] = 'All'
        seen, cursors, result = set(), set(), []
        while True:
            control.check()
            response = self._get('instruments-info', query.copy(), control)
            for row in entries(response.get('list'), 20000):
                item = replace(key, symbol=row['symbol'])
                if item in seen or single and item != key:
                    raise ValueError('Unexpected Bybit instrument.')
                seen.add(item)
                step = row['lotSizeFilter']['basePrecision' if item.market == 'spot' else 'qtyStep']
                result.append(InstrumentMetadata(item, row['baseCoin'], row['quoteCoin'], row['status'].upper(),
                    positive_decimal(row['priceFilter']['tickSize']), positive_decimal(step), observed))
            cursor = response.get('nextPageCursor', '')
            if cursor == '':
                return tuple(result)
            if type(cursor) is not str or cursor in cursors or len(cursors) >= 500 or len(cursor) > 2048:
                raise ValueError('Invalid Bybit instrument cursor.')
            cursors.add(cursor)
            query['cursor'] = cursor

    def discover(self, control=None):
        return self._catalog(control or RequestControl(), False)

    def metadata(self, control=None):
        result, = self._catalog(control or RequestControl(), True)
        return result

    def subscription(self, timeframe):
        self.check_timeframe(timeframe, stream=True)
        topic = f'kline.{timeframe}.{self.instrument.symbol}'
        return 'wss://stream.bybit.com/v5/public/' + self.instrument.market, {'op': 'subscribe', 'args': [topic]}

    def decode(self, payload, timeframe, received_at):
        _, request = self.subscription(timeframe)
        if type(payload) is not dict:
            raise ValueError('Invalid Bybit message.')
        if payload.get('op') in ('subscribe', 'ping') and payload.get('success') is True:
            return ()
        if payload.get('topic') != request['args'][0] or payload.get('type') != 'snapshot':
            raise ValueError('Unexpected Bybit stream.')
        result = []
        for row in entries(payload.get('data')):
            start = stamp(row['start'])
            if (row['interval'] != timeframe or floor_open(start, timeframe) != start
                    or stamp(row['end']) != next_open(start, timeframe) - 1):
                raise ValueError('Unaligned Bybit candle.')
            result.append(CandleObservation(self.instrument, timeframe, start, row['end'], stamp(payload['ts']),
                received_at, row['confirm'], *(number(row[k]) for k in ('open', 'high', 'low', 'close')),
                number(row['volume'], zero=True)))
        return tuple(result)

    def events(self, channel, control=None):
        key = self.instrument
        if channel not in CHANNELS[key.market]:
            raise ValueError('Unsupported Bybit event.')
        params = dict(category=key.market, symbol=key.symbol)
        if channel == 'book':
            row = self._get('orderbook', dict(params, limit=50), control)
            if row.get('s') != key.symbol:
                raise ValueError('Wrong Bybit book.')
            return (dict(book(row, 'b', 'a'), update_id=row['u']),)
        if channel == 'open_interest':
            params['intervalTime'] = '5min'
        if channel != 'options':
            params['limit'] = 50
        name = {'trades': 'recent-trade', 'funding': 'funding/history',
                'open_interest': 'open-interest', 'options': 'tickers'}[channel]
        observed = self.server_time(control) if channel == 'options' else None
        rows = entries(self._get(name, params, control).get('list'), 50)
        if any(r.get('symbol', key.symbol) != key.symbol for r in rows):
            raise ValueError('Wrong Bybit event symbol.')
        if channel == 'trades':
            return tuple(trade(r, 'execId', 'price', 'size', 'side', 'time') for r in reversed(rows))
        if channel == 'funding':
            return tuple(dict(time_ms=stamp(r['fundingRateTimestamp']), rate=signed(r['fundingRate']))
                         for r in reversed(rows))
        if channel == 'open_interest':
            return tuple(dict(time_ms=stamp(r['timestamp']), open_interest=number(r['openInterest'], zero=True))
                         for r in reversed(rows))
        return tuple(dict(time_ms=observed, iv=number(r['markIv'], zero=True),
                          **{k: signed(r[k]) for k in ('delta', 'gamma', 'vega', 'theta')}) for r in rows)

LIVE_MARKETS = ('spot', 'linear', 'inverse')
SAMPLE = {'spot': 'BTCUSDT', 'linear': 'BTCUSDT', 'inverse': 'BTCUSD', 'option': 'SYMBOL'}
