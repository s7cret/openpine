"""Measure real HTTP candle reads from an isolated Parquet snapshot."""
import argparse
import json
import os
import platform
import statistics
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from apps.ui.server import Server
from packages.contracts import HistoricalBar
from packages.contracts.wire import atomic_json
from packages.execution.resources import resident_bytes


def candles(count):
    for i in range(count):
        price = float(10 + i % 101)
        yield HistoricalBar(i * 60000, price, price, price + 1, price - 1, float(i + 1))


def run(count, directory):
    metadata = dict(context_id="terminal.fixed", symbol="TEST:TERMINAL", timeframe="1",
                    bar_schema="openpine.historical-bars.2")
    with Server(("127.0.0.1", 0), directory) as server:
        started = time.monotonic()
        snapshot = server.store.ingest(metadata, candles(count), {"provider": "terminal.fixed.1"})
        ingest_seconds = time.monotonic() - started
        print(f"Ingested {count:,} rows in {ingest_seconds:.2f}s", flush=True)
        base = f"http://127.0.0.1:{server.server_port}/api/datasets/{snapshot}/chart"
        stop = threading.Event()
        baseline = resident_bytes(os.getpid())
        peak = baseline

        def sample():
            nonlocal peak
            while not stop.wait(.01):
                peak = max(peak, resident_bytes(os.getpid()))

        sampler = threading.Thread(target=sample, daemon=True)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        sampler.start()
        windows = []
        try:
            for start in [0, count - 2000, count // 2 - 1000, 99000, count - 1, 0, count - 2000]:
                started = time.monotonic()
                with urllib.request.urlopen(f"{base}?start={start}&limit=2000", timeout=60) as response:
                    raw = response.read()
                page = json.loads(raw)
                elapsed = time.monotonic() - started
                expected = min(count - start, 2000)
                if (page["total"], page["snapshot_id"], page["start"], len(page["bars"])) != (
                        count, snapshot, start, expected):
                    raise AssertionError(f"Incorrect window at {start}")
                for index, bar in enumerate(page["bars"], start):
                    price = float(10 + index % 101)
                    if bar != dict(time=index * 60000, open=price, close=price,
                                   high=price + 1, low=price - 1, volume=float(index + 1)):
                        raise AssertionError(f"Unexpected candle {index}: {bar}")
                windows.append(dict(start=start, count=expected, bytes=len(raw), ms=round(elapsed * 1000, 2)))
        finally:
            stop.set()
            sampler.join()
            server.shutdown()
            worker.join()
        return dict(status="passed", python=platform.python_version(), bars=count, snapshot=snapshot,
                    scope="Loopback dataset HTTP reads including JSON decode. Server and client share a process. "
                          "RSS sampled every 10 ms after ingestion. No Pine execution or browser paint.",
                    ingest_seconds=round(ingest_seconds, 2), windows=windows,
                    median_full_window_ms=statistics.median(w["ms"] for w in windows if w["count"] == 2000),
                    baseline_rss_bytes=baseline, sampled_peak_rss_bytes=peak)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bars", type=int, default=10_000_000)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not 101_000 <= args.bars <= 10_000_000:
        parser.error("Use 101000..10000000 bars.")
    with tempfile.TemporaryDirectory(prefix="terminal-growth-") as directory:
        report = run(args.bars, directory)
    if args.output:
        atomic_json(args.output, report)
    print(json.dumps(report))


if __name__ == "__main__":
    main()
