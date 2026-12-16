"""OKX V5 public data. Use UTC bars, never the default UTC+8 calendar."""

from dataclasses import replace

from packages.contracts.market import CandleObservation, InstrumentMetadata, positive_decimal
from ._asian import TIMEFRAMES, Windowed, book, entries, number, signed, stamp, trade
from .timeframes import INTERVALS, floor_open, next_open

HOST = 'www.okx.com'
MARKETS = ('spot', 'swap', 'futures', 'option')
KINDS = {'spot': ('trade',), 'option': ('trade', 'mark'),
         'swap': ('trade', 'mark', 'index'), 'futures': ('trade', 'mark', 'index')}
CHANNELS = {market: ('trades', 'book') for market in MARKETS}
CHANNELS['swap'] += ('funding', 'open_interest')
CHANNELS['futures'] += ('open_interest',)
CHANNELS['option'] += ('open_interest', 'options')
_BARS = {**INTERVALS, '60': '1H', '120': '2H', '240': '4H', '360': '6Hutc',
         '720': '12Hutc', 'D': '1Dutc', 'W': '1Wutc', 'M': '1Mutc'}
_CANDLES = {'trade': 'candles', 'mark': 'mark-price-candles', 'index': 'index-candles'}


class Adapter(Windowed):
    exchange, kinds, limit = 'okx', KINDS, 100
    widths = {'trade': 9, 'mark': 6, 'index': 6}

    def _get(self, name, params, control):
        response = self.transport('/api/v5/' + name, params, control=control)
        if type(response) is not dict or response.get('code') != '0' or type(response.get('data')) is not list:
            raise ValueError('Invalid or unsuccessful OKX response.')
        return response['data']

    def server_time(self, control=None):
        row, = entries(self._get('public/time', {}, control))
        return stamp(row.get('ts'))

    def _underlying(self):
        parts = self.instrument.symbol.split('-')
        if len(parts) < 3:
            raise ValueError('Expected native OKX derivative identifier.')
        return '-'.join(parts[:2])

    def fetch(self, tf, start, end, control):
        key = self.instrument
        symbol = self._underlying().split('_', 1)[0] if key.price_kind == 'index' else key.symbol
        params = dict(instId=symbol, bar=_BARS[tf], after=end, limit=self.limit)
        if start:
            params['before'] = start - 1
        return self._get('market/history-' + _CANDLES[key.price_kind], params, control)

    def _catalog(self, control, single):
        key = self.instrument
        observed = self.server_time(control)
        query = {'instType': key.market.upper()}
        if single:
            query['instId'] = key.symbol
        families = [None]
        if key.market == 'option':
            if single:
                families = [self._underlying()]
            else:
                families, = self._get('public/underlying', query.copy(), control)
                if (type(families) is not list or len(families) > 500
                        or any(type(x) is not str or len(x) > 64 for x in families)):
                    raise ValueError('Invalid OKX option families.')
        seen, result = set(), []
        for family in families:
            if family:
                query['instFamily' if single else 'uly'] = family
            for row in entries(self._get('public/instruments', query.copy(), control), 20000):
                item = replace(key, symbol=row['instId'])
                if (row['instType'] != query['instType'] or item in seen or single and item != key
                        or family and row['instFamily' if single else 'uly'] != family):
                    raise ValueError('Unexpected OKX instrument.')
                seen.add(item)
                if item.market == 'spot':
                    # OKX lists some future SPOT launches before publishing any
                    # asset or trading rules. Do not invent a tick/lot step.
                    if (not single and row['state']=='preopen'
                            and all(row.get(k)=='' for k in ('baseCcy','quoteCcy','tickSz','lotSz'))
                            and stamp(row['listTime'])>observed):
                        continue
                    base, quote = row['baseCcy'], row['quoteCcy']
                else:
                    base, quote = row['uly'].split('-')
                result.append(InstrumentMetadata(item, base, quote, row['state'].upper(),
                    positive_decimal(row['tickSz']), positive_decimal(row['lotSz']), observed))
        return tuple(result)

    def discover(self, control=None):
        return self._catalog(control, False)

    def metadata(self, control=None):
        result, = self._catalog(control, True)
        return result

    def subscription(self, timeframe):
        self.check_timeframe(timeframe, stream=True)
        if self.instrument.market == 'option':
            raise ValueError('No option stream configured.')
        args = [{'channel': 'candle' + _BARS[timeframe], 'instId': self.instrument.symbol}]
        return 'wss://ws.okx.com/ws/v5/business', {'op': 'subscribe', 'args': args}

    def decode(self, payload, timeframe, received_at):
        _, request = self.subscription(timeframe)
        if type(payload) is not dict or payload.get('arg') != request['args'][0]:
            raise ValueError('Unexpected OKX stream.')
        if payload.get('event') == 'subscribe':
            return ()
        if type(payload.get('data')) is not list or len(payload['data']) > 100:
            raise ValueError('Invalid OKX message.')
        result = []
        for row in reversed(payload['data']):
            if type(row) is not list or len(row) != 9 or row[8] not in ('0', '1'):
                raise ValueError('Invalid OKX candle.')
            start = stamp(row[0])
            if floor_open(start, timeframe) != start:
                raise ValueError('Unaligned OKX candle.')
            # The OKX channel carries the opening time but no push timestamp.
            # Receipt time is the earliest observable event time for this consumer.
            result.append(CandleObservation(self.instrument, timeframe, start, next_open(start, timeframe) - 1,
                received_at, received_at, row[8] == '1', *map(number, row[1:5]), number(row[5], zero=True)))
        return tuple(result)

    def events(self, channel, control=None):
        key = self.instrument
        if channel not in CHANNELS[key.market]:
            raise ValueError('Unsupported OKX event.')
        params = {'instId': key.symbol}
        if channel == 'options':
            rows = entries(self._get('public/opt-summary', {'instFamily': self._underlying()}, control), 20000)
            row, = (r for r in rows if r['instId'] == key.symbol)
            return (dict(time_ms=stamp(row['ts']), iv=number(row['markVol'], zero=True),
                         **{k: signed(row[k + 'BS']) for k in ('delta', 'gamma', 'vega', 'theta')}),)
        if channel == 'book':
            row, = entries(self._get('market/books', dict(params, sz=50), control))
            return (dict(book(row, 'bids', 'asks'), update_id=row['seqId']),)
        if channel == 'open_interest':
            params['instType'] = key.market.upper()
        else:
            params['limit'] = 50
        name = {'trades': 'market/trades', 'open_interest': 'public/open-interest',
                'funding': 'public/funding-rate-history'}[channel]
        rows = entries(self._get(name, params, control), 50)
        if any(r.get('instId') != key.symbol for r in rows):
            raise ValueError('Wrong OKX event symbol.')
        if channel == 'trades':
            return tuple(trade(r, 'tradeId', 'px', 'sz', 'side', 'ts') for r in reversed(rows))
        if channel == 'funding':
            return tuple(dict(time_ms=stamp(r['fundingTime']), rate=signed(r['fundingRate']))
                         for r in reversed(rows))
        return tuple(dict(time_ms=stamp(r['ts']), open_interest=number(r['oi'], zero=True)) for r in rows)

LIVE_MARKETS = ('spot', 'swap', 'futures')
SAMPLE = {'spot': 'BTC-USDT', 'swap': 'BTC-USDT-SWAP', 'futures': 'SYMBOL', 'option': 'SYMBOL'}
