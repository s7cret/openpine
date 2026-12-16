"""Bounded public observations. No data are published into the user's stores."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import threading
import time

from packages.contracts.market import InstrumentKey
from packages.contracts.wire import atomic_json, digest
from packages.marketdata.registry import matrix, adapter
from packages.marketdata.transport import RequestControl
from packages.marketdata.quotes import collect


def measure(action):
    start=time.monotonic()
    try:
        rows,partial=action()
        result=dict(status='PARTIAL' if partial else 'VERIFIED' if rows else 'UNVERIFIED',
                    count=len(rows),sha256=digest(rows),example=rows[0] if rows else None)
    except Exception as exc:
        reason=str(exc)[:180]
        result=dict(status='RESTRICTED' if 'HTTP 403' in reason or 'HTTP 451' in reason else 'UNAVAILABLE',
                    error=type(exc).__name__+' '+reason)
    return dict(result,observed_at=time.time_ns()//1000000,elapsed_ms=round(1000*(time.monotonic()-start)))


def live(key,channel,seconds):
    from packages.marketdata.event_stream import stream
    stop=threading.Event()
    timer=threading.Timer(seconds,stop.set)
    timer.start()
    try:
        for row in stream(key,channel,stop):
            if row.get('kind')!='gap':
                return [row],False
        return [],False
    finally:
        timer.cancel()
        stop.set()


def probe(row,options):
    key=InstrumentKey(row['exchange'],row['market'],row['sample'])
    profile=key.profile
    channels={}
    def quotes():
        nonlocal key
        answer=collect(key,RequestControl(timeout=options.timeout))
        items=answer['rows']
        if key.symbol=='SYMBOL' and items:
            key=InstrumentKey.from_pine(max(items,key=lambda r:r.get('volume') or 0)['symbol'])
        scoped=key.exchange=='deribit' or key.profile in ('okx.option','bybit.option')
        return items,answer.get('partial',False) or scoped
    channels['quotes']=measure(quotes)
    if options.catalog:
        def catalogue():
            control=RequestControl(timeout=options.timeout)
            if profile=='binance.spot':
                from packages.marketdata.catalog import binance_catalog
                from packages.marketdata.transport import DEFAULT_TRANSPORT
                items=binance_catalog(DEFAULT_TRANSPORT,control)
            else:
                items=adapter(key).discover(control)
            return [r.payload() for r in items],False
        channels['catalog']=measure(catalogue)
    if options.events and key.symbol!='SYMBOL':
        for name in row['events']:
            channels['rest.'+name]=measure(lambda:(list(adapter(key).events(name,RequestControl(timeout=min(options.timeout,35)))),False))
        for name in row['streams']:
            channels['ws.'+name]=measure(lambda:live(key,name,options.wait))
    report=dict(profile=profile,manifest_sha256=row['manifest_sha256'],symbol=key.pine_symbol,channels=channels)
    atomic_json(options.directory/(profile+'.json'),report)
    print(profile,[(k,v.get('count',v.get('error'))) for k,v in channels.items()],flush=True)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',type=Path,required=True)
    parser.add_argument('--catalog',action='store_true')
    parser.add_argument('--events',action='store_true')
    parser.add_argument('--timeout',type=int,default=55)
    parser.add_argument('--wait',type=int,default=12)
    parser.add_argument('--profile',action='append')
    options=parser.parse_args()
    if not 1<=options.timeout<=300 or not 1<=options.wait<=120:parser.error('Invalid timeout.')
    options.directory.mkdir(exist_ok=True,parents=True)
    rows=[row for row in matrix() if not options.profile or row['exchange']+'.'+row['market'] in options.profile]
    if not rows:parser.error('No matching profiles.')
    def venue(exchange):
        return [probe(r,options) for r in rows if r['exchange']==exchange]
    with ThreadPoolExecutor(max_workers=12) as pool:
        reports=[v for group in pool.map(venue,sorted({r['exchange'] for r in rows})) for v in group]
    atomic_json(options.directory/'matrix.json',reports)


if __name__=='__main__':main()
