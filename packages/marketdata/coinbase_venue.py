"""Coinbase Advanced Trade public market data.
https://docs.cdp.coinbase.com/coinbase-app/advanced-trade-apis/websocket/websocket-channels
"""
from dataclasses import replace

from packages.contracts.market import InstrumentMetadata, positive_decimal, symbol_text, asset_text
from ._asian import entries, book, number, stamp, signed
from .west import Venue, Depth, frames, iso, tape, trade

HOST = 'api.coinbase.com'
MARKETS = ('spot','perpetual','futures')
SAMPLE = dict(spot='BTC-USD', perpetual='BTC-PERP-INTX', futures='BIP-20DEC30-CDE')
KINDS = {m:('trade',) for m in MARKETS}
CHANNELS = dict(spot=('trades','book'), perpetual=('trades','book','funding','open_interest'),
                futures=('trades','book','open_interest','expiry'))
UNVERIFIED = dict(spot=('ws_book',), perpetual=('book','ws_book','live_candles'))
STREAMS = {m:('trades','book') for m in MARKETS}
LIVE_MARKETS = MARKETS
LIVE_TIMEFRAMES = {m:('5',) for m in MARKETS}
GRANULARITY = dict(zip(('1','5','15','30','60','120','240','360','D'),
    ('ONE_MINUTE','FIVE_MINUTE','FIFTEEN_MINUTE','THIRTY_MINUTE','ONE_HOUR','TWO_HOUR',
     'FOUR_HOUR','SIX_HOUR','ONE_DAY'),strict=True))
TIMEFRAMES = tuple(GRANULARITY)
PREFIX = '/api/v3/brokerage/market/'


def _market(row):
    if row['product_type']=='SPOT':
        return 'spot'
    if row['product_type']=='FUTURE':
        return {'EXPIRING':'futures','PERPETUAL':'perpetual'}.get(row['future_product_details']['contract_expiry_type'])


def _request(key, topic):
    _check_product(key)
    return 'wss://advanced-trade-ws.coinbase.com', dict(type='subscribe',channel=topic,product_ids=[key.symbol])


def _check_product(key):
    # Candle and book payloads need not contain a product type.
    market = {'INTX':'perpetual','CDE':'futures'}.get(key.symbol.rsplit('-',1)[-1],'spot')
    if market!=key.market:
        raise ValueError('Wrong Coinbase product namespace.')


def _candle(row):
    return [stamp(row['start'])*1000, *(row[k] for k in ('open','high','low','close','volume'))]


def _trade(row, key):
    if row['product_id']!=key.symbol:
        raise ValueError('Wrong Coinbase trade.')
    # Coinbase reports the maker side. The tape uses aggressor side.
    return trade(iso(row['time']),row['trade_id'],{'BUY':'sell','SELL':'buy'}[row['side']],row['price'],row['size'])


class Adapter(Venue):
    exchange, kinds, limit = 'coinbase', KINDS, 349
    live, frames = LIVE_TIMEFRAMES, {m:TIMEFRAMES for m in MARKETS}
    sequence = -1

    def server_time(self,control=None):
        return stamp(self.transport('/api/v3/brokerage/time',{},control=control)['epochMillis'])

    def _single(self,control):
        row = self.transport(PREFIX+'products/'+self.instrument.symbol,{},control=control)
        if row['product_id']!=self.instrument.symbol or _market(row)!=self.instrument.market:
            raise ValueError('Mismatched Coinbase product.')
        return row

    def _products(self,control):
        # Default volume ranking moves products across boundaries while paging.
        params = dict(product_type='SPOT' if self.instrument.market=='spot' else 'FUTURE',
                      products_sort_order='PRODUCTS_SORT_ORDER_LIST_TIME_DESCENDING', limit=80)
        if self.instrument.market!='spot':
            params['limit'] = 40
            params['contract_expiry_type'] = 'PERPETUAL' if self.instrument.market=='perpetual' else 'EXPIRING'
        seen, cursors = {}, set()
        for _ in range(500):
            data = self.transport(PREFIX+'products',params,control=control)
            for row in entries(data['products'],100):
                symbol = row['product_id']
                details = row.get('future_product_details') or {}
                identity = (_market(row),row.get('base_currency_id'),row.get('quote_currency_id'),
                            row.get('product_venue'),details.get('contract_root_unit'),details.get('contract_expiry'))
                if symbol in seen:
                    if seen[symbol]!=identity:
                        raise ValueError('Conflicting Coinbase product identity.')
                    continue
                seen[symbol] = identity
                if symbol_text(symbol) and _market(row)==self.instrument.market:
                    yield row
            page = data['pagination']
            if page['has_next'] is False:
                return
            if not page['next_cursor'] or not data['products'] or page['next_cursor'] in cursors:
                raise ValueError('Invalid Coinbase cursor.')
            cursors.add(page['next_cursor'])
            params = dict(params,cursor=page['next_cursor'])
        raise ValueError('Excessive Coinbase pagination.')

    def _meta(self,r,t):
        base = r['base_currency_id'] or r['future_product_details']['contract_root_unit']
        if not asset_text(base):
            base = r['product_id'].split('-')[0]
        active = not (r['is_disabled'] or r['trading_disabled'] or r['cancel_only'])
        return InstrumentMetadata(replace(self.instrument,symbol=r['product_id']),base,r['quote_currency_id'],
            'TRADING' if active else 'UNAVAILABLE',positive_decimal(r['price_increment']),
            positive_decimal(r['base_increment']),t)

    def metadata(self,control=None):
        return self._meta(self._single(control),self.server_time(control))

    def discover(self,control=None):
        t = self.server_time(control)
        return tuple(self._meta(row,t) for row in self._products(control))

    def quotes(self,control=None):
        for r in self._products(control):
            if not r['price'] or not number(r['price'],zero=True):
                continue
            row = dict(symbol=r['product_id'],last=number(r['price']))
            details = r.get('future_product_details') or {}
            if details.get('open_interest'):
                row['open_interest'] = number(details['open_interest'],zero=True)
            if details.get('funding_rate'):
                row['funding'] = signed(details['funding_rate'])
            for name,field in [('bid','best_bid_price'),('ask','best_ask_price'),('volume','volume_24h'),
                               ('change_pct','price_percentage_change_24h')]:
                if r.get(field):
                    value = signed(r[field])
                    if name not in ('bid','ask') or value>0:
                        row[name] = value
            yield row

    def fetch(self,tf,start,end,control):
        _check_product(self.instrument)
        rows = self.transport(PREFIX+'products/'+self.instrument.symbol+'/candles',
            dict(start=start//1000,end=(end-1)//1000,granularity=GRANULARITY[tf],limit=350),control=control)
        return [bar for bar in map(_candle,entries(rows['candles'],350)) if start<=bar[0]<end]

    def events(self,channel,control=None):
        _check_product(self.instrument)
        if channel not in CHANNELS[self.instrument.market]:
            raise ValueError('Unsupported Coinbase channel.')
        s = self.instrument.symbol
        if channel=='trades':
            rows = self.transport(PREFIX+'products/'+s+'/ticker',dict(limit=100),control=control)
            return tuple(_trade(r,self.instrument) for r in reversed(entries(rows['trades'])))
        if channel=='book':
            row = self.transport(PREFIX+'product_book',dict(product_id=s,limit=50),control=control)['pricebook']
            if row['product_id']!=s:
                raise ValueError('Wrong Coinbase depth.')
            data = {k:[[v['price'],v['size']] for v in entries(row[k],50)] for k in ('bids','asks')}
            return (book(dict(data,ts=iso(row['time'])),'bids','asks'),)
        info = self._single(control)['future_product_details']
        if channel=='funding':
            return (dict(time_ms=iso(info['funding_time']),rate=signed(info['funding_rate']),
                         period_ms=int(info['funding_interval'].removesuffix('s'))*1000),)
        t = self.server_time(control)
        if channel=='expiry':
            return (dict(time_ms=t,expiry_ms=iso(info['contract_expiry']),multiplier=number(info['contract_size'])),)
        return (dict(time_ms=t,open_interest=number(info['open_interest'],zero=True)),)

    def subscription(self,timeframe):
        self.check_timeframe(timeframe,stream=True)
        return _request(self.instrument,'candles')

    def _events(self,frame,topic):
        if frame.get('type')=='error' or frame['channel'] not in (topic,'subscriptions'):
            raise ValueError('Wrong Coinbase channel.')
        if frame['sequence_num']!=self.sequence+1:
            from .stream import StreamDisconnected
            raise StreamDisconnected('Coinbase channel gap.')
        self.sequence += 1
        return () if frame['channel']=='subscriptions' else entries(frame['events'],1000)

    def decode(self,payload,timeframe,received_at):
        result = []
        for event in self._events(payload,'candles'):
            rows = entries(event['candles'],1000)
            if any(r['product_id']!=self.instrument.symbol for r in rows):
                raise ValueError('Wrong Coinbase candle.')
            for row in (rows[-1:] if event['type']=='snapshot' else rows):
                result.extend(self.observe(timeframe,_candle(row),iso(payload['timestamp']),received_at))
        return tuple(result)


def connection(key,channel,stop,resume,connector):
    from .registry import adapter
    source = adapter(key)
    topic = {'trades':'market_trades','book':'level2'}[channel]
    depth = Depth()
    for frame, repair in frames(source, channel, stop, resume, connector, *_request(key,topic)):
        if repair:
            yield repair
            continue
        for event in source._events(frame,'l2_data' if topic=='level2' else topic):
            if channel=='trades':
                for row in sorted(entries(event['trades'],10000),key=lambda r:iso(r['time'])):
                    yield tape(_trade(row,key))
            else:
                if event['product_id']!=key.symbol or event['type'] not in ('snapshot','update'):
                    raise ValueError('Wrong Coinbase depth.')
                edits = (({'bid':0,'offer':1}[r['side']],r['price_level'],r['new_quantity'])
                         for r in entries(event['updates'],100000))
                yield depth.update(edits,iso(frame['timestamp']),event['type']=='snapshot')
