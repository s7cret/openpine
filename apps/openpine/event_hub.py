"""Multiplexed public events and bounded dedicated venue streams. Subscribers share durable batches."""
from collections import OrderedDict
from queue import Empty, Full, Queue
import threading
import time
import uuid

from packages.contracts.market import InstrumentKey, timestamp
from packages.contracts.wire import canonical, loads
from packages.marketdata.pool import Admission, Pool, supported
from packages.marketdata.tape import trade


def now_ms():
    return time.time_ns()//1000000


class EventHub:
    def __init__(self, history, *, factory=None, capacity=1000, connector=None):
        self.connector=connector
        self.admission=Admission()
        self.pools=[]
        self.writer=None
        self.history=history
        self.factory=factory
        self.capacity=capacity
        self.lock=threading.RLock()
        self.feeds={}
        self.clients={}
        self.closed=False

    def restore(self):
        # Only the web coordinator restores explicitly persistent subscriptions.
        for name,value in self.history.manager.db.execute(
                "SELECT name,value FROM settings WHERE name GLOB 'venue:feed:*' ORDER BY name"):
            row=loads(value)
            self.subscribe(InstrumentKey.from_pine(row['symbol']),row['channel'],restore_id=name.split(':')[-1])

    def subscribe(self,key,channel,*,persistent=False,restore_id=None):
        if type(persistent) is not bool:raise ValueError('Expected boolean persistence.')
        if type(key) is not InstrumentKey or key.price_kind!='trade' or type(channel) is not str:
            raise ValueError('Expected native trade key and channel.')
        if self.factory is None:
            from packages.marketdata.event_stream import channels, stream
            if channel not in channels(key):
                raise ValueError('No verified stream adapter for this channel.')
            factory=stream
        else:
            factory=self.factory
        identity=(key,channel)
        with self.lock:
            if self.closed or len(self.clients)>=20000:
                raise ValueError('Subscription admission closed.')
            feed=self.feeds.get(identity)
            if feed is None:
                if len(self.feeds)>=self.capacity:
                    raise ValueError('Physical stream budget exhausted.')
                pooled=self.factory is None and supported(key,channel)
                if not pooled and sum(f.pool is None for f in self.feeds.values())>=100:
                    raise ValueError('Dedicated stream budget exhausted.')
                if pooled and self.writer is None:
                    self.writer=Writer()
                feed=Feed(self.history.event_store(),key,channel,factory,self.writer if pooled else None)
            client=restore_id or uuid.uuid4().hex
            if persistent:
                self.history.manager.db.execute('INSERT INTO settings(name,value) VALUES(?,?)',
                    ('venue:feed:'+client,canonical(dict(symbol=key.pine_symbol,channel=channel))))
            if identity not in self.feeds:
                self.feeds[identity]=feed
                if restore_id:
                    stamp=now_ms()
                    feed.queue.put((stamp,dict(kind='gap',time_ms=stamp,reason='coordinator_restart')))
                if pooled:
                    feed.schedule()
                    for pool in self.pools:
                        if pool.exchange==key.exchange and pool.add(feed):
                            break
                    else:
                        pool=Pool(key.exchange,self.connector,self.admission,key.market,channel)
                        pool.add(feed)
                        self.pools.append(pool)
                    feed.pool=pool
                else:
                    feed.start()
            self.clients[client]=identity
            return dict(subscription=client,**feed.view())

    def unsubscribe(self,client):
        with self.lock:
            if client not in self.clients:
                raise ValueError('Unknown subscription.')
            self.history.manager.db.execute('DELETE FROM settings WHERE name=?',('venue:feed:'+client,))
            identity=self.clients.pop(client)
            feed=self.feeds[identity]
            if identity not in self.clients.values():
                self.retire(feed)
                del self.feeds[identity]
            return feed.view()

    def retire(self,feed):
        if feed.pool and feed.pool.remove(feed):
            self.pools.remove(feed.pool)
        feed.close()

    def status(self):
        with self.lock:
            clients={k:[] for k in self.feeds}
            for client,key in self.clients.items():
                clients[key].append(client)
            return [dict(**f.view(),subscribers=len(clients[k]),subscriptions=clients[k])
                    for k,f in self.feeds.items()]

    def close(self):
        with self.lock:
            self.closed=True
            for f in self.feeds.values():
                f.stop.set()
            for f in self.feeds.values():
                self.retire(f)
            if self.writer:
                self.writer.close()
                self.writer=None
            self.feeds.clear()
            self.clients.clear()


class CandleTap:
    """One bounded Pine reader of the shared minute stream. Preserve raw frames and all revisions."""
    def __init__(self,hub,key):
        self.queue=Queue(maxsize=32)
        self.closed=threading.Event()
        self.gap=threading.Event()
        self.hub=hub
        with hub.lock:
            self.client=hub.subscribe(key,'candles_1')['subscription']
            self.feed=hub.feeds[(key,'candles_1')]
            with self.feed.pending:
                self.feed.taps.add(self)

    def wait_subscribed(self,stop,timeout=30):
        deadline=time.monotonic()+timeout
        while not self.feed.ready.wait(.1):
            if stop.is_set() or self.closed.is_set():raise InterruptedError('Minute subscription stopped.')
            if self.gap.is_set() or self.feed.stop.is_set() or time.monotonic()>=deadline:
                raise TimeoutError('No minute subscription before REST repair.')

    def recv(self,timeout=.5):
        if self.gap.is_set() or self.feed.stop.is_set():
            raise OSError('Minute stream interrupted. Reconcile from REST.')
        try:return self.queue.get(timeout=timeout)
        except Empty:return None

    def close(self):
        with self.hub.lock:
            if self.closed.is_set():return
            self.closed.set()
            with self.feed.pending:self.feed.taps.discard(self)
            if self.client in self.hub.clients:self.hub.unsubscribe(self.client)


class Writer:
    """One ready entry per feed, round-robin batches under the store's single writer lease."""
    def __init__(self):
        self.ready=Queue()
        self.thread=threading.Thread(target=self.run,daemon=True,name='pooled-event-writer')
        self.thread.start()

    def run(self):
        while (feed:=self.ready.get()) is not None:
            batch=[]
            while len(batch)<128:
                try:batch.append(feed.queue.get_nowait())
                except Empty:break
            try:
                if batch:feed.write(batch)
            except Exception as error:
                feed.fail(error)
                feed.done.set()
                continue
            with feed.pending:
                feed.scheduled=False
                feed.schedule()

    def close(self):
        self.ready.put(None)
        self.thread.join(20)
        if self.thread.is_alive():raise TimeoutError('Pooled writer did not drain.')


class Feed:
    def __init__(self,store,key,channel,factory,shared=None):
        self.pool=None
        self.shared=shared
        self.pending=threading.RLock()
        self.ready=threading.Event()
        self.taps=set()
        self.scheduled=False
        self.store,self.key,self.channel,self.factory=store,key,channel,factory
        self.stop=threading.Event()
        self.done=threading.Event()
        self.queue=Queue(maxsize=256)
        self.lock=threading.Lock()
        self.seen=OrderedDict()
        self.previous=None
        self.image=None
        self.arrival=0
        self.metrics=dict(status='connecting',error=None,received=0,written=0,duplicates=0,
                          gaps=0,rejected=0,outliers=0,lag_ms=None,high_water=0,latest=None)
        if shared:return
        self.reader=threading.Thread(target=self.receive,daemon=True,name='market-event-reader')
        self.writer=threading.Thread(target=self.persist,daemon=True,name='market-event-writer')

    def schedule(self):
        with self.pending:
            if self.scheduled or self.done.is_set():return
            if not self.queue.empty():
                self.scheduled=True
                self.shared.ready.put(self)
            elif self.stop.is_set():
                self.done.set()

    def candle(self,frame):
        with self.pending:
            for tap in self.taps:
                try:tap.queue.put_nowait(frame)
                except Full:tap.gap.set()

    def push(self,row):
        with self.pending:
            if self.stop.is_set():return
            if row.get('kind')=='gap':
                self.ready.clear()
                for tap in self.taps:tap.gap.set()
            try:
                if len(canonical(row))>32768:raise ValueError('Stream frame exceeds 32 KiB.')
                self.queue.put_nowait((now_ms(),row))
            except Full:
                self.fail(BufferError('Pooled queue exhausted. Resubscribe to resume.'))
            except ValueError as error:
                self.fail(error)
            with self.lock:
                self.metrics['high_water']=max(self.metrics['high_water'],self.queue.qsize())
            self.schedule()

    def start(self):
        self.writer.start()
        self.reader.start()

    def view(self):
        with self.lock:
            return dict(symbol=self.key.pine_symbol,channel=self.channel,queued=self.queue.qsize(),pooled=self.pool is not None,**self.metrics)

    def fail(self,error):
        self.stop.set()
        with self.lock:
            self.metrics.update(status='failed',error=str(error)[:512])

    def receive(self):
        try:
            for row in self.factory(self.key,self.channel,self.stop):
                if self.stop.is_set():break
                stamp=now_ms()
                if len(canonical(row))>32768:
                    raise ValueError('Stream frame exceeds 32 KiB.')
                while not self.stop.is_set():
                    try:
                        self.queue.put((stamp,row),timeout=.25)
                        break
                    except Full:
                        with self.lock:self.metrics['status']='backpressure'
                with self.lock:
                    self.metrics['high_water']=max(self.metrics['high_water'],self.queue.qsize())
            if not self.stop.is_set():
                raise OSError('Stream ended unexpectedly.')
        except Exception as error:
            if not self.stop.is_set():self.fail(error)
        finally:
            self.done.set()

    def inspect(self,row,stamp):
        if type(row) is not dict or not timestamp(row.get('time_ms')) or 'received_at' in row:
            raise ValueError('Invalid event timestamp.')
        if self.channel=='book':
            self.arrival+=1
            row['arrival']=self.arrival
        if row.get('kind')=='gap':
            self.metrics['gaps']+=1
            self.image=None
        elif self.channel=='book' and row.get('kind')=='book':
            from packages.marketdata.historical_depth import edits
            if (self.image and row.get('action')=='update' and row.get('previous') is not None
                    and self.image.get('sequence')==row['previous']):
                row['changes']=edits(self.image,row)
            self.image=row
        elif self.channel=='trades':
            identifier,item=trade(row)
            if identifier in self.seen:
                if self.seen[identifier]!=item:raise ValueError('Conflicting trade identifier.')
                self.metrics['duplicates']+=1
                return False
            # Report discontinuities without silently discarding genuine jumps.
            if self.previous and (item[1]>2*self.previous[1] or item[1]*2<self.previous[1]
                                  or item[2]>1000*self.previous[2]):
                self.metrics['outliers']+=1
            self.previous=item
            self.seen[identifier]=item
            if len(self.seen)>4096:self.seen.popitem(last=False)
        self.metrics.update(lag_ms=stamp-row['time_ms'],latest=row)
        return True

    def write(self,batch):
        valid,bad=[],[]
        with self.lock:
            for stamp,row in batch:
                self.metrics['received']+=1
                try:
                    if self.inspect(row,stamp):valid.append(row)
                except ValueError as exc:
                    bad.append(dict(time_ms=stamp,reason=str(exc),raw=row))
                    self.metrics['rejected']+=1
        # A batch cannot be visible before its last arrival.
        stamp=max(t for t,_ in batch)
        if bad:self.store.save(self.key,'quarantine_'+self.channel,tuple(bad),stamp)
        if valid:
            result=self.store.save(self.key,self.channel,tuple(valid),stamp)
            with self.lock:
                self.metrics['written']+=result['inserted']
                self.metrics['duplicates']+=result['duplicates']
                if not self.metrics['error']:self.metrics['status']='live'

    def persist(self):
        try:
            while not self.done.is_set() or not self.queue.empty():
                try:batch=[self.queue.get(timeout=.25)]
                except Empty:continue
                deadline=time.monotonic()+.2
                while len(batch)<128 and not self.done.is_set():
                    try:batch.append(self.queue.get(timeout=max(0,deadline-time.monotonic())))
                    except Empty:break
                self.write(batch)
        except Exception as exc:
            self.fail(exc)
        finally:
            with self.lock:
                if not self.metrics['error']:self.metrics['status']='stopped'

    def close(self):
        self.stop.set()
        if self.shared:
            self.schedule()
            if not self.done.wait(120):raise TimeoutError('Pooled feed did not drain.')
            with self.lock:
                if not self.metrics['error']:self.metrics['status']='stopped'
            return
        self.reader.join(15)
        self.writer.join(20)
        if self.reader.is_alive() or self.writer.is_alive():
            raise TimeoutError('Stream did not drain before deadline.')
