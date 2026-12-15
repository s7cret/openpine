"""Five disjoint 10M snapshots in one store, verify all rows after reopen."""
import time,tempfile,json
from apps.openpine.bootstrap import local_services
from packages.contracts.market import HistoryRequest,InstrumentKey
from packages.contracts.model import HistoricalBar
from packages.marketdata.history import metadata
from packages.marketdata.coverage import coverage_report
from packages.contracts.marketdata import DataQuery


def main():
    n=10_000_000
    with tempfile.TemporaryDirectory() as d:
        for offset in range(5):
            t=time.monotonic()
            key=InstrumentKey.from_pine(f'OKX:TEST{offset}-USDT-SWAP.SWAP')
            req=HistoryRequest(key,'1',0,n*60000)
            with local_services(d) as svc:
                snapshot=svc.market.ingest(metadata(req),(HistoricalBar(i*60000,10.,9.,12.,8.,float(i+offset*n)) for i in range(n)),{'provider':'synthetic.growth'})
            with local_services(d) as svc:
                def check():
                    for i,row in enumerate(svc.market.source(snapshot).rows()):
                        assert row.time==i*60000 and row.volume==i+offset*n
                        yield row
                report=coverage_report(DataQuery(key.pine_symbol,'1',0,n*60000),check(),as_of=n*60000)
                assert report['confirmed_complete'] and report['bars']==n
                print(json.dumps(dict(bars=n,snapshot=snapshot,seconds=time.monotonic()-t)),flush=True)


if __name__=='__main__':main()
