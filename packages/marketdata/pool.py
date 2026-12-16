"""Public event multiplexing. Each socket owns its wire subscriptions and decoders."""
import threading
import time

from .multiplex import Protocol, Target, endpoint
from .event_stream import channels, repair
from .transport import RequestControl


def supported(key, channel):
    return (key.exchange in ('binance','bybit','okx','bitget','gate','htx','kucoin','deribit','kraken','upbit','coinbase')
            and channel in channels(key))


class Admission:
    """Space connection attempts across all shards of a venue in this coordinator."""
    def __init__(self):
        self.lock = threading.Lock()
        self.next_open = {}

    def wait(self, exchange, stop):
        while not stop.is_set():
            with self.lock:
                now = time.monotonic()
                delay = self.next_open.get(exchange, 0) - now
                if delay <= 0:
                    self.next_open[exchange] = now + (1.1 if exchange == 'binance' else .5)
                    return True
            stop.wait(delay)
        return False


class Pool:
    def __init__(self, exchange, connector, admission, market, channel):
        self.market,self.channel=market,channel
        self.exchange = exchange
        self.connector = connector
        self.admission = admission
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.members = {}
        self.reader = threading.Thread(target=self.run, name=channel+'-'+exchange, daemon=True)

    def targets(self):
        with self.lock:
            return {k: v for k, v in self.members.items() if not v.stop.is_set()}

    def add(self, sink):
        with self.lock:
            if sink.key.market != self.market or sink.channel != self.channel:return False
            if len(self.members) >= (10 if self.channel=="book" else 50) or self.stop.is_set():
                return False
            self.members[sink.key.symbol] = sink
            if len(self.members) == 1:
                self.reader.start()
            return True

    def remove(self, sink):
        with self.lock:
            del self.members[sink.key.symbol]
            if self.members:
                return False
            self.stop.set()
        self.reader.join(15)
        if self.reader.is_alive():
            raise TimeoutError('Pooled stream did not stop.')
        return True

    def run(self):
        failures = 0
        while not self.stop.wait(.1):
            targets = self.targets()
            if not targets:
                continue
            if not self.admission.wait(self.exchange, self.stop):
                return
            started = time.monotonic()
            try:
                self.connection(next(iter(targets.values())).key, failures > 0)
            except Exception as error:
                if self.stop.is_set():
                    return
                failures = 1 if time.monotonic()-started > 60 else failures+1
                for sink in self.targets().values():
                    sink.push(dict(kind='gap', time_ms=time.time_ns()//1000000, reason=str(error)[:256]))
                if failures >= 8:
                    with self.lock:
                        self.stop.set()
                        for sink in self.members.values():
                            sink.fail(OSError('Venue event reconnect budget exhausted.'))
                    return
                self.stop.wait(min(30, .5 * 2**(failures-1)))

    def connection(self, key, resume):
        from websockets.sync.client import connect
        url = endpoint(key,self.channel)
        if self.exchange == 'binance':
            url = url.rsplit('/',1)[0]
        protocol=Protocol(key,self.channel)
        options={}
        if self.exchange=='gate' and key.market!='spot':
            options['additional_headers']={'X-Gate-Size-Decimal':'1'}
        with (self.connector or connect)(url,open_timeout=8,close_timeout=2,ping_interval=20,
                ping_timeout=15,max_size=8*2**20,max_queue=32,
                compression='deflate' if self.exchange in ('coinbase','kraken','deribit') else None,**options) as ws:
            active={}
            routes={}
            pending=self.targets() if resume and self.channel=='trades' else {}
            count=next_send=0
            last_frame=ping=time.monotonic()
            while not self.stop.is_set():
                now=time.monotonic()
                if now >= next_send:
                    desired=self.targets()
                    if not desired:return
                    removed=[s for s in active if desired.get(s) is not active[s][0]]
                    added=[s for s in desired if s not in active]
                    batch=1 if (self.exchange,self.channel)==('gate','book') else {'bybit':10,'htx':1}.get(self.exchange,50)
                    names=(removed or added)[:batch]
                    if names:
                        count+=1
                        if self.exchange=='okx' and count>480:raise OSError('OKX subscription request limit.')
                        items=[]
                        control=RequestControl(cancelled=self.stop.is_set,timeout=10)
                        for name in names:
                            if removed:
                                target=active.pop(name)[1]
                                del routes[target.name]
                            else:
                                target=Target(desired[name].key,self.channel,control)
                                if target.name in routes:raise ValueError('Duplicate wire symbol.')
                                routes[target.name]=name
                                active[name]=desired[name],target,None
                            items.append(target)
                        protocol.send(ws,items,count,bool(removed),active)
                        if not removed:
                            for name in names:desired[name].ready.set()
                        next_send=now+.4
                        for name in names:
                            if not removed and pending.pop(name,None) is desired[name]:
                                try:
                                    for row in repair(desired[name].key,control):
                                        desired[name].push(row)
                                except Exception as error:
                                    desired[name].push(dict(kind='gap',time_ms=time.time_ns()//1000000,
                                                            reason='repair: '+str(error)[:200]))
                if now-ping>=9:
                    msg={'okx':'ping','bitget':'ping','bybit':'{"op":"ping"}','kucoin':'{"id":"p","type":"ping"}'}
                    if self.exchange in msg:ws.send(msg[self.exchange])
                    ping=now
                try:raw=ws.recv(timeout=.1)
                except TimeoutError:
                    if self.channel in ('book','candles_1') and now-last_frame>90:
                        raise TimeoutError('No market frames within 90 seconds.')
                    continue
                last_frame=time.monotonic()
                if raw=='pong':continue
                for route,frame in protocol.packets(ws,raw):
                    name=routes.get(route)
                    if name is None:continue
                    sink,target,last=active[name]
                    events=tuple(target.rows(frame,RequestControl(cancelled=self.stop.is_set,timeout=10)))
                    if self.channel=='candles_1' and events:sink.candle(frame)
                    for row in events:
                        if self.exchange=='binance' and self.channel=='trades':
                            current=int(row['trade_id'])
                            if last is not None and current>last+1:raise ValueError('Binance trade gap.')
                            active[name]=sink,target,max(current,last or 0)
                        sink.push(row)
