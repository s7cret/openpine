"""HTX public spot and swaps. Range requests use WS where REST only returns the latest bars."""
import time

from ._asian import entries, signed, stamp, number
from .east import (Venue, BASIC, DERIV, MARKETS, Socket, candles, connection, depth, interest, premium,
                   print_row, quote, step)

HOST = dict(spot='api.htx.com', linear='api.hbdm.com', inverse='api.hbdm.com')
SAMPLE = dict(spot='BTCUSDT', linear='BTC-USDT', inverse='BTC-USD')
LIVE_MARKETS = MARKETS
KINDS = {m: ('trade',) if m == 'spot' else ('trade', 'mark', 'index') for m in MARKETS}
CHANNELS = {m:BASIC if m=='spot' else DERIV+('liquidations',) for m in MARKETS}
STREAMS = {m:BASIC for m in MARKETS}
_INTERVAL = {'1':'1min', '5':'5min', '15':'15min', '30':'30min', '60':'60min', '240':'4hour'}
TIMEFRAMES = tuple(_INTERVAL)
_WS = dict(spot='wss://api.htx.com/ws', linear='wss://api.hbdm.com/linear-swap-ws',
           inverse='wss://api.hbdm.com/swap-ws')


class Adapter(Venue):
    exchange, kinds, intervals = 'htx', KINDS, _INTERVAL

    @property
    def code(self):
        return self.symbol.lower() if self.spot else self.symbol

    @property
    def swap(self):
        return '/linear-swap' if self.instrument.market == 'linear' else '/swap'

    def get(self, name, control, **params):
        reply = self.transport(name, params, control=control)
        if reply.get('status') != 'ok' and reply.get('code') != 200:
            raise ValueError('HTX public request failed.')
        return reply

    def market(self, path, control, **params):
        if self.spot:
            return self.get('/market/'+path, control, symbol=self.code, **params)
        return self.get(self.swap+'-ex/market/'+path, control, contract_code=self.code, **params)

    def server_time(self, control=None):
        if self.spot:
            return stamp(self.get('/v1/common/timestamp', control)['data'])
        return stamp(self.get('/api/v1/timestamp', control)['ts'])

    def catalog(self, control):
        if self.spot:
            for r in entries(self.get('/v1/common/symbols', control)['data'], 20000):
                yield (r['symbol'].upper(), r['base-currency'], r['quote-currency'], r['state'],
                       step(r['price-precision']), step(r['amount-precision']))
        else:
            for r in entries(self.get(self.swap+'-api/v1/swap_contract_info', control)['data'], 20000):
                if r.get('contract_type', 'swap') == 'swap':
                    yield (r['contract_code'], r['symbol'], r['contract_code'].split('-')[1],
                           'TRADING' if r['contract_status']==1 else 'STATUS_'+str(r['contract_status']),
                           r['price_tick'], '1')

    def quotes(self, control=None):
        # Batch tickers can retain expired contracts even after catalog removal.
        listed = None if self.spot else {r[0] for r in self.catalog(control)}
        reply = self.get('/market/tickers' if self.spot else self.swap+'-ex/market/detail/batch_merged', control)
        for r in entries(reply['data' if self.spot else 'ticks'], 20000):
            if listed is not None and r['contract_code'] not in listed:
                continue
            opening = float(r['open'] or 0)
            change = 100*(float(r['close'])/opening-1) if opening and r['close'] else None
            if self.spot:
                yield quote(r['symbol'].upper(), r['close'], r.get('bid'), r.get('ask'), change, r['amount'], reply['ts'])
            else:
                yield quote(r['contract_code'], r['close'], (r.get('bid') or [None])[0],
                            (r.get('ask') or [None])[0], change, r['vol'], r['ts'])

    def bar(self, r):
        return [r['id']*1000, r['open'], r['high'], r['low'], r['close'], r['amount' if self.spot else 'vol']]

    def range_request(self, topic, params, control):
        url = _WS['spot'] if self.spot else 'wss://api.hbdm.com/ws_index'
        sock = Socket('htx', url, dict(req=topic, id='range', **params))
        try:
            deadline = time.monotonic()+12
            while time.monotonic() < deadline:
                control.check()
                frame = sock.recv()
                if frame is None:
                    continue
                if frame.get('rep') != topic or frame.get('status') != 'ok' or frame['id'] != 'range':
                    raise ValueError('Unexpected HTX history response.')
                return frame['data']
            raise TimeoutError('No HTX range response.')
        finally:
            sock.close()

    def fetch(self, tf, start, end, control):
        kind = self.instrument.price_kind
        params = {'from':start//1000, 'to':(end-1)//1000}
        if self.spot or kind != 'trade':
            name = {'trade':'kline', 'mark':'mark_price', 'index':'index'}[kind]
            topic = 'market.'+self.code+'.'+name+'.'+_INTERVAL[tf]
            rows = self.range_request(topic, params, control)
        else:
            rows = self.market('history/kline', control, period=_INTERVAL[tf], **params)['data']
        return candles(map(self.bar, entries(rows, self.limit+1)), start, end)

    def trades(self, rows):
        result = []
        for r in entries(rows, 2000):
            if r.get('contract_code', self.code) != self.code:
                raise ValueError('Wrong HTX trade.')
            result.append(print_row(r['ts'], r['id'], r['price'], r['amount'], r['direction']))
        return result

    def latest(self, control):
        name = 'linear_swap' if self.instrument.market == 'linear' else 'swap'
        base = '/index/market/history/'
        mark = self.get(base+name+'_mark_price_kline', control, contract_code=self.code, period='1min', size=2)
        index = self.get(base+'index', control, symbol=self.code, period='1min', size=2)
        prices = {r['id']:r['close'] for r in index['data']}
        for r in reversed(mark['data']):
            if r['id'] in prices:
                return premium(min(mark['ts'], index['ts']), r['close'], prices[r['id']])
        raise ValueError('No matching HTX price window.')

    def events(self, channel, control=None):
        if channel not in CHANNELS[self.instrument.market]:
            raise ValueError('Unsupported HTX event.')
        if channel == 'trades':
            rows = entries(self.market('history/trade', control, size=30)['data'])
            return tuple(t for r in reversed(rows) for t in self.trades(r['data']))
        if channel == 'book':
            row = self.market('depth', control, type='step0')
            return (depth(row['tick'], row['ts'], row['tick'].get('version')),)
        if channel == 'premium':
            return (self.latest(control),)
        if channel == 'open_interest':
            reply = self.get(self.swap+'-api/v1/swap_open_interest', control, contract_code=self.code)
            r, = reply['data']
            return (interest(reply['ts'], r['volume']),)
        if channel == 'liquidations':
            rows = self.get(self.swap+'-api/v3/swap_liquidation_orders', control, contract=self.code, trade_type=0)
            return tuple(dict(kind='liquidation', time_ms=stamp(r['created_at']), price=number(str(r['price'])),
                              side=r['direction'], quantity=number(str(r['volume'])), price_kind='order')
                         for r in entries(rows['data'], 1000) if r['contract_code']==self.code)
        reply = self.get(self.swap+'-api/v1/swap_historical_funding_rate', control, contract_code=self.code, page_size=50)
        return tuple(dict(time_ms=stamp(r['funding_time']), rate=signed(r['funding_rate']))
                     for r in reversed(entries(reply['data']['data'])))

    def subscribe(self, channel, tf=None):
        suffix = 'kline.'+_INTERVAL[tf] if tf else {'book':'depth.step0', 'trades':'trade.detail'}[channel]
        return _WS[self.instrument.market], dict(sub='market.'+self.code+'.'+suffix, id='1')

    def tick(self, frame, channel, tf=None):
        topic = self.subscribe(channel, tf)[1]['sub']
        if frame.get('status')=='ok' and frame.get('subbed')==topic:
            return None
        if frame.get('ch') != topic:
            raise ValueError('Unexpected HTX topic.')
        return frame['tick']

    def observations(self, payload, timeframe, received_at):
        tick = self.tick(payload, 'candles', timeframe)
        return () if tick is None else (self.observation(timeframe, self.bar(tick), payload['ts'], received_at),)

    def decode_event(self, channel, frame):
        tick = self.tick(frame, channel)
        if tick is None:
            return ()
        if channel == 'trades':
            return self.trades(tick['data'])
        return (depth(tick, frame['ts'], tick.get('version')), )
