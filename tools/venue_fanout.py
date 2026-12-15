"""Bounded synthetic fan-out, persisted and verified after a fresh coordinator start."""
import json
import tempfile
import threading
import time
from apps.openpine.bootstrap import local_services
from apps.openpine.event_hub import EventHub
from apps.openpine.history_service import HistoryJobs
from packages.contracts.market import InstrumentKey


def main():
    barrier=threading.Barrier(100,timeout=60)
    def stream(key,channel,stop):
        barrier.wait()
        for i in range(100):
            yield dict(time_ms=i,trade_id=str(i),price=str(i+1),quantity='1',side='buy')
        stop.wait(180)
    keys=[InstrumentKey('binance','spot','TEST'+str(i)) for i in range(100)]
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as root:
        with local_services(root) as manager, HistoryJobs(manager,start=False) as history:
            hub=EventHub(history,factory=stream)
            try:
                for key in keys:
                    for _ in range(2):hub.subscribe(key,'trades')
                while True:
                    views=hub.status()
                    assert len(views)==100 and all(v['subscribers']==2 for v in views)
                    errors=[v['error'] for v in views if v['error']]
                    if errors:raise RuntimeError(errors)
                    if all(v['written']==100 for v in views):break
                    if time.monotonic()-start>180:raise TimeoutError('Incomplete stream fan-out.')
                    time.sleep(.25)
            finally:hub.close()
        with local_services(root) as manager, HistoryJobs(manager,start=False) as history:
            for key in keys:
                data=history.event_store().read(key,'trades',0,100)
                assert [int(r['price']) for r in data]==list(range(1,101))
    print(json.dumps(dict(instruments=len(keys),subscriptions=200,events=10000,
          max_queue=max(v['high_water'] for v in views),seconds=time.monotonic()-start)))


if __name__=='__main__':main()
