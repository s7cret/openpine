"""Upbit Korea quotation API. https://docs.upbit.com/kr/reference/websocket-candle"""
from dataclasses import replace
from datetime import datetime, UTC

from packages.contracts.market import InstrumentMetadata, positive_decimal
from ._asian import entries, book, stamp, number, signed
from .west import Venue, Depth, frames, iso, tape, trade

HOST = 'api.upbit.com'
MARKETS = LIVE_MARKETS = ('spot',)
SAMPLE = {'spot':'KRW-BTC'}
WS = 'wss://api.upbit.com/websocket/v1'
CHANNELS = STREAMS = {'spot':('trades','book')}
KINDS = {'spot':('trade',)}
LIVE_TIMEFRAMES = {'spot':('1','3','5','15','30','60','240')}
TIMEFRAMES = LIVE_TIMEFRAMES['spot'] + ('D','W','M')


def _request(key, topic):
    return WS, [{'ticket':'OpenPine'}, dict(type=topic, codes=[key.symbol])]


def _row(r):
    return [iso(r['candle_date_time_utc']+'Z'), *(str(r[k]) for k in
            ('opening_price','high_price','low_price','trade_price','candle_acc_trade_volume'))]


def _trade(r, t):
    return trade(t, r['sequential_id'], {'ASK':'sell','BID':'buy'}[r['ask_bid']], r['trade_price'], r['trade_volume'])


def _depth(r):
    units = entries(r['orderbook_units'], 50)
    return {side+'s':[[str(u[side+'_price']),str(u[side+'_size'])] for u in units] for side in ('bid','ask')}


class Adapter(Venue):
    exchange, kinds, limit = 'upbit', KINDS, 200
    live, frames = LIVE_TIMEFRAMES, {'spot':TIMEFRAMES}

    def _get(self, name, control, **params):
        return entries(self.transport('/v1/'+name, params, control=control), 5000)

    def server_time(self, control=None):
        # No clock endpoint. Use the liquid benchmark ticker observation as a conservative watermark.
        row, = self._get('ticker', control, markets='KRW-BTC')
        if row['market'] != 'KRW-BTC':
            raise ValueError('Wrong Upbit benchmark.')
        return stamp(row['timestamp'])

    def _metadata(self, symbols, control):
        observed = self.server_time(control)
        for i in range(0,len(symbols),80):
            batch = symbols[i:i+80]
            rows = self._get('orderbook/instruments', control, markets=','.join(batch))
            if sorted(r['market'] for r in rows)!=sorted(batch):
                raise ValueError('Incomplete Upbit tick schedule.')
            for row in rows:
                quote, base = row['market'].split('-')
                if quote != row['quote_currency']:
                    raise ValueError('Unexpected Upbit quote currency.')
                # Upbit spot order volume precision is eight decimal places.
                yield InstrumentMetadata(replace(self.instrument, symbol=row['market']), base, quote, 'TRADING',
                    positive_decimal(row['tick_size']), '0.00000001', observed)

    def metadata(self, control=None):
        result, = self._metadata([self.instrument.symbol],control)
        return result

    def discover(self, control=None):
        return tuple(self._metadata([r['market'] for r in self._get('market/all',control)],control))

    def quotes(self, control=None):
        symbols = [r['market'] for r in self._get('market/all',control)]
        for i in range(0,len(symbols),60):
            batch = symbols[i:i+60]
            rows = self._get('ticker',control,markets=','.join(batch))
            if sorted(r['market'] for r in rows)!=sorted(batch):
                raise ValueError('Incomplete Upbit ticker response.')
            for row in rows:
                yield dict(symbol=row['market'], time_ms=stamp(row['timestamp']), last=number(str(row['trade_price'])),
                       volume=number(str(row['acc_trade_volume_24h']),zero=True),
                       change_pct=100*signed(str(row['signed_change_rate'])))

    def fetch(self, tf, start, end, control):
        unit = {'D':'days','W':'weeks','M':'months'}.get(tf,'minutes/'+tf)
        rows = self._get('candles/'+unit,control,market=self.instrument.symbol,
                         to=datetime.fromtimestamp(end/1000, UTC).isoformat(), count=self.limit)
        if any(r['market']!=self.instrument.symbol or tf.isdigit() and r['unit']!=int(tf) for r in rows):
            raise ValueError('Wrong Upbit candles.')
        return [bar for bar in map(_row,rows) if bar[0]>=start]

    def events(self, channel, control=None):
        symbol = self.instrument.symbol
        if channel=='trades':
            rows = self._get('trades/ticks',control,market=symbol,count=100)
        elif channel=='book':
            rows = self._get('orderbook',control,markets=symbol)
        else:
            raise ValueError('Unsupported Upbit channel.')
        if any(r['market']!=symbol for r in rows):
            raise ValueError('Wrong Upbit market.')
        if channel=='trades':
            return tuple(_trade(r,r['timestamp']) for r in reversed(rows))
        row, = rows
        return (book(dict(_depth(row),ts=row['timestamp']),'bids','asks'),)

    def subscription(self, timeframe):
        self.check_timeframe(timeframe, stream=True)
        return _request(self.instrument,'candle.'+timeframe+'m')

    def decode(self, payload, timeframe, received_at):
        if payload['code']!=self.instrument.symbol or payload['type']!='candle.'+timeframe+'m':
            raise ValueError('Wrong Upbit stream.')
        return self.observe(timeframe,_row(payload),payload['timestamp'],received_at)


def connection(key, channel, stop, resume, connector):
    from .registry import adapter
    topic = {'trades':'trade','book':'orderbook'}[channel]
    depth = Depth()
    for r, repair in frames(adapter(key), channel, stop, resume, connector, *_request(key,topic)):
        if repair:
            yield repair
        elif r['code']!=key.symbol or r['type']!=topic:
            raise ValueError('Wrong Upbit stream.')
        elif channel=='trades':
            yield tape(_trade(r,r['trade_timestamp']))
        else:
            data = _depth(r)
            yield depth.update(((i,p,q) for i,k in enumerate(('bids','asks')) for p,q in data[k]),
                               r['timestamp'], True)
