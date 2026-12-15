"""KuCoin Classic spot and contract public feeds."""
import urllib.request
from urllib.parse import urlencode

from packages.contracts.wire import loads
from ._asian import entries, signed, stamp
from .east import (Venue, BASIC, DERIV, MARKETS, candles, connection, depth, interest, premium,
                   percent, print_row, quote)

HOST = dict(spot='api.kucoin.com', linear='api-futures.kucoin.com', inverse='api-futures.kucoin.com')
SAMPLE = dict(spot='BTC-USDT', linear='XBTUSDTM', inverse='XBTUSDM')
LIVE_MARKETS = MARKETS
KINDS = {m:('trade',) for m in MARKETS}
CHANNELS = dict(spot=BASIC, linear=DERIV, inverse=DERIV)
STREAMS = dict(spot=BASIC, linear=BASIC+('premium',), inverse=BASIC+('premium',))
_INTERVAL = {'1':'1min', '3':'3min', '5':'5min', '15':'15min', '30':'30min', '60':'1hour',
             '120':'2hour', '240':'4hour', '360':'6hour', '480':'8hour', '720':'12hour',
             'D':'1day', 'W':'1week'}
TIMEFRAMES = {m:tuple(t for t in _INTERVAL if t not in (('W',) if m=='spot' else ('3','360','480'))) for m in MARKETS}
_TOPICS = dict(trades=('market/match', 'contractMarket/execution'),
               book=('spotMarket/level2Depth5', 'contractMarket/level2Depth5'),
               candles=('market/candles', 'contractMarket/limitCandle'),
               premium=('', 'contract/instrument'))


def endpoint(spot):
    """Acquire one short-lived public token. Only connect to KuCoin."""
    url = 'https://'+HOST['spot' if spot else 'linear']+'/api/v1/bullet-public'
    with urllib.request.urlopen(url, data=b'', timeout=8) as response:
        reply = loads(response.read(65537), max_bytes=65536)
    expected = 'wss://ws-api-'+('spot' if spot else 'futures')+'.kucoin.com'
    if (reply['code'] != '200000' or
            reply['data']['instanceServers'][0]['endpoint'].rstrip('/') != expected):
        raise ValueError('Unexpected KuCoin public endpoint.')
    return expected+'/?'+urlencode({'token':reply['data']['token']})


def bar(r, spot):
    return [int(r[0])*1000, r[1], r[3], r[4], r[2], r[5 if spot else 6]]


class Adapter(Venue):
    exchange, kinds = 'kucoin', KINDS

    @property
    def intervals(self):
        return TIMEFRAMES[self.instrument.market]

    def get(self, name, control, **params):
        reply = self.transport('/api/'+name, params, control=control)
        if reply.get('code') != '200000':
            raise ValueError('KuCoin public request failed.')
        return reply['data']

    def server_time(self, control=None):
        return stamp(self.get('v1/timestamp', control))

    def contracts(self, control):
        rows = entries(self.get('v1/contracts/active', control), 20000)
        return (r for r in rows if r['isInverse'] is (self.instrument.market=='inverse'))

    def catalog(self, control):
        rows = entries(self.get('v2/symbols', control), 20000) if self.spot else self.contracts(control)
        for r in rows:
            identity = r['symbol'], r['baseCurrency'], r['quoteCurrency']
            if self.spot:
                yield (*identity, 'TRADING' if r['enableTrading'] else 'HALTED', r['priceIncrement'], r['baseIncrement'])
            else:
                yield (*identity, r['status'], r['tickSize'], r['lotSize'])

    def quotes(self, control=None):
        if self.spot:
            reply = self.get('v1/market/allTickers', control)
            for r in entries(reply['ticker'], 20000):
                yield quote(r['symbol'], r['last'], r['buy'], r['sell'], percent(r['changeRate']),
                            r['vol'], reply['time'])
        else:
            tickers = {r['symbol']:r for r in entries(self.get('v1/allTickers', control), 20000)}
            for r in self.contracts(control):
                t = tickers.get(r['symbol'])
                if t:
                    yield quote(r['symbol'], t['price'], t['bestBidPrice'], t['bestAskPrice'],
                                percent(r['priceChgPct']), r['volumeOf24h'], t['ts']//1000000,
                                funding=r.get('fundingFeeRate'), oi=r.get('openInterest'))

    def fetch(self, tf, start, end, control):
        if self.spot:
            rows = self.get('v1/market/candles', control, type=_INTERVAL[tf], symbol=self.symbol,
                            startAt=start//1000, endAt=(end-1)//1000)
            return candles((bar(r, True) for r in rows), start, end)
        minutes = int({'D':'1440','W':'10080'}.get(tf, tf))
        rows = self.get('v1/kline/query', control, symbol=self.symbol, granularity=minutes,
                        **{'from':start, 'to':end-1})
        return candles((r[:6] for r in rows), start, end)

    def trade(self, r):
        return print_row(int(r['time' if self.spot else 'ts'])//1000000, r['tradeId'], r['price'], r['size'], r['side'])

    def events(self, channel, control=None):
        if channel not in CHANNELS[self.instrument.market]:
            raise ValueError('Unsupported KuCoin event.')
        if channel == 'trades':
            path = 'v1/market/histories' if self.spot else 'v1/trade/history'
            rows = entries(self.get(path, control, symbol=self.symbol), 200)
            return tuple(sorted(map(self.trade, rows), key=lambda r:r['time_ms']))
        if channel == 'book':
            path = 'v1/market/orderbook/level2_20' if self.spot else 'v1/level2/depth20'
            row = self.get(path, control, symbol=self.symbol)
            if row.get('symbol', self.symbol) != self.symbol:
                raise ValueError('Wrong KuCoin book.')
            return (depth(row, row['time'] if self.spot else row['ts']//1000000, row['sequence']),)
        now = self.server_time(control)
        if channel == 'funding':
            rows = self.get('v1/contract/funding-rates', control, symbol=self.symbol,
                            **{'from':now-7*86400000, 'to':now})
            return tuple(dict(time_ms=stamp(r['timepoint']), rate=signed(str(r['fundingRate'])))
                         for r in reversed(entries(rows, 200)))
        r = self.get('v1/contracts/'+self.symbol, control)
        if r['symbol'] != self.symbol:
            raise ValueError('Wrong KuCoin contract.')
        if channel == 'premium':
            return (premium(now, r['markPrice'], r['indexPrice']),)
        return (interest(now, r['openInterest']),)

    def topic(self, channel, tf=None):
        suffix = '_'+_INTERVAL[tf] if tf else ''
        return '/'+_TOPICS[channel][not self.spot]+':'+self.symbol+suffix

    def subscribe(self, channel, tf=None):
        return endpoint(self.spot), dict(id='1', type='subscribe', topic=self.topic(channel, tf))

    def data(self, frame, topic):
        if frame.get('type') in ('welcome', 'ack', 'pong'):
            return None
        if (frame.get('type') != 'message' or frame['topic'] != topic or
                frame['data'].get('symbol', self.symbol) != self.symbol):
            raise ValueError('Unexpected KuCoin topic.')
        return frame['data']

    def observations(self, payload, timeframe, received_at):
        r = self.data(payload, self.topic('candles', timeframe))
        if r is None:
            return ()
        when = r['time']//1000000 if self.spot else r['time']
        return (self.observation(timeframe, bar(r['candles'], self.spot), when, received_at),)

    def decode_event(self, channel, frame):
        row = self.data(frame, self.topic(channel))
        if row is None:
            return ()
        if channel == 'trades':
            return (self.trade(row),)
        if channel == 'book':
            return (depth(row, row['timestamp'], row.get('sequence')),)
        if frame['subject'] == 'mark.index.price':
            return (premium(row['timestamp'], row['markPrice'], row['indexPrice']),)
        return ()
