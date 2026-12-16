"""Wire commands and strict topic routing for a single market and channel per socket."""
from dataclasses import asdict
from decimal import Decimal
import gzip
import io
import json
import time

from packages.contracts.wire import loads
from .event_stream import Decoder, subscription
from .registry import adapter
from .west import Depth, tape


def endpoint(key, channel):
    e=key.exchange
    if channel=='candles_1':
        return adapter(key).subscription('1')[0]
    if e in ('kucoin','htx','bitget','gate'):
        return adapter(key).subscribe(channel)[0]
    if e=='upbit':
        from .upbit_venue import WS
        return WS
    if e=='coinbase':
        from .coinbase_venue import _request
        return _request(key,'market_trades')[0]
    if e=='kraken':
        return 'wss://ws.kraken.com/v2' if key.market=='spot' else 'wss://futures.kraken.com/ws/v1'
    return subscription(key,channel)[0]


class Target:
    def __init__(self,key,channel,control):
        self.key=key
        self.channel=channel
        self.name=key.symbol
        self.source=adapter(key)
        e=key.exchange
        if channel=='candles_1':
            self.topic=self.source.subscription('1')[1]
        elif e=='deribit':
            from .deribit_stream import Decoder as Deribit
            self.decoder=Deribit(key,channel)
        elif e in ('binance','bybit','okx'):
            self.decoder=Decoder(key,channel)
        elif e=='kraken' and key.market=='spot':
            self.name=self.source._symbol(control)
        elif e=='htx':
            self.name=self.source.subscribe(channel)[1]['sub']
        self.depth=Depth()

    def rows(self,frame,control):
        e=self.key.exchange
        channel=self.channel
        if channel=='candles_1':
            for bar in self.source.decode(frame,'1',time.time_ns()//1000000):
                data=asdict(bar)
                del data['received_at']
                yield dict(data,time_ms=bar.exchange_event_time,kind='candle')
        elif e in ('binance','bybit','okx','deribit'):
            if e=='binance' and channel=='book' and self.decoder.depth.anchor is None:
                self.decoder.depth.seed(self.source.transport,control)
            yield from self.decoder.decode(frame)
        elif e in ('kucoin','htx','bitget','gate'):
            from .east import event_values
            for raw in self.source.decode_event(channel,frame):
                row=event_values(raw)
                if channel=='trades':
                    yield dict(row,kind='trade',aggregate=False)
                elif channel=='book':
                    yield dict(row,kind='book',sequence=row['update_id'],previous=None,action='snapshot',
                               bid=row['bids'][0][0],ask=row['asks'][0][0])
                else:
                    yield dict(row,kind=channel)
        elif e=='upbit':
            from .upbit_venue import _trade,_depth
            if frame['type']!=('trade' if channel=='trades' else 'orderbook'):
                raise ValueError('Wrong Upbit channel.')
            if channel=='trades':
                yield tape(_trade(frame,frame['trade_timestamp']))
            else:
                data=_depth(frame)
                yield self.depth.update(((i,p,q) for i,k in enumerate(('bids','asks')) for p,q in data[k]),
                                        frame['timestamp'],True)
        elif e=='coinbase':
            from .coinbase_venue import _trade,iso
            if channel=='trades':
                yield tape(_trade(frame,self.key))
            else:
                if frame['type'] not in ('snapshot','update'):raise ValueError('Invalid Coinbase action.')
                edits=(({'bid':0,'offer':1}[r['side']],r['price_level'],r['new_quantity']) for r in frame['updates'])
                yield self.depth.update(edits,iso(frame['timestamp']),frame['type']=='snapshot')
        elif e=='kraken':
            from .kraken_venue import trade,iso,now,decimal,signed,stamp
            if self.key.market=='spot':
                if channel=='trades':
                    yield tape(trade(iso(frame['timestamp']),frame['trade_id'],frame['side'],frame['price'],frame['qty']))
                else:
                    edits=((i,v['price'],v['qty']) for i,k in enumerate(('bids','asks')) for v in frame.get(k,[]))
                    t=iso(frame['timestamp']) if 'timestamp' in frame else now()
                    yield self.depth.update(edits,t,frame['snapshot'],checksum=frame['checksum'])
            elif channel=='trades':
                for r in sorted(frame.get('trades',[frame]),key=lambda r:r['time']):
                    yield tape(trade(r['time'],r['uid'],r['side'],r['price'],r['qty']))
            elif channel=='book':
                snapshot=frame['feed']=='book_snapshot'
                edits=(((i,r['price'],r['qty']) for i,k in enumerate(('bids','asks')) for r in frame[k]) if snapshot
                       else [({'buy':0,'sell':1}[frame['side']],frame['price'],frame['qty'])])
                yield self.depth.update(edits,frame['timestamp'],snapshot,frame['seq'])
            else:
                row=dict(kind=channel,time_ms=stamp(frame['time']))
                if channel=='premium':row.update(mark=decimal(frame['markPrice']),index=decimal(frame['index']))
                elif channel=='open_interest':row.update(open_interest=decimal(frame['openInterest'],True))
                elif self.name.startswith(('PF_','PI_')) and 'relative_funding_rate' in frame:
                    row.update(indicative_rate=format(Decimal(str(signed(str(frame['relative_funding_rate'])))),'f'))
                else:raise ValueError('Expected perpetual funding.')
                yield row


class Protocol:
    def __init__(self,key,channel):
        self.exchange=key.exchange
        self.market=key.market
        self.channel=channel
        self.seq=None
        self.blanket=False
        self.kraken_topic={'trades':'trade','book':'book'}.get(channel,'ticker')

    def send(self,ws,items,number,remove,active):
        e,c=self.exchange,self.channel
        op='unsubscribe' if remove else 'subscribe'
        names=[t.name for t in items]
        if e=='binance':
            suffix={'book':'depth@100ms','premium':'markPrice@1s','trades':'trade' if self.market=='spot' else 'aggTrade',
                    'liquidations':'forceOrder','candles_1':'kline_1m'}[c]
            req=dict(method=op.upper(),params=[s.lower()+'@'+suffix for s in names],id=number)
        elif e=='okx' and c=='liquidations':
            # One subscription covers all contracts of this instType.
            if self.blanket:return
            self.blanket=True
            req=subscription(items[0].key,c)[1]
        elif e in ('okx','bybit','bitget'):
            req=dict(op=op,args=[(t.topic if c=='candles_1' else t.source.subscribe(c)[1] if e=='bitget'
                                  else subscription(t.key,c)[1])['args'][0] for t in items])
        elif e=='deribit':
            req=dict(jsonrpc='2.0',id=number,method='public/'+op,params=dict(channels=[t.decoder.topic for t in items]))
        elif e=='gate':
            req=dict(items[0].source.subscribe(c)[1],event=op)
            if c!='book':req['payload']=names
        elif e=='kucoin':
            req=dict(type=op,topic=items[0].source.topic(c).split(':')[0]+':'+','.join(names),id=str(number))
        elif e=='htx':
            req={('unsub' if remove else 'sub'):names[0],'id':str(number)}
        elif e=='upbit':
            if not active:return
            req=[dict(ticket='OpenPine'),dict(type='trade' if c=='trades' else 'orderbook',codes=list(active))]
        elif e=='coinbase':
            req=dict(type=op,channel='market_trades' if c=='trades' else 'level2',product_ids=names)
        elif e=='kraken':
            if self.market=='spot':
                opts={} if remove else dict(snapshot=True)
                req=dict(method=op,params=dict(channel=self.kraken_topic,symbol=names,**opts))
            else:req=dict(event=op,feed=self.kraken_topic,product_ids=names)
        else:raise ValueError('No multiplex protocol.')
        ws.send(json.dumps(req))

    def packets(self,ws,raw):
        e,c=self.exchange,self.channel
        if raw=='pong':return
        if e=='htx' and isinstance(raw,bytes):
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as gz:raw=gz.read(2**20+1)
        f=loads(raw,max_bytes=8*2**20)
        if type(f)!=dict or f.get('error'):raise ValueError('Invalid subscription response.')
        if e=='binance':
            if 'result' in f and f['result'] is None:return
            yield (f['o'] if c=='liquidations' else f)['s'],f
        elif e=='bybit':
            if f.get('success') is True:return
            yield f['topic'].split('.',2 if c in ('book','candles_1') else 1)[-1],f
        elif e in ('okx','bitget'):
            if f.get('event') in ('subscribe','unsubscribe'):return
            if 'event' in f:raise ValueError('Subscription error.')
            if e=='okx' and c=='liquidations':
                for row in f['data']:yield row['instId'],dict(f,data=[row])
            else:yield f['arg']['instId'],f
        elif e=='deribit':
            if 'result' in f:return
            yield f['params']['channel'].split('.',1)[1].rsplit('.',1)[0],f
        elif e=='kucoin':
            if f.get('type') in ('welcome','ack','pong'):return
            yield f['topic'].split(':')[1],f
        elif e=='htx':
            if 'ping' in f:
                ws.send(json.dumps(dict(pong=f['ping'])))
                return
            if f.get('status')=='ok':return
            yield f['ch'],f
        elif e=='gate':
            if f['event'] in ('subscribe','unsubscribe') and f['result']['status']=='success':return
            for r in f['result'] if type(f['result'])==list else [f['result']]:
                yield r.get('currency_pair',r.get('contract',r.get('s'))),dict(f,result=r)
        elif e=='upbit':
            yield f['code'],f
        elif e=='kraken':
            if self.market=='spot':
                if f.get('channel') in ('heartbeat','status') or f.get('success') is True:return
                if f['channel']!=self.kraken_topic or f['type'] not in ('snapshot','update'):
                    raise ValueError('Wrong Kraken frame.')
                for row in json.loads(raw,parse_float=Decimal)['data']:
                    yield row['symbol'],dict(row,snapshot=f['type']=='snapshot')
            else:
                if f.get('event') in ('info','subscribed','unsubscribed'):return
                if f['feed'] not in (self.kraken_topic,self.kraken_topic+'_snapshot'):raise ValueError('Wrong Kraken channel.')
                yield f['product_id'],f
        elif e=='coinbase':
            if f['sequence_num']!=(0 if self.seq is None else self.seq+1):raise ValueError('Coinbase channel gap.')
            self.seq=f['sequence_num']
            if f['channel']=='subscriptions':return
            if f['channel']!=('market_trades' if c=='trades' else 'l2_data'):raise ValueError('Wrong Coinbase topic.')
            for row in f['events']:
                if c=='trades':
                    for r in sorted(row['trades'],key=lambda x:x['time']):yield r['product_id'],r
                else:yield row['product_id'],dict(row,timestamp=f['timestamp'])
