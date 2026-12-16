"""Synthetic event growth proof using the public importer and a cold full Parquet scan."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from shutil import disk_usage
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from tools.history_storage_soak import peak_rss

from packages.contracts.market import InstrumentKey
from packages.contracts.wire import atomic_json
from packages.storage.columnar import connection
from packages.storage.venue_events import EventStore, MAX_ROWS, _partition, _paths


def _shard(task):
    start, count, directory, quota = task
    with TemporaryDirectory(prefix="shard-", dir=directory) as temp:
        key = InstrumentKey("binance", "spot", "BTCUSDT")
        store = EventStore(temp, quota_bytes=quota)
        before = time.monotonic()
        def batches():
            for offset in range(start, start + count, MAX_ROWS):
                rows = tuple({"time_ms": i, "quantity": i % 101 + 1}
                             for i in range(offset, min(offset + MAX_ROWS, start + count)))
                yield rows, rows[-1]["time_ms"] + 1
        receipts = store.save_many(key, "trades", batches())
        assert sum(r["inserted"] for r in receipts) == count
        return verify(count, temp, time.monotonic() - before, start=start, quota=quota)


def run(count, directory, workers=1):
    if not 1 <= workers <= 16:
        raise ValueError("Expected 1..16 workers.")
    if not 1 <= count <= 500_000_000:
        raise ValueError('Expected 1..500000000 observations.')
    directory.mkdir(exist_ok=True, parents=True)
    key = InstrumentKey('binance', 'spot', 'BTCUSDT')
    started = time.monotonic()
    cpu = time.process_time()
    quota = 60 * 1024**3 if count > 100_000_000 else 12 * 1024**3
    if disk_usage(directory).free < min(count * 128, quota) + 2 * 1024**3:
        raise OSError("Insufficient free space for venue growth proof.")
    if workers > 1:
        size = MAX_ROWS * 100
        tasks = [(i, min(size, count-i), directory, quota//workers) for i in range(0, count, size)]
        totals = dict(events=0, verified=0, blocks=0, bytes=0, write_seconds=0, verify_seconds=0)
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for report in pool.map(_shard, tasks):
                for name in totals:
                    totals[name] += report[name]
                print(f"Verified {totals['verified']} observations", flush=True)
        assert totals["verified"] == count
        result = dict(**totals, workers=workers, independent_stores=len(tasks), quota_bytes=quota,
                      batch_size=MAX_ROWS, elapsed_seconds=time.monotonic()-started)
        atomic_json(directory / "venue-growth.json", result)
        return result
    with TemporaryDirectory(prefix='synthetic-', dir=directory) as temp:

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
        result = verify(count, temp, written - started, quota=quota)
        summary = store.summary()
        assert summary['bytes']==result['bytes'] and summary['blocks']==result['blocks']
        result.update(workers=1, independent_stores=1, elapsed_seconds=time.monotonic()-started,
                      cpu_seconds=time.process_time()-cpu,peak_rss_bytes=peak_rss(),
                      index_bytes=(store.root/'index.sqlite3').stat().st_size)
    atomic_json(directory / 'venue-growth.json', result)
    return result


def verify(count, temp, write_seconds, *, start=0, quota=12 * 1024**3):
    end = start + count
    key = InstrumentKey('binance', 'spot', 'BTCUSDT')
    written = time.monotonic()
    store = EventStore(temp, quota_bytes=quota)
    folder = store.root / _partition(key, 'trades')
    paths = list(_paths(folder, start, end))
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
            """, [end, MAX_ROWS, MAX_ROWS, group]).fetchall()
            assert len(rows) == len(group)
            for filename, total, unique, first, last, valid in rows:
                assert start <= first <= last < end and first % MAX_ROWS == 0
                assert total == unique == valid == last-first+1 == min(MAX_ROWS, end-first)
                assert Path(filename).name.startswith(f'{first}_{last}_')
                offsets.add(first)
                verified += valid
    assert verified == count and offsets == set(range(start, end, MAX_ROWS))
    sampled = time.monotonic()
    samples = store.read(key, 'trades', end-1, end)
    assert samples == [dict(time_ms=end-1, quantity=(end-1)%101+1, received_at=end)]
    result = dict(events=count, verified=verified, blocks=len(paths),tail_read_seconds=time.monotonic()-sampled,
                  bytes=sum(Path(p).stat().st_size for p in paths),
                  write_seconds=write_seconds, verify_seconds=time.monotonic()-written,
                  batch_size=MAX_ROWS, quota_bytes=quota)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--events', type=int, default=100000000)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    print(json.dumps(run(args.events, args.directory, args.workers)))
