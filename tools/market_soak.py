"""Synthetic schedule soak through the real SQLite coordinator and Parquet store."""
import argparse
import json
from pathlib import Path
import tempfile
import time

from apps.openpine.bootstrap import local_services
from apps.openpine.history_service import HistoryJobs
from packages.contracts.market import InstrumentMetadata, InstrumentKey
from packages.contracts.model import HistoricalBar
from packages.marketdata.history import HistoryPage
from tools.history_storage_soak import peak_rss


class Feed:
    def __init__(self,key):
        self.instrument=key

    def metadata(self,control):
        return InstrumentMetadata(self.instrument,'BTC','USDT','TRADING','0.01','1',1,0)

    def server_time(self,control):return time.time_ns()//1000000

    def pages(self,request,*,start,stop,as_of,control):
        control.check()
        if self.instrument.symbol=='TEST0' and not getattr(self,'dropped',False):
            self.dropped=True
            raise OSError('Synthetic network loss')
        bars=tuple(HistoricalBar(t,10.,9.,12.,8.,1.) for t in range(start,stop,60000))
        yield HistoryPage(start,stop,bars,'a'*64)


class Coordinator(HistoryJobs):
    def __init__(self,*args,**kwargs):
        self.sources={}
        super().__init__(*args,**kwargs)

    def resolve(self,key):return self.sources.setdefault(key,Feed(key))


def run(seconds,count):
    if not 1<=count<=10000 or not 1<=seconds<=86400:raise ValueError('Invalid load.')
    started=time.monotonic()
    cpu=time.process_time()
    exchanges=('bybit','okx','gate','kraken','bitget','htx','kucoin','coinbase','upbit')
    names=[exchanges[i%len(exchanges)].upper()+':TEST'+str(i) for i in range(count)]
    with tempfile.TemporaryDirectory() as root, local_services(root) as manager, Coordinator(manager) as jobs:
        jobs.scheduler.configure(dict(name='universe',symbols=names,kind='history',interval=86400,bars=2,timeframe='1'))
        jobs.scheduler.configure(dict(name='heartbeat',symbols=['BYBIT:PROBE'],interval=60,bars=5,timeframe='1',priority=9))
        high=0
        last=started-60
        reads=[]
        while True:
            if jobs.fatal:raise RuntimeError(jobs.fatal)
            now=time.monotonic()
            plans={p['name']:p for p in jobs.scheduler.list()}
            group=plans['universe']
            pulse=plans['heartbeat']
            high=max(high,sum(len(p['active']) for p in plans.values()))
            if group['failed'] or pulse['failed'] or high>24:raise RuntimeError(str(group['last_error'] or pulse['last_error']))
            if now-last>=60 or group['cycles'] and now-started>=seconds:
                last=now
                if pulse['recent']:
                    task=jobs.status(pulse['recent'][-1]['task'])
                    mark=time.monotonic()
                    assert len(list(manager.market.source(task['snapshot_id']).rows()))==5
                    reads.append(time.monotonic()-mark)
                print(json.dumps(dict(elapsed=now-started,processed=group['completed'],cycles=pulse['cycles'],
                      queue_peak=high,peak_rss=peak_rss(),cpu_seconds=time.process_time()-cpu,
                      max_read_ms=max(reads,default=0)*1000)),flush=True)
            if group['cycles'] and pulse['cycles'] and now-started>=seconds:break
            if now-started>max(3600,seconds+1800):raise TimeoutError('Schedule made insufficient progress.')
            time.sleep(2)
        assert group['completed']==count and pulse['cycles']>=max(1,seconds//90)
        assert sum(len(f.instrument.symbol)>0 for f in jobs.sources.values())==count+1
        assert manager.db.execute("SELECT COUNT(*) FROM data_tasks WHERE status='failed'")[0][0]==1
        files=[p.stat().st_size for p in Path(root).rglob('*') if p.is_file()]
        print(json.dumps(dict(status='passed',instruments=count,cycles=pulse['cycles'],files=len(files),
                              bytes=sum(files),elapsed=time.monotonic()-started)),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--seconds',type=int,default=21600)
    parser.add_argument('--count',type=int,default=10000)
    opts=parser.parse_args()
    run(opts.seconds,opts.count)
