"""Bitget v2 public spot and stablecoin futures."""
from copy import copy
from ._asian import entries, signed, stamp
from .east import (Venue, BASIC, DERIV, candles, connection, depth, interest, premium,
                   percent, print_row, quote, step)

HOST = 'api.bitget.com'
MARKETS = LIVE_MARKETS = ('spot', 'linear')
SAMPLE = dict(spot='BTCUSDT', linear='BTCUSDT')
KINDS = dict(spot=('trade',), linear=('trade', 'mark', 'index'))
CHANNELS = STREAMS = dict(spot=BASIC, linear=DERIV)
_INTERVAL = {'1':'1m', '3':'3m', '5':'5m', '15':'15m', '30':'30m', '60':'1H', '240':'4H',
             '360':'6Hutc', '720':'12Hutc', 'D':'1Dutc', 'W':'1Wutc', 'M':'1Mutc'}
TIMEFRAMES = tuple(_INTERVAL)
_TOPICS = dict(trades='trade', book='books5', funding='ticker', premium='ticker', open_interest='ticker')


class Adapter(Venue):
    exchange, kinds, intervals = 'bitget', KINDS, _INTERVAL

    @property
    def product(self):
        return 'SPOT' if self.spot else 'USDC-FUTURES' if self.symbol.endswith('PERP') else 'USDT-FUTURES'

    def get(self, name, control, **params):
        if not self.spot and not name.startswith('public/'):
            params.setdefault('productType', self.product)
        reply = self.transport('/api/v2/'+name, params, control=control)
        if reply.get('code') != '00000':
            raise ValueError('Bitget public request failed.')
        return reply['data']

    def market(self, path, control, **params):
        return self.get(('spot/' if self.spot else 'mix/')+'market/'+path, control, symbol=self.symbol, **params)

    def server_time(self, control=None):
        return stamp(self.get('public/time', control)['serverTime'])

    def all_rows(self, control, catalog=False):
        if self.spot:
            yield from entries(self.get('spot/public/symbols' if catalog else 'spot/market/tickers', control), 20000)
        else:
            for product in ('USDT-FUTURES', 'USDC-FUTURES'):
                name = 'mix/market/' + ('contracts' if catalog else 'tickers')
                yield from entries(self.get(name, control, productType=product), 20000)

    def catalog(self, control):
        for r in self.all_rows(control, True):
            identity = r['symbol'], r['baseCoin'], r['quoteCoin']
            if self.spot:
                yield (*identity, r['status'], step(r['pricePrecision']), step(r['quantityPrecision']))
            else:
                yield (*identity, r['symbolStatus'], step(r['pricePlace'], r['priceEndStep']), r['sizeMultiplier'])

    def quotes(self, control=None):
        for r in self.all_rows(control):
            yield quote(r['symbol'], r['lastPr'], r['bidPr'], r['askPr'], percent(r['change24h']),
                        r['baseVolume'], r['ts'], funding=r.get('fundingRate'), oi=r.get('holdingAmount'))

    def pages(self, request, **kwargs):
        # Futures reject requests over 90 days. Keep this per request so concurrent
        # downloads on the same adapter never change each other's page size.
        source = copy(self)
        if not self.spot:
            source.limit = {'720':178, 'D':89, 'W':12, 'M':2}.get(request.timeframe, self.limit)
        yield from super(Adapter, source).pages(request, **kwargs)

    def fetch(self, tf, start, end, control):
        kind = self.instrument.price_kind
        path = 'history-' + ('' if kind == 'trade' else kind+'-') + 'candles'
        unit = _INTERVAL[tf]
        if self.spot and not unit.endswith('utc'):
            unit = unit.replace('m', 'min').replace('H', 'h')
        rows = self.market(path, control, granularity=unit, startTime=start, endTime=end, limit=self.limit)
        return candles((row[:6] for row in rows), start, end)

    def convert(self, channel, r):
        if r.get('symbol', r.get('instId', self.symbol)) != self.symbol:
            raise ValueError('Wrong Bitget symbol.')
        if channel == 'trades':
            return print_row(r['ts'], r['tradeId'], r['price'], r['size'], r['side'])
        if channel == 'book':
            return depth(r, r['ts'], r.get('seq'))
        if channel == 'premium':
            return premium(r['ts'], r['markPrice'], r['indexPrice'])
        if channel == 'open_interest':
            return interest(r['ts'], r['holdingAmount'])
        return dict(time_ms=stamp(r['ts']), indicative_rate=signed(r['fundingRate']),
                    next_funding_ms=stamp(r['nextFundingTime']))

    def events(self, channel, control=None):
        if channel not in CHANNELS[self.instrument.market]:
            raise ValueError('Unsupported Bitget event.')
        if channel == 'funding':
            rows = self.market('history-fund-rate', control, pageSize=50)
            return tuple(dict(time_ms=stamp(r['fundingTime']), rate=signed(r['fundingRate']))
                         for r in reversed(entries(rows)))
        if channel == 'book':
            rows = [self.market('orderbook' if self.spot else 'merge-depth', control, limit=50)]
        elif channel == 'trades':
            rows = self.market('fills', control, limit=50)
        else:
            rows = self.market('ticker', control)
        return tuple(self.convert(channel, r) for r in reversed(entries(rows)))

    def arg(self, channel, tf=None):
        name = 'candle'+_INTERVAL[tf] if tf else _TOPICS[channel]
        return dict(instType=self.product, channel=name, instId=self.symbol)

    def subscribe(self, channel, tf=None):
        return 'wss://ws.bitget.com/v2/ws/public', dict(op='subscribe', args=[self.arg(channel, tf)])

    def rows(self, frame, arg):
        if frame.get('arg') != arg:
            raise ValueError('Unexpected Bitget topic.')
        if frame.get('event') == 'subscribe':
            return []
        if frame.get('action') not in ('snapshot', 'update'):
            raise ValueError('Invalid Bitget action.')
        return frame['data']

    def observations(self, payload, timeframe, received_at):
        rows = self.rows(payload, self.arg('candles', timeframe))
        return tuple(self.observation(timeframe, row[:6], payload['ts'], received_at) for row in rows)

    def decode_event(self, channel, frame):
        return tuple(self.convert(channel, r) for r in entries(self.rows(frame, self.arg(channel)), 1000))
