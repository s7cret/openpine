"""One 100k-symbol market with a second revision and a real reopen."""
import json
from tempfile import TemporaryDirectory
import time

from apps.openpine.bootstrap import local_services
from packages.contracts.market import InstrumentKey,InstrumentMetadata
from packages.storage.market import MarketRepository
from packages.storage.instrument_catalog import page


def scan(repo,when):
    after=''
    expected=0
    while True:
        batch=page(repo,profile='binance.spot',after=after,as_of=when,limit=1000,trading=True)
        for row in batch['rows']:
            assert row['symbol']==f'BINANCE:LOAD{expected:06d}USDT'
            assert row['observed_at']==when
            expected+=1
        if not batch['next']:return expected
        after=batch['next']


def run(count=100000):
    def generate(n,t):
        for i in range(n):
            key=InstrumentKey('binance','spot',f'LOAD{i:06d}USDT')
            yield InstrumentMetadata(key,f'LOAD{i:06d}','USDT','TRADING','0.01','1',t)
    t=time.monotonic()
    with TemporaryDirectory() as root:
        with local_services(root) as services:
            repo=MarketRepository(services.db)
            repo.replace_instruments(generate(count,100))
            repo.replace_instruments(generate(count-1,200))
        written=time.monotonic()
        with local_services(root) as services:
            repo=MarketRepository(services.db)
            old,current=scan(repo,100),scan(repo,200)
            assert old==count and current==count-1
            assert not page(repo,as_of=99,limit=1)['rows']
        return dict(instruments=count,old=old,current=current,write_seconds=written-t,
                    verify_seconds=time.monotonic()-written)


if __name__=='__main__':print(json.dumps(run()))
