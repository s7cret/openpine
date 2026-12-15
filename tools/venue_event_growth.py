"""Synthetic event growth proof using the public importer and a cold full Parquet scan."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time

from packages.contracts.market import InstrumentKey
from packages.contracts.wire import atomic_json
from packages.storage.columnar import connection
from packages.storage.venue_events import EventStore, MAX_ROWS, _partition, _paths


def run(count, directory):
    if not 1 <= count <= 100_000_000:
        raise ValueError('Expected 1..100000000 observations.')
    directory.mkdir(exist_ok=True, parents=True)
    key = InstrumentKey('binance', 'spot', 'BTCUSDT')
    started = time.monotonic()
    with TemporaryDirectory(prefix='synthetic-', dir=directory) as temp:
        quota = 12 * 1024**3
        store = EventStore(temp, quota_bytes=quota)
        size = MAX_ROWS * 100
        for start in range(0, count, size):
            stop = min(start + size, count)
            def batches():
                for offset in range(start, stop, MAX_ROWS):
                    rows = tuple({'time_ms': i, 'quantity': i % 101 + 1}
                                 for i in range(offset, min(offset + MAX_ROWS, stop)))
                    yield rows, rows[-1]['time_ms'] + 1
            receipts = store.save_many(key, 'trades', batches())
            assert sum(r['inserted'] for r in receipts) == stop - start
            if stop % size == 0:
                print(f'Published {stop} observations', flush=True)
        written = time.monotonic()
        result = verify(count, temp, written - started)
    atomic_json(directory / 'venue-growth.json', result)
    return result


def verify(count, temp, write_seconds):
    quota = 12 * 1024**3
    key = InstrumentKey('binance', 'spot', 'BTCUSDT')
    written = time.monotonic()
    store = EventStore(temp, quota_bytes=quota)
    folder = store.root / _partition(key, 'trades')
    paths = list(_paths(folder, 0, count))
    assert len(paths) == (count + MAX_ROWS - 1) // MAX_ROWS
    verified, offsets = 0, set()
    with connection() as db:
        for index in range(0, len(paths), 10):
            group = paths[index:index+10]
            rows = db.execute("""
                SELECT filename, count(*), count(distinct time_ms), min(time_ms), max(time_ms),
                       count(*) FILTER (WHERE event_id=sha256(payload) AND
                        payload=concat('{"quantity":',time_ms%101+1,',"time_ms":',time_ms,'}') AND
                        received_at=least(?::BIGINT, (time_ms//?+1)*?))
                FROM read_parquet(?,filename=true) GROUP BY filename
            """, [count, MAX_ROWS, MAX_ROWS, group]).fetchall()
            assert len(rows) == len(group)
            for filename, total, unique, first, last, valid in rows:
                assert 0 <= first <= last < count and first % MAX_ROWS == 0
                assert total == unique == valid == last-first+1 == min(MAX_ROWS, count-first)
                assert Path(filename).name.startswith(f'{first}_{last}_')
                offsets.add(first)
                verified += valid
    assert verified == count and offsets == set(range(0, count, MAX_ROWS))
    samples = store.read(key, 'trades', count-1, count)
    assert samples == [dict(time_ms=count-1, quantity=(count-1)%101+1, received_at=count)]
    result = dict(events=count, verified=verified, blocks=len(paths),
                  bytes=sum(Path(p).stat().st_size for p in paths),
                  write_seconds=write_seconds, verify_seconds=time.monotonic()-written,
                  batch_size=MAX_ROWS, quota_bytes=quota)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--events', type=int, default=100000000)
    args = parser.parse_args()
    print(json.dumps(run(args.events, args.directory)))
