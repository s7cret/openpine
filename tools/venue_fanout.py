"""Loopback WebSocket fan-out with synthetic Binance frames and cold store verification."""
import json
import tempfile
import threading
import time

from websockets.sync.client import connect
from websockets.sync.server import serve

from apps.openpine.bootstrap import local_services
from apps.openpine.event_hub import EventHub
from apps.openpine.history_service import HistoryJobs
from packages.contracts.market import InstrumentKey
from tools.history_storage_soak import peak_rss


def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--instruments',type=int,default=1000,choices=range(50,1001,50))
    options=parser.parse_args()
    size=options.instruments
    sockets = []
    release = threading.Event()

    def produce(ws):
        sockets.append(ws)
        names = []
        while len(names) < 50:
            message = json.loads(ws.recv(timeout=90))
            assert message['method'] == 'SUBSCRIBE'
            names.extend(p.removesuffix('@trade').upper() for p in message['params'])
            ws.send(json.dumps(dict(id=message['id'], result=None)))
        assert len(set(names)) == len(names) == 50
        assert release.wait(90)
        for i in range(100):
            for name in names:
                ws.send(json.dumps(dict(e='trade', s=name, t=i, T=i, p=str(i+1), q='1', m=False)))
        for _ in ws:
            raise AssertionError('Unexpected command.')

    def connector(url, **options):
        assert url == 'wss://stream.binance.com:9443/ws'
        return connect(f'ws://127.0.0.1:{port}', proxy=None, **options)

    keys = [InstrumentKey('binance', 'spot', 'TEST'+str(i)) for i in range(size)]
    start = time.monotonic()
    cpu = time.process_time()
    with tempfile.TemporaryDirectory() as root:
        with serve(produce, '127.0.0.1', 0, compression=None) as server:
            port = server.socket.getsockname()[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            with local_services(root) as manager, HistoryJobs(manager, start=False) as history:
                hub = EventHub(history, connector=connector)
                try:
                    for key in keys:
                        for _ in range(20):
                            hub.subscribe(key, 'trades')
                    peak_threads = 0
                    while True:
                        peak_threads = max(peak_threads, threading.active_count())
                        views = hub.status()
                        assert len(views) == size and all(v['subscribers'] == 20 for v in views)
                        errors = [v for v in views if v['error'] or v['gaps']]
                        if errors:
                            raise RuntimeError(errors[0])
                        if len(sockets) == size//50:
                            release.set()
                        if all(v['written'] == 100 for v in views):
                            break
                        if time.monotonic()-start > 900:
                            raise TimeoutError('Incomplete stream fan-out.')
                        time.sleep(.25)
                    assert len(sockets) == size//50
                    live = time.monotonic()-start
                finally:
                    release.set()
                    hub.close()
        thread.join(5)
        with local_services(root) as manager, HistoryJobs(manager, start=False) as history:
            store = history.event_store()
            for key in keys:
                data = store.read(key, 'trades', 0, 100)
                assert [int(r['price']) for r in data] == list(range(1, 101))
            size = sum(p.stat().st_size for p in store.root.glob('*/*.parquet'))
    print(json.dumps(dict(instruments=len(keys), subscriptions=len(keys)*20, events=len(keys)*100,
                          sockets=len(sockets), max_queue=max(v['high_water'] for v in views),
                          peak_rss_bytes=peak_rss(), sampled_threads=peak_threads,
                          cpu_seconds=time.process_time()-cpu, parquet_bytes=size,
                          live_seconds=live, seconds=time.monotonic()-start)))


if __name__ == '__main__':
    main()
