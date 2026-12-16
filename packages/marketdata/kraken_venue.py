"""Kraken spot and derivatives. Spot OHLC returns at most 720 recent intervals.
https://docs.kraken.com/api/docs/websocket-v2/book/
https://docs.kraken.com/api/docs/rest-api/get-ohlc-data/
"""
from dataclasses import replace
from decimal import Decimal
from packages.contracts.market import InstrumentMetadata, positive_decimal, symbol_text, asset_text
from ._asian import entries, book, number, stamp, signed
from .timeframes import INTERVALS
from .west import Venue, Depth, frames, iso, now, tape, trade, decimal

HOST = dict(spot='api.kraken.com',futures='futures.kraken.com')
MARKETS = ('spot','futures')
SAMPLE = dict(spot='XBTUSD',futures='PF_XBTUSD')
KINDS = dict(spot=('trade',),futures=('trade','mark','index'))
STREAMS = dict(spot=('book','trades'),futures=('book','trades','premium','funding','open_interest'))
CHANNELS = STREAMS
UNVERIFIED = dict(futures=('full_catalog',))
LIVE_MARKETS = ('spot',)
LIVE_TIMEFRAMES = {'spot':('1','5','15','30','60','240','D')}
TIMEFRAMES = dict(LIVE_TIMEFRAMES,futures=('1','5','15','30','60','240','720','D'))
PREFIX = '/derivatives/api/v3/'


def _step(digits):
    if type(digits) is not int or not -16<=digits<=16:
        raise ValueError('Invalid Kraken precision.')
    return positive_decimal('1e'+str(-digits))


def _spot_request(symbol,topic,**opts):
    return 'wss://ws.kraken.com/v2', dict(method='subscribe',params=dict(channel=topic,symbol=[symbol],**opts))


def _data(frame,topic,symbol):
    if frame.get('channel') in ('heartbeat','status') or frame.get('success') is True:
        return []
    if frame['channel']!=topic or frame['type'] not in ('snapshot','update'):
        raise ValueError('Wrong Kraken channel.')
    rows = entries(frame['data'],10000)
    if any(r['symbol']!=symbol for r in rows):
        raise ValueError('Wrong Kraken symbol.')
    return rows


def _depth(row, t):
    levels = {k:[[str(p),str(q)] for p,q,*_ in row[k][:50]] for k in ('asks','bids')}
    return (book(dict(levels,ts=t),'bids','asks'),)


def _quote(symbol,last,bid,ask,volume):
    result = dict(symbol=symbol,last=number(str(last)),volume=number(str(volume),zero=True))
    for k,v in (('bid',bid),('ask',ask)):
        if v and number(str(v),zero=True):
            result[k] = float(v)
    return result


class Adapter(Venue):
    exchange, kinds, limit = 'kraken', KINDS, 500
    live, frames = LIVE_TIMEFRAMES, TIMEFRAMES
    _spot_info = None

    def _spot(self,name,control,**params):
        data = self.transport('/0/public/'+name,params,control=control)
        if data['error']!=[]:
            raise ValueError('Kraken API error: '+str(data['error'])[:128])
        return data['result']

    def _future(self,name,control,**params):
        data = self.transport(PREFIX+name,params,control=control)
        if data['result']!='success':
            raise ValueError('Kraken derivatives request failed.')
        return data

    def _ticker(self,control):
        data = self._future('tickers/'+self.instrument.symbol,control)
        if data['ticker']['symbol']!=self.instrument.symbol:
            raise ValueError('Wrong Kraken ticker.')
        return data['ticker'],iso(data['serverTime'])

    def server_time(self,control=None):
        if self.instrument.market=='spot':
            return stamp(self._spot('Time',control)['unixtime']*1000)
        return self._ticker(control)[1]

    def _pair(self,control=None):
        if self._spot_info is None:
            pair, = self._spot('AssetPairs',control,pair=self.instrument.symbol).items()
            if pair[1]['altname']!=self.instrument.symbol:
                raise ValueError('Use Kraken altname.')
            self._spot_info = pair
        return self._spot_info

    def _symbol(self,control=None):
        return '/'.join('BTC' if a=='XBT' else a for a in self._pair(control)[1]['wsname'].split('/'))

    def _meta(self,r,t):
        if self.instrument.market=='spot':
            symbol = r['altname']
            base,quote = r['wsname'].split('/')
            active = r['status']=='online'
            tick,qty = r['tick_size'],_step(r['lot_decimals'])
        else:
            symbol,base,quote = r['symbol'],r['base'],r['quote']
            active = r['tradeable'] and not r['suspended']
            tick,qty = str(r['tickSize']),_step(r['contractValueTradePrecision'])
        return InstrumentMetadata(replace(self.instrument,symbol=symbol),base,quote,
            'TRADING' if active else 'UNAVAILABLE',positive_decimal(tick),qty,t)

    def metadata(self,control=None):
        if self.instrument.market=='spot':
            return self._meta(self._pair(control)[1],self.server_time(control))
        data = self._future('instruments',control)
        row, = [r for r in data['instruments'] if r['symbol']==self.instrument.symbol and _contract(r)]
        return self._meta(row,iso(data['serverTime']))

    def _spot_batches(self,control,*,quotes=False):
        # The compact public fee projection enumerates canonical IDs. Resolve
        # chunks independently so a clipped response never replaces a catalogue.
        names=sorted(self._spot('AssetPairs',control,info='fees'))
        if not 0<len(names)<=20000:raise ValueError('Invalid Kraken pair inventory.')
        for i in range(0,len(names),100):
            batch=names[i:i+100]
            pair=','.join(batch)
            pairs=self._spot('AssetPairs',control,pair=pair)
            if set(pairs)!=set(batch):raise ValueError('Incomplete Kraken asset details.')
            tickers=self._spot('Ticker',control,pair=pair) if quotes else {}
            if quotes and set(tickers)!=set(batch):raise ValueError('Incomplete Kraken tickers.')
            for name in batch:
                if _pair_supported(pairs[name]):yield pairs[name],tickers.get(name)

    def discover(self,control=None):
        if self.instrument.market=='spot':
            t = self.server_time(control)
            return tuple(self._meta(r,t) for r,_ in self._spot_batches(control))
        data = self._future('instruments',control)
        return tuple(self._meta(r,iso(data['serverTime'])) for r in entries(data['instruments'],10000) if _contract(r))

    def sample_quotes(self,control=None):
        if self.instrument.market=='spot':
            symbols = 'XBTUSD,ETHUSD,SOLUSD'
            pairs = self._spot('AssetPairs',control,pair=symbols)
            for name,r in self._spot('Ticker',control,pair=symbols).items():
                yield _quote(pairs[name]['altname'],r['c'][0],r['b'][0],r['a'][0],r['v'][1])
        else:
            for symbol in ('PF_XBTUSD','PF_ETHUSD','PF_SOLUSD'):
                r,t = Adapter(replace(self.instrument,symbol=symbol),self.transport)._ticker(control)
                yield dict(_quote(symbol,r['last'],r.get('bid'),r.get('ask'),r['vol24h']),time_ms=t)

    def _active_futures(self,control):
        inventory=self._future('instruments/status',control)
        names=[row['tradeable'] for row in entries(inventory['instrumentStatus'],10000)]
        if not names or len(set(names))!=len(names):raise ValueError('Invalid Kraken futures inventory.')
        for i in range(0,len(names),40):
            group=names[i:i+40]
            data=self._future('tickers',control,symbol=','.join(group))
            rows=entries(data['tickers'],40)
            if set(group)!={r['symbol'] for r in rows} or len(group)!=len(rows):
                raise ValueError('Incomplete Kraken futures ticker page.')
            yield from ((r,data['serverTime']) for r in rows)

    def quotes(self,control=None):
        if self.instrument.market=='spot':
            for pair,r in self._spot_batches(control,quotes=True):
                if number(r['c'][0],zero=True):
                    yield _quote(pair['altname'],r['c'][0],r['b'][0],r['a'][0],r['v'][1])
        else:
            for r,server_time in self._active_futures(control):
                if _future_symbol(r['symbol']) and r.get('last') and 'vol24h' in r:
                    row = _quote(r['symbol'],r['last'],r.get('bid'),r.get('ask'),r['vol24h'])
                    if r.get('open24h'):
                        row['change_pct'] = 100*(row['last']/number(str(r['open24h']))-1)
                    if 'openInterest' in r:
                        row['open_interest'] = number(str(r['openInterest']),zero=True)
                    if 'relativeFundingRate' in r:
                        row['funding'] = signed(str(r['relativeFundingRate']))
                    yield dict(row,time_ms=iso(server_time))

    def _single(self,name,control,**params):
        pair,_ = self._pair(control)
        result = self._spot(name,control,pair=self.instrument.symbol,**params)
        if set(result)-{'last'}!={pair}:
            raise ValueError('Unexpected Kraken instrument.')
        return result[pair]

    def fetch(self,tf,start,end,control):
        if self.instrument.market=='spot':
            rows = self._single('OHLC',control,interval=_interval(tf),since=start//1000)
            if type(rows) is not list or not 1<=len(rows)<=720:
                raise ValueError('Invalid Kraken OHLC.')
            # The final row is explicitly uncommitted even if the request crosses a boundary.
            if len(rows)==720 and rows[0][0]*1000>start:
                raise ValueError('Kraken spot OHLC history is limited to 720 recent intervals.')
            return [[t*1000,o,h,l,c,v] for t,o,h,l,c,_,v,_ in reversed(rows[:-1]) if start<=t*1000<end]
        kind = 'spot' if self.instrument.price_kind=='index' else self.instrument.price_kind
        path = '/api/charts/v1/'+kind+'/'+self.instrument.symbol+'/'+INTERVALS[tf]
        data = self.transport(path,{'from':start//1000,'to':(end-1)//1000},control=control)
        if data['more_candles'] is not False:
            raise ValueError('Truncated Kraken chart.')
        return [[r['time'],r['open'],r['high'],r['low'],r['close'],r['volume']]
                for r in reversed(entries(data['candles'],501)) if start<=stamp(r['time'])<end]

    def subscription(self,timeframe):
        self.check_timeframe(timeframe,stream=True)
        return _spot_request(self._symbol(),'ohlc',interval=_interval(timeframe))

    def decode(self,payload,timeframe,received_at):
        rows = _data(payload,'ohlc',self._symbol())
        result = []
        for r in (rows[-1:] if payload.get('type')=='snapshot' else rows):
            if r['interval']!=_interval(timeframe):
                raise ValueError('Wrong Kraken interval.')
            row = [iso(r['interval_begin']),r['open'],r['high'],r['low'],r['close'],r['volume']]
            result.extend(self.observe(timeframe,row,iso(payload['timestamp']),received_at))
        return tuple(result)

    def events(self,channel,control=None):
        if channel not in CHANNELS[self.instrument.market]:
            raise ValueError('Unsupported Kraken channel.')
        if self.instrument.market=='spot':
            if channel=='book':
                return _depth(self._single('Depth',control,count=50),self.server_time(control))
            rows = self._single('Trades',control,count=100)
            return tuple(trade(int(Decimal(str(t))*1000),uid,{'b':'buy','s':'sell'}[side],p,q)
                         for p,q,t,side,_,_,uid in rows)
        symbol = self.instrument.symbol
        if channel=='book':
            data = self._future('orderbook',control,symbol=symbol)
            # Kraken Futures REST returns both ladders in ascending price order.
            levels = data['orderBook']
            return _depth(dict(levels,bids=levels['bids'][::-1]),iso(data['serverTime']))
        if channel=='trades':
            rows = self._future('history',control,symbol=symbol)['history']
            return tuple(trade(iso(r['time']),r['uid'],r['side'],r['price'],r['size'])
                         for r in sorted(entries(rows,1000),key=lambda r:r['time']))
        row,t = self._ticker(control)
        if channel=='premium':
            return (dict(time_ms=t,mark=number(str(row['markPrice'])),index=number(str(row['indexPrice']))),)
        if channel=='open_interest':
            return (dict(time_ms=t,open_interest=number(str(row['openInterest']),zero=True)),)
        if row.get('tag')!='perpetual':
            raise ValueError('Funding is available only for perpetual contracts.')
        return (dict(time_ms=t,rate=signed(str(row['relativeFundingRate'])),period_ms=3600000),)


def _interval(tf):
    return 1440 if tf=='D' else int(tf)


def _pair_supported(r):
    return symbol_text(r['altname']) and '/' in r.get('wsname','') and all(map(asset_text,r['wsname'].split('/')))


def _future_symbol(s):
    return symbol_text(s) and s.startswith(('PI_','PF_','FI_','FF_'))


def _contract(r):
    return _future_symbol(r['symbol']) and asset_text(r.get('base')) and asset_text(r.get('quote'))


def connection(key,channel,stop,resume,connector):
    from .registry import adapter
    source, depth = adapter(key), Depth()
    if key.market=='spot':
        symbol = source._symbol()
        topic = {'book':'book','trades':'trade'}[channel]
        request = _spot_request(symbol,topic,snapshot=True)
        for f,repair in frames(source,channel,stop,resume,connector,*request,exact=True):
            if repair:
                yield repair
                continue
            for r in _data(f,topic,symbol):
                if channel=='trades':
                    yield tape(trade(iso(r['timestamp']),r['trade_id'],r['side'],r['price'],r['qty']))
                else:
                    edits = ((i,v['price'],v['qty']) for i,k in enumerate(('bids','asks')) for v in r.get(k,[]))
                    t = iso(r['timestamp']) if 'timestamp' in r else now()
                    yield depth.update(edits,t,f['type']=='snapshot',checksum=r['checksum'])
        return
    feed = {'trades':'trade','book':'book'}.get(channel,'ticker')
    request = dict(event='subscribe',feed=feed,product_ids=[key.symbol])
    for f,repair in frames(source,channel,stop,resume,connector,'wss://futures.kraken.com/ws/v1',request):
        if repair:
            yield repair
            continue
        if f.get('event') in ('info','subscribed'):
            continue
        if f['product_id']!=key.symbol or f['feed'] not in (feed,feed+'_snapshot'):
            raise ValueError('Unexpected Kraken derivatives event.')
        snapshot = f['feed'].endswith('_snapshot')
        if channel=='trades':
            for r in sorted(entries(f['trades'],1000) if snapshot else [f],key=lambda r:r['time']):
                yield tape(trade(r['time'],r['uid'],r['side'],r['price'],r['qty']))
        elif channel=='book':
            if snapshot:
                edits = ((i,r['price'],r['qty']) for i,k in enumerate(('bids','asks')) for r in entries(f[k],50000))
            else:
                edits = [({'buy':0,'sell':1}[f['side']],f['price'],f['qty'])]
            yield depth.update(edits,f['timestamp'],snapshot,f['seq'])
        else:
            event = dict(kind=channel,time_ms=stamp(f['time']))
            if channel=='premium':
                event.update(mark=decimal(f['markPrice']),index=decimal(f['index']))
            elif channel=='open_interest':
                event.update(open_interest=decimal(f['openInterest'],True))
            else:
                if not key.symbol.startswith(('PF_','PI_')):
                    raise ValueError('Funding requires a perpetual contract.')
                event.update(indicative_rate=format(Decimal(str(signed(str(f.get('relative_funding_rate',0))))),'f'))
            yield event
