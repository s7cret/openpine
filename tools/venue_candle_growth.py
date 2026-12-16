"""One store of disjoint snapshots. Reopen after all writes and verify every bar."""
import argparse
import time
import tempfile
import json
from pathlib import Path

from apps.openpine.bootstrap import local_services
from packages.contracts.market import HistoryRequest,InstrumentKey
from packages.contracts.model import HistoricalBar
from packages.marketdata.history import metadata
from packages.marketdata.coverage import coverage_report
from packages.contracts.marketdata import DataQuery
from tools.history_storage_soak import peak_rss


def run(snapshots=10,n=10_000_000):
    if not 1<=snapshots<=10 or not 1<=n<=10_000_000:
        raise ValueError('Expected 1..10 snapshots and 1..10000000 bars each.')
    started=time.monotonic()
    cpu=time.process_time()
    with tempfile.TemporaryDirectory() as d:
        refs=[]
        with local_services(d) as svc:
            for offset in range(snapshots):
                key=InstrumentKey.from_pine(f'OKX:TEST{offset}-USDT-SWAP.SWAP')
                req=HistoryRequest(key,'1',0,n*60000)
                snapshot=svc.market.ingest(metadata(req),
                    (HistoricalBar(i*60000,10.,9.,12.,8.,float(i+offset*n)) for i in range(n)),
                    {'provider':'synthetic.growth'})
                refs.append((key,snapshot))
                print(json.dumps(dict(bars=n,snapshot=snapshot,seconds=time.monotonic()-started)),flush=True)
        written=time.monotonic()
        size=sum(p.stat().st_size for p in Path(d).rglob('*') if p.is_file())
        with local_services(d) as svc:
            for offset,(key,snapshot) in enumerate(refs):
                def check():
                    for i,row in enumerate(svc.market.source(snapshot).rows()):
                        assert row.time==i*60000 and row.volume==i+offset*n
                        assert (row.close,row.open,row.high,row.low)==(10.,9.,12.,8.)
                        yield row
                report=coverage_report(DataQuery(key.pine_symbol,'1',0,n*60000),check(),as_of=n*60000)
                assert report['confirmed_complete'] and report['bars']==n
        return dict(bars=n*snapshots,verified=n*snapshots,snapshots=snapshots,independent_stores=1,
                    bytes=size,write_seconds=written-started,verify_seconds=time.monotonic()-written,
                    cpu_seconds=time.process_time()-cpu,peak_rss_bytes=peak_rss())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshots',type=int,default=10)
    parser.add_argument('--bars',type=int,default=10_000_000)
    args=parser.parse_args()
    print(json.dumps(run(args.snapshots,args.bars)))
