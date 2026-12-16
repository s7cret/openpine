"""Gate API v4 spot and perpetual contracts."""
import time
from decimal import Decimal
from ._asian import entries, signed, stamp
from .east import (Venue, BASIC, DERIV, MARKETS, candles, connection, depth, interest, premium,
                   print_row, quote, step)
from .timeframes import INTERVALS

HOST = 'api.gateio.ws'
UNVERIFIED = dict(spot=('full_catalog','full_quotes'),linear=('full_quotes',))
LIVE_MARKETS = MARKETS
SAMPLE = dict(spot='BTC_USDT', linear='BTC_USDT', inverse='BTC_USD')
KINDS = {m: ('trade',) if m == 'spot' else ('trade', 'mark', 'index') for m in MARKETS}
STREAMS = dict(spot=BASIC, linear=DERIV, inverse=DERIV)
CHANNELS = {m: STREAMS[m]+(('liquidations',) if m!='spot' else ()) for m in MARKETS}
TIMEFRAMES = ('1', '5', '15', '30', '60', '240', 'D')
_TOPICS = dict(trades='trades', book='order_book', candles='candlesticks', funding='tickers',
               open_interest='tickers', premium='tickers')


def bar(r):
    return [int(r['t'])*1000, r['o'], r['h'], r['l'], r['c'], r['v']]


class Adapter(Venue):
    exchange, kinds, intervals = 'gate', KINDS, TIMEFRAMES

    @property
    def settle(self):
        return 'btc' if self.instrument.market == 'inverse' else 'usdt'

    def get(self, name, control, **params):
        prefix = 'spot/' if self.spot else 'futures/'+self.settle+'/'
        return self.transport('/api/v4/'+prefix+name, params, control=control)

    def server_time(self, control=None):
        return stamp(self.transport('/api/v4/spot/time', {}, control=control)['server_time'])

    def single(self, control):
        path = 'currency_pairs/' if self.spot else 'contracts/'
        return self.instruments([self.get(path+self.symbol, control)])

    def catalog(self, control):
        if self.spot:
            yield from self.instruments(self.get('currency_pairs', control))
            return
        yield from self.instruments(list(self.contract_rows(control)))

    def contract_rows(self,control):
        seen=set()
        for offset in range(0, 20000, 12):
            rows = self.get('contracts', control, limit=12, offset=offset)
            for row in entries(rows,12):
                if row['name'] in seen:raise ValueError('Duplicate Gate contract page.')
                seen.add(row['name'])
                yield row
            if len(rows) < 12:
                return
        raise ValueError('Gate contract catalog exceeds limit.')

    def instruments(self, rows):
        for r in entries(rows, 20000):
            if self.spot:
                yield (r['id'], r['base'], r['quote'], r['trade_status'], step(r['precision']),
                       step(r['amount_precision']))
            else:
                base, currency = r['name'].rsplit('_', 1)
                yield (r['name'], base, currency, 'DELISTING' if r['in_delisting'] else 'TRADING',
                       r['order_price_round'], r['order_size_min'])

    def quotes(self, control=None):
        return self.tickers(self.get('tickers', control))

    def sample_quotes(self, control=None):
        # Without the bulk 24h ticker, contract pages still provide last, funding
        # and position sizes. The missing 24h fields keep this result PARTIAL.
        if self.instrument.market=='linear' and control and control.deadline-control.clock()>=120:
            for row in self.contract_rows(control):
                yield quote(row['name'],row['last_price'],funding=row.get('funding_rate'),oi=row.get('position_size'))
            return
        codes = ('BTC_USD',) if self.instrument.market=='inverse' else ('BTC_USDT','ETH_USDT','SOL_USDT')
        for symbol in codes:
            params = dict(currency_pair=symbol) if self.spot else dict(contract=symbol)
            yield from self.tickers(self.get('tickers', control, **params))

    def tickers(self, rows):
        for r in entries(rows, 20000):
            yield quote(r['currency_pair' if self.spot else 'contract'], r['last'], r.get('highest_bid'),
                        r.get('lowest_ask'), r['change_percentage'], r['base_volume' if self.spot else 'volume_24h'],
                        r.get('cur_time'), funding=r.get('funding_rate'), oi=r.get('total_size'))

    def fetch(self, tf, start, end, control):
        params = {'from':start//1000, 'to':(end-1)//1000, 'interval':INTERVALS[tf]}
        if self.spot:
            rows = self.get('candlesticks', control, currency_pair=self.symbol, **params)
            return candles(([int(r[0])*1000, r[5], r[3], r[4], r[2], r[6]] for r in rows if r[7]=='true'),
                           start, end)
        prefix = {'trade':'', 'mark':'mark_', 'index':'index_'}[self.instrument.price_kind]
        rows = self.get('candlesticks', control, contract=prefix+self.symbol, **params)
        return candles(map(bar, rows), start, end)

    def convert(self, channel, r, when=None):
        if r.get('contract', r.get('currency_pair', r.get('s', self.symbol))) != self.symbol:
            raise ValueError('Wrong Gate instrument.')
        if channel == 'trades':
            ts = Decimal(str(r['create_time_ms']))
            if not self.spot and ts < 10**11:
                ts *= 1000
            if self.spot:
                return print_row(int(ts), r['id'], r['price'], r['amount'], r['side'])
            size = Decimal(str(r['size']))
            return print_row(int(ts), r['id'], r['price'], abs(size), 'buy' if size > 0 else 'sell')
        if channel == 'book':
            levels = r if self.spot else {k:[[p['p'], p['s']] for p in r[k]] for k in ('bids','asks')}
            if when is None:
                when = r['current'] if self.spot else int(Decimal(str(r['current']))*1000)
            return depth(levels, when, r.get('id', r.get('lastUpdateId')))
        when = stamp(when if when is not None else r['cur_time'])
        if channel == 'premium':
            return premium(when, r['mark_price'], r['index_price'])
        if channel == 'open_interest':
            return interest(when, r['total_size'])
        return dict(time_ms=when, indicative_rate=signed(r['funding_rate']),
                    next_funding_ms=stamp(r['funding_next_apply']*1000))

    def events(self, channel, control=None):
        if channel not in CHANNELS[self.instrument.market]:
            raise ValueError('Unsupported Gate event.')
        params = dict(currency_pair=self.symbol) if self.spot else dict(contract=self.symbol)
        if channel == 'liquidations':
            rows = self.get('liq_orders', control, limit=50, **params)
            result = []
            for r in reversed(entries(rows)):
                if r['contract'] != self.symbol:
                    raise ValueError('Wrong liquidation contract.')
                size = signed(str(r['order_size']))
                if size:
                    result.append(dict(kind='liquidation', time_ms=stamp(r['time']*1000),
                                       price=signed(r['order_price']), price_kind='order',
                                       side='buy' if size > 0 else 'sell', quantity=abs(size)))
            return tuple(result)
        if channel == 'funding':
            rows = self.get('funding_rate', control, limit=50, **params)
            return tuple(dict(time_ms=stamp(r['t']*1000), rate=signed(r['r'])) for r in reversed(entries(rows)))
        if channel == 'book':
            rows = [self.get('order_book', control, limit=50, with_id='true', **params)]
        elif channel == 'trades':
            rows = self.get('trades', control, limit=50, **params)
        else:
            rows = self.get('tickers', control, **params)
        return tuple(self.convert(channel, r) for r in reversed(entries(rows)))

    def subscribe(self, channel, tf=None):
        url = 'wss://api.gateio.ws/ws/v4/' if self.spot else 'wss://fx-ws.gateio.ws/v4/ws/'+self.settle
        name = ('spot.' if self.spot else 'futures.') + _TOPICS[channel]
        payload = [INTERVALS[tf], self.symbol] if tf else [self.symbol]
        if channel == 'book':
            payload.extend(['5', '1000ms' if self.spot else '0'])
        return url, dict(time=int(time.time()), channel=name, event='subscribe', payload=payload)

    def rows(self, channel, frame, tf=None):
        _, req = self.subscribe(channel, tf)
        if frame.get('channel') != req['channel'] or frame.get('error'):
            raise ValueError('Unexpected Gate topic.')
        result = frame['result']
        if frame['event']=='subscribe' and result['status']=='success':
            return []
        if frame['event'] != ('all' if channel=='book' and not self.spot else 'update'):
            raise ValueError('Invalid Gate event.')
        return entries(result if type(result) is list else [result], 1000)

    def observations(self, payload, timeframe, received_at):
        result = []
        for r in self.rows('candles', payload, timeframe):
            if r['n'] != INTERVALS[timeframe]+'_'+self.symbol:
                raise ValueError('Wrong Gate candle.')
            row = bar(r)
            if self.spot:
                row[-1] = r['a']
            result.append(self.observation(timeframe, row, payload['time_ms'], received_at, r.get('w', False)))
        return tuple(result)

    def decode_event(self, channel, frame):
        return tuple(self.convert(channel, r, frame['time_ms']) for r in self.rows(channel, frame))
