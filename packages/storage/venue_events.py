"""Bounded event partitions, ordered by exchange time and protected by observation time."""
import hashlib
import os
from pathlib import Path
import re
import tempfile

from packages.contracts.disk import StorageQuota
from packages.contracts.market import InstrumentKey, timestamp
from packages.contracts.wire import atomic_json, canonical, digest, loads, read_json
from .columnar import connection, quoted
from .disk import guard
from .event_index import opened, directory
from .lease import Lease
from .objects import file_hash, sync_directory

MAX_ROWS = 10000
MAX_BYTES = 8 * 1024**2
BLOCK = re.compile(r'([0-9]{1,19})_([0-9]{1,19})_([0-9a-f]{64})[.]parquet')
END = 2**63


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


def _range(path):
    match = BLOCK.fullmatch(path.name)
    if not match or path.resolve() != path or not 0 <= int(match[1]) <= int(match[2]) < END:
        raise ValueError('Invalid venue event block.')
    return int(match[1]), int(match[2]), path


def _verified(path):
    if file_hash(path) != path.stem.split('_')[2]:
        raise ValueError('Venue event block hash mismatch.')
    return str(path)


def _paths(folder, start, stop):
    for path in sorted(folder.glob('*.parquet')):
        first, last, _ = _range(path)
        if first < stop and start <= last:
            yield _verified(path)


def _publish(db, folder, query, first, last, budget, *, retire=()):
    guard(folder, MAX_BYTES * 2)
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        temp = Path(scratch) / 'block.tmp'
        db.execute(f'COPY ({query}) TO {quoted(temp)} (FORMAT PARQUET, COMPRESSION ZSTD)')
        if temp.stat().st_size > budget:
            raise StorageQuota()
        sha = file_hash(temp)
        target = folder / f'{first}_{last}_{sha}.parquet'
        with temp.open('r+b') as handle:
            os.fsync(handle.fileno())
        if retire:
            atomic_json(folder / '.merge.json', {'target': target.name, 'sources': [p.name for p in retire]})
            sync_directory(folder)
        os.replace(temp, target)
        sync_directory(folder)
        if retire:
            recover(folder)
        return target


def recover(folder):
    """The new file's atomic rename commits a merge. Until then all sources stay visible."""
    marker = folder / '.merge.json'
    if not marker.exists():
        return
    plan = read_json(marker)
    names = [plan['target'], *plan['sources']]
    if any(type(n) is not str or not BLOCK.fullmatch(n) for n in names):
        raise ValueError('Invalid venue merge manifest.')
    target = folder / names[0]
    if target.exists():
        start, stop, _ = _range(target)
        _verified(target)
        for name in names[1:]:
            path = folder / name
            first, last, _ = _range(path)
            if first < start or last > stop:
                raise ValueError('Merge source outside committed range.')
            if path != target:
                path.unlink(missing_ok=True)
        sync_directory(folder)
    marker.unlink()
    sync_directory(folder)


def _interval(start, stop):
    if not timestamp(start) or type(stop) is not int or not start < stop <= END:
        raise ValueError('Invalid venue event range.')


def _policy(folder):
    path = folder / 'policy.json'
    if not path.exists():
        return dict(retention_ms=None, quota_bytes=None, protected=[])
    policy = read_json(path)
    if (type(policy) is not dict or set(policy) != {'retention_ms', 'quota_bytes', 'protected'}
            or type(policy['protected']) is not list or len(policy['protected']) > 4096):
        raise ValueError('Invalid venue policy.')
    for field in ('retention_ms', 'quota_bytes'):
        amount = policy[field]
        if amount is not None and (not timestamp(amount) or not amount):
            raise ValueError('Invalid venue policy limit.')
    for pin in policy['protected']:
        _interval(pin['start_ms'], pin['stop_ms'])
        _reference(pin['reference'])
    return policy


def _reference(value):
    if type(value) is not str or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', value):
        raise ValueError('Invalid protected reference.')


def _report(folder, policy, index):
    size,count=index.usage(folder.name)
    return dict(**policy, blocks=count, bytes=size)


class EventStore:
    """A full store rejects writes without evicting data a replay might need."""

    def __init__(self, root, *, quota_bytes=1024**3):
        if type(quota_bytes) is not int or quota_bytes <= 0:
            raise ValueError('Invalid venue event quota.')
        self.root, self.quota_bytes = Path(root).resolve() / 'venue-events', quota_bytes
        if self.root.resolve() != self.root:
            raise ValueError('Invalid event store path.')
        self.root.mkdir(parents=True, exist_ok=True)

    def _lock(self):
        return Lease(self.root / '.publication.lock', wait_seconds=15)

    def _folder(self, key, channel):
        folder = self.root / _partition(key, channel)
        if folder.resolve() != folder:
            raise ValueError('Invalid event stream path.')
        recover(folder)
        return folder

    def save(self, key, channel, rows, received_at):
        return self.save_many(key, channel, ((rows, received_at),))[0]

    def save_many(self, key, channel, batches):
        """Use one writer for bounded import chunks. Each published batch is independently durable."""
        with connection() as db, self._lock(), opened(self.root) as index:
            folder = self._folder(key, channel)
            folder.mkdir(exist_ok=True)
            sync_directory(self.root)
            policy = _policy(folder)
            last_seen = index.db.execute('SELECT max(last) FROM blocks WHERE stream=?',(folder.name,)).fetchone()[0]
            if last_seen is None:last_seen=-1
            used = index.usage()[0]
            budget = self.quota_bytes - used
            if policy['quota_bytes'] is not None:
                budget = min(budget, policy['quota_bytes'] - index.usage(folder.name)[0])
            receipts = []
            with index.writing(folder):
                for rows, received_at in batches:
                    if not timestamp(received_at) or len(receipts) >= 128:
                        raise ValueError('Invalid observation timestamp or too many import batches.')
                    records = _encode(rows)
                    receipt = dict(instrument=key.key, channel=channel, received_at=received_at,
                                   inserted=0, duplicates=len(rows), sha256=None)
                    receipts.append(receipt)
                    if not records:
                        continue
                    times, payloads = zip(*records.values())
                    db.execute('CREATE OR REPLACE TABLE incoming AS SELECT unnest(?::BIGINT[]) AS time_ms, '
                               'unnest(?::VARCHAR[]) AS payload, unnest(?::VARCHAR[]) AS event_id, '
                               '?::BIGINT AS received_at', [list(times), list(payloads), list(records), received_at])
                    low, high = min(times), max(times)
                    if low <= last_seen:
                        for _, _, path in index.blocks(folder,low,high+1):
                            db.execute('DELETE FROM incoming WHERE event_id IN '
                                           '(SELECT event_id FROM read_parquet(?))', [_verified(path)])
                    count, first, last = db.execute('SELECT count(*), min(time_ms), max(time_ms) FROM incoming').fetchone()
                    if not count:
                        continue
                    target = _publish(db, folder, 'SELECT * FROM incoming ORDER BY time_ms,event_id',
                                      first, last, budget)
                    budget -= target.stat().st_size
                    last_seen = max(last_seen, last)
                    index.add(target)
                    receipt.update(inserted=count, duplicates=len(rows)-count, sha256=target.stem.split('_')[2])
            return receipts

    def read(self, key, channel, start_ms, stop_ms, limit=1000, *, as_of=END-1):
        _interval(start_ms, stop_ms)
        if type(limit) is not int or not 1 <= limit <= MAX_ROWS or not timestamp(as_of):
            raise ValueError('Invalid venue event range.')
        from itertools import islice
        from heapq import merge
        rows=[]
        with self._lock(), connection() as db, opened(self.root) as index:
            folder = self._folder(key, channel)
            # Later ranges can stop contributing only after every boundary tie
            # has been considered. Avoid opening a whole tape for its first page.
            blocks=index.blocks(folder,start_ms,stop_ms)
            while chunk:=list(islice(blocks,8)):
                if len(rows)==limit and chunk[0][0]>rows[-1][0]:
                    break
                paths=[_verified(path) for _,_,path in chunk]
                cursor=db.execute('SELECT time_ms,event_id,payload,received_at FROM read_parquet(?) '
                                  'WHERE time_ms>=? AND time_ms<? AND received_at<=? '
                                  'ORDER BY time_ms,event_id LIMIT ?',
                                  [paths,start_ms,stop_ms,as_of,limit])
                def incoming():
                    while batch:=cursor.fetchmany(16):
                        yield from batch
                selected=[]
                total=0
                for item in islice(merge(rows,incoming()),limit):
                    total+=len(item[2].encode('utf-8'))
                    if total>MAX_BYTES:
                        raise ValueError('Reduce venue event range or limit.')
                    selected.append(item)
                rows=selected
        return [dict(loads(payload),received_at=received) for _,_,payload,received in rows]

    def policy(self, key, channel):
        with self._lock(), opened(self.root) as index:
            folder = self._folder(key, channel)
            return _report(folder, _policy(folder),index)

    def _configure(self, key, channel, change):
        with self._lock(), opened(self.root) as index:
            folder = self._folder(key, channel)
            policy = _policy(folder)
            change(policy)
            folder.mkdir(exist_ok=True)
            sync_directory(self.root)
            atomic_json(folder / 'policy.json', policy)
            sync_directory(folder)
            return _report(folder, policy,index)

    def configure(self, key, channel, *, quota_bytes=None, retention_ms=None):
        for value in (quota_bytes, retention_ms):
            if value is not None and (not timestamp(value) or not value):
                raise ValueError('Quota and retention must be positive integers or null.')
        if quota_bytes is not None and quota_bytes > self.quota_bytes:
            raise ValueError('Stream quota exceeds the total event budget.')
        return self._configure(key, channel, lambda p: p.update(quota_bytes=quota_bytes, retention_ms=retention_ms))

    def protect(self, key, channel, reference, start_ms, stop_ms):
        _interval(start_ms, stop_ms)
        _reference(reference)
        def pin(policy):
            pins = policy['protected']
            row = dict(reference=reference, start_ms=start_ms, stop_ms=stop_ms)
            if row in pins:
                return
            if len(pins) >= 4096 or any(p['reference'] == reference for p in pins):
                raise ValueError('Protected reference conflict or limit exceeded.')
            pins.append(row)
        return self._configure(key, channel, pin)

    def unprotect(self, key, channel, reference):
        _reference(reference)
        def drop(policy):
            policy['protected'] = [p for p in policy['protected'] if p['reference'] != reference]
        return self._configure(key, channel, drop)

    def expire(self, key, channel, *, now_ms, apply=False):
        """Conservative whole-block retention; age starts after receipt and event time."""
        if not timestamp(now_ms) or type(apply) is not bool:
            raise ValueError('Invalid retention request.')
        with self._lock(), opened(self.root) as index:
            folder = self._folder(key, channel)
            policy = _policy(folder)
            cutoff = now_ms - policy['retention_ms'] if policy['retention_ms'] else None
            candidates = []
            if cutoff is not None and cutoff > 0:
                with connection() as db:
                    for start,last,path in index.blocks(folder,0,cutoff):
                        if last >= cutoff or any(pin['start_ms'] <= last and pin['stop_ms'] > start
                                                 for pin in policy['protected']):
                            continue
                        observed, = db.execute('SELECT max(received_at) FROM read_parquet(?)',
                                               [_verified(path)]).fetchone()
                        if observed < cutoff:
                            candidates.append(path)
            size = sum(path.stat().st_size for path in candidates)
            if apply and candidates:
                with index.writing(folder):
                    for path in candidates:
                        path.unlink()
                    sync_directory(folder)
                    index.remove(candidates)
            return dict(cutoff_ms=cutoff, blocks=len(candidates), bytes=size, applied=apply)

    def compact(self, key, channel, limit=32):
        """Merge bounded, unpinned immutable blocks within a UTC day; keep original event identities."""
        if type(limit) is not int or not 2 <= limit <= 128:
            raise ValueError('Expected 2..128 compacted blocks.')
        with self._lock(), opened(self.root) as index:
            folder = self._folder(key, channel)
            return self._compact(folder,limit,index)

    def _compact(self,folder,limit,index):
        policy = _policy(folder)
        groups = {}
        blocks = index.blocks(folder)
        for start, last, path in blocks:
            if start // 86400000 != last // 86400000:
                continue
            if any(pin['start_ms'] <= last and pin['stop_ms'] > start for pin in policy['protected']):
                continue
            group = groups.setdefault(start // 86400000, [])
            if len(group) < limit and path.stat().st_size <= 8 * 1024**2:
                group.append(path)
        candidates = next((group for group in groups.values() if len(group) > 1), [])
        if not candidates:
            return dict(merged=0, sha256=None)
        paths = [_verified(p) for p in candidates]
        freed = sum(p.stat().st_size for p in candidates)
        used = index.usage()[0]
        budget = self.quota_bytes - used + freed
        if policy['quota_bytes'] is not None:
            budget = min(budget, policy['quota_bytes'] - index.usage(folder.name)[0] + freed)
        with connection() as db, index.writing(folder):
            source = db.read_parquet(paths)
            source.create_view('blocks')
            first, last = db.execute('SELECT min(time_ms), max(time_ms) FROM blocks').fetchone()
            target = _publish(db, folder, 'SELECT time_ms,payload,event_id,received_at FROM blocks',
                              first, last, budget, retire=candidates)
            index.remove(candidates)
            index.add(target)
        return dict(merged=len(candidates), sha256=target.stem.split('_')[2],
                    bytes_before=freed, bytes_after=target.stat().st_size)

    def summary(self,offset=0,limit=100):
        if type(offset)!=int or not 0<=offset<END or type(limit)!=int or not 1<=limit<=200:
            raise ValueError('Expected a nonnegative offset and 1..200 streams.')
        with self._lock(), opened(self.root) as index:
            size,count=index.usage()
            streams=index.db.execute("SELECT COUNT(*) FROM totals WHERE stream != ''").fetchone()[0]
            rows=index.db.execute('''SELECT stream,blocks,bytes,
                (SELECT MIN(first) FROM blocks WHERE stream=totals.stream),
                (SELECT MAX(last) FROM blocks WHERE stream=totals.stream)
                FROM totals WHERE stream != '' ORDER BY stream LIMIT ? OFFSET ?''',(limit,offset))
            return dict(bytes=size,blocks=count,streams=streams,quota_bytes=self.quota_bytes,
                        partitions=[dict(partition=s,blocks=n,bytes=b,first_ms=lo,last_ms=hi)
                                    for s,n,b,lo,hi in rows])

    def maintain(self,operation,cancel=lambda:False):
        if operation not in ('verify','rebuild','compact'):
            raise ValueError('Unknown partition operation.')
        merged=0
        with self._lock(), opened(self.root) as index:
            if operation=='rebuild':
                index.rebuild(cancel)
            if operation=='verify':
                if index.db.pragma('integrity_check')!='ok':
                    raise ValueError('Event index failed SQLite integrity check.')
                files=0
                total=0
                for folder in self.root.iterdir():
                    if not folder.is_dir() or not re.fullmatch('[0-9a-f]{64}',folder.name):
                        continue
                    directory(self.root,folder.name)
                    _policy(folder)
                    count=size=0
                    for path in folder.glob('*.parquet'):
                        if cancel():raise InterruptedError('Maintenance stopped.')
                        lo,hi,_=_range(path)
                        _verified(path)
                        n=path.stat().st_size
                        row=index.db.execute('SELECT first,last,size FROM blocks WHERE stream=? AND name=?',
                                             (folder.name,path.name)).fetchone()
                        if row!=(lo,hi,n):raise ValueError('Unindexed event block or range mismatch.')
                        count+=1
                        size+=n
                    if index.usage(folder.name)!=(size,count):
                        raise ValueError('Missing event block or inconsistent partition totals.')
                    files+=count
                    total+=size
                if index.usage()!=(total,files) or index.db.execute('SELECT COUNT(*) FROM blocks').fetchone()[0]!=files:
                    raise ValueError('Event inventory mismatch.')
            streams=[s for s, in index.db.execute("SELECT stream FROM totals WHERE stream!='' AND blocks>1")]
        if operation=='compact':
            # Yield the lease after each partition. No background retention deletion.
            for stream in streams:
                if cancel():raise InterruptedError('Maintenance stopped.')
                with self._lock(), opened(self.root) as index:
                    merged+=self._compact(directory(self.root,stream),32,index)['merged']
        stats=self.summary(limit=1)
        return dict(operation=operation,blocks=stats['blocks'],bytes=stats['bytes'],merged=merged)
