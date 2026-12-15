"""Deribit grouped public trades and incremental order book, 100 ms channels."""
from decimal import Decimal
import json

from packages.contracts.wire import loads
from ._asian import entries, stamp
from .depth_stream import sequence
from .deribit_venue import _positive
from .transport import RequestControl


def subscription(key, channel):
    if key.exchange != 'deribit' or key.price_kind != 'trade' or channel not in ('trades','book'):
        raise ValueError('Unsupported Deribit stream.')
    topic = channel + '.' + key.symbol + '.100ms'
    return 'wss://www.deribit.com/ws/api/v2', dict(jsonrpc='2.0', id=1, method='public/subscribe',
                                                    params=dict(channels=[topic]))


def _amount(value):
    _positive(value)
    return format(Decimal(str(value)), 'f')


def _side(image, edits, snapshot):
    if type(edits) is not list or len(edits)>10000:
        raise ValueError('Invalid Deribit depth edits.')
    result = {} if snapshot else image.copy()
    for edit in edits:
        if type(edit) is not list or len(edit)!=3:
            raise ValueError('Invalid depth instruction.')
        action, price, amount = edit
        _positive(price)
        if action=='delete':
            if price not in result or type(amount) not in (int,float) or amount!=0:
                raise ValueError('Invalid depth removal.')
            del result[price]
        elif action=='change' and price in result or action=='new' and price not in result:
            result[price] = _amount(amount)
        else:
            raise ValueError('Mismatched depth instruction.')
    if len(result)>10000:
        raise ValueError('Excessive Deribit depth.')
    return result


def _trade(row):
    if row['side'] not in ('buy','sell') or type(row['trade_id']) is not str or not 1<=len(row['trade_id'])<=128:
        raise ValueError('Invalid Deribit trade identity.')
    return dict(kind='trade',time_ms=stamp(row['time_ms']),trade_id=row['trade_id'],side=row['side'],
                price=_amount(row['price']),quantity=_amount(row['quantity']),aggregate=False)


class Decoder:
    def __init__(self,key,channel):
        self.key, self.channel = key, channel
        self.topic, = subscription(key,channel)[1]['params']['channels']
        self.last = None
        self.bids, self.asks = {}, {}

    def decode(self,frame):
        if type(frame) is not dict or frame.get('jsonrpc')!='2.0' or 'error' in frame:
            raise ValueError('Invalid Deribit frame.')
        if frame.get('id')==1 and frame.get('result')==[self.topic]:
            return ()
        if frame.get('method')!='subscription' or frame['params']['channel']!=self.topic:
            raise ValueError('Unexpected Deribit channel.')
        data = frame['params']['data']
        if self.channel=='trades':
            rows = []
            for item in entries(data,10000):
                seq = sequence(item['trade_seq'])
                if item['instrument_name']!=self.key.symbol or self.last is not None and seq!=self.last+1:
                    raise ValueError('Unexpected Deribit trade sequence.')
                rows.append(_trade(dict(time_ms=item['timestamp'],quantity=item['amount'],side=item['direction'],
                                        price=item['price'],trade_id=item['trade_id'])))
                self.last = seq
            return tuple(rows)
        if type(data) is not dict or data['instrument_name']!=self.key.symbol:
            raise ValueError('Unexpected Deribit depth symbol.')
        current = sequence(data['change_id'])
        snapshot = data['type']=='snapshot'
        if not snapshot and (data['type']!='change' or sequence(data['prev_change_id'])!=self.last
                             or current<=self.last):
            raise ValueError('Missing Deribit depth anchor or delta.')
        bids = _side(self.bids,data['bids'],snapshot)
        asks = _side(self.asks,data['asks'],snapshot)
        if not bids or not asks or max(bids)>=min(asks):
            raise ValueError('Crossed or empty Deribit depth.')
        buy = [[_amount(p),bids[p]] for p in sorted(bids,reverse=True)[:50]]
        sell = [[_amount(p),asks[p]] for p in sorted(asks)[:50]]
        event = dict(kind='book',time_ms=stamp(data['timestamp']),sequence=current,
                     previous=None if snapshot else self.last,action='snapshot' if snapshot else 'update',
                     bids=buy,asks=sell,bid=buy[0][0],ask=sell[0][0])
        self.bids, self.asks, self.last = bids, asks, current
        return (event,)


def connection(key,channel,stop,resume,connector):
    from .registry import adapter
    decoder = Decoder(key,channel)
    url, request = subscription(key, channel)
    with connector(url, open_timeout=8, close_timeout=2, ping_interval=20, ping_timeout=15,
                   max_size=2**20, max_queue=32, compression='deflate') as socket:
        socket.send(json.dumps(request))
        if resume and channel=='trades':
            control=RequestControl(cancelled=stop.is_set,timeout=30)
            for row in adapter(key).events('trades',control):
                yield _trade(row)
        while not stop.is_set():
            try:
                raw=socket.recv(timeout=.5)
            except TimeoutError:
                continue
            yield from decoder.decode(loads(raw,max_bytes=2**20))
