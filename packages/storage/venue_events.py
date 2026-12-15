"""Immutable venue batches, scoped by instrument and channel; retain observed revisions."""

import hashlib
import os
from pathlib import Path
import re
import tempfile

from packages.contracts.disk import StorageQuota
from packages.contracts.market import InstrumentKey, timestamp
from packages.contracts.wire import canonical, digest, loads
from .columnar import connection, quoted
from .lease import Lease
from .objects import file_hash, sync_directory

MAX_ROWS = 10000
MAX_BYTES = 8 * 1024**2


def _partition(key, channel):
    if type(key) is not InstrumentKey or type(channel) is not str or not re.fullmatch('[a-z][a-z0-9_]{0,47}', channel):
        raise ValueError('Invalid event stream.')
    return digest(['venue-events.1', key.key, channel])


def _encode(rows):
    if type(rows) is not tuple or len(rows) > MAX_ROWS:
        raise ValueError('Invalid venue batch.')
    records, total = {}, 0
    for row in rows:
        if type(row) is not dict or not timestamp(row.get('time_ms')) or 'received_at' in row:
            raise ValueError('Invalid venue event.')
        payload = canonical(row)
        total += len(payload)
        if len(payload) > 256 * 1024 or total > MAX_BYTES:
            raise ValueError('Oversized venue event batch.')
        records[hashlib.sha256(payload).hexdigest()] = (row['time_ms'], payload.decode('utf-8'))
    return records


def _paths(folder, start, stop):
    for path in sorted(folder.glob('*.parquet')):
        first, last, sha = path.stem.split('_')
        if int(first) < stop and start <= int(last):
            if file_hash(path) != sha:
                raise ValueError('Venue event block hash mismatch.')
            yield str(path)


class EventStore:
    """A full store rejects writes without evicting data a replay might need."""

    def __init__(self, root, *, quota_bytes=1024**3):
        if type(quota_bytes) is not int or quota_bytes <= 0:
            raise ValueError('Invalid venue event quota.')
        self.root, self.quota_bytes = Path(root) / 'venue-events', quota_bytes
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, key, channel, rows, received_at):
        folder = self.root / _partition(key, channel)
        if not timestamp(received_at):
            raise ValueError('Invalid observation timestamp.')
        records = _encode(rows)
        receipt = dict(instrument=key.key, channel=channel, received_at=received_at,
                       inserted=0, duplicates=len(rows), sha256=None)
        if not records:
            return receipt
        with Lease(self.root / '.publication.lock', wait_seconds=15), connection() as db:
            folder.mkdir(exist_ok=True)
            sync_directory(self.root)
            times, payloads = zip(*records.values())
            db.execute('CREATE TABLE incoming AS SELECT unnest(?::BIGINT[]) AS time_ms, '
                       'unnest(?::VARCHAR[]) AS payload, unnest(?::VARCHAR[]) AS event_id, '
                       '?::BIGINT AS received_at', [list(times), list(payloads), list(records), received_at])
            # Compare entire event payloads, retaining same-timestamp trades and later corrections.
            for path in _paths(folder, min(times), max(times)+1):
                db.execute('DELETE FROM incoming WHERE event_id IN '
                           '(SELECT event_id FROM read_parquet(?))', [path])
            count, first, last = db.execute('SELECT count(*), min(time_ms), max(time_ms) FROM incoming').fetchone()
            if not count:
                return receipt
            with tempfile.TemporaryDirectory(dir=self.root) as scratch:
                temp = Path(scratch) / 'block.tmp'
                db.execute(f'COPY (SELECT * FROM incoming ORDER BY time_ms,event_id) TO {quoted(temp)} '
                           '(FORMAT PARQUET, COMPRESSION ZSTD)')
                used = sum(p.stat().st_size for p in self.root.glob('*/*.parquet'))
                if used + temp.stat().st_size > self.quota_bytes:
                    raise StorageQuota()
                sha = file_hash(temp)
                with temp.open('r+b') as handle:
                    os.fsync(handle.fileno())
                os.replace(temp, folder / f'{first}_{last}_{sha}.parquet')
                sync_directory(folder)
            receipt.update(inserted=count, duplicates=len(rows)-count, sha256=sha)
            return receipt

    def read(self, key, channel, start_ms, stop_ms, limit=1000, *, as_of=2**63-1):
        folder = self.root / _partition(key, channel)
        if (not timestamp(start_ms) or type(stop_ms) is not int or not start_ms < stop_ms <= 2**63
                or type(limit) is not int or not 1 <= limit <= MAX_ROWS or not timestamp(as_of)):
            raise ValueError('Invalid venue event range.')
        paths = list(_paths(folder, start_ms, stop_ms))
        if not paths:
            return []
        rows, total = [], 0
        with connection() as db:
            cursor = db.execute('SELECT payload,received_at FROM read_parquet(?) WHERE time_ms>=? AND time_ms<? '
                                'AND received_at<=? ORDER BY time_ms,event_id LIMIT ?',
                                [paths, start_ms, stop_ms, as_of, limit])
            while batch := cursor.fetchmany(16):
                for payload, received in batch:
                    total += len(payload.encode('utf-8'))
                    if total > MAX_BYTES:
                        raise ValueError('Reduce venue event range or limit.')
                    rows.append(dict(loads(payload), received_at=received))
        return rows
