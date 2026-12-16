"""Derived SQLite directory for Parquet event blocks. Caller owns the publication lease."""
from contextlib import contextmanager, closing
import os
import re
import uuid

import apsw

from .objects import sync_directory

_SCHEMA = """
CREATE TABLE blocks(stream TEXT, name TEXT, first INTEGER, last INTEGER, size INTEGER,
 PRIMARY KEY(stream,name)) WITHOUT ROWID;
CREATE INDEX overlap ON blocks(stream,last,first);
CREATE INDEX chronological ON blocks(stream,first,last);
CREATE TABLE totals(stream TEXT PRIMARY KEY, bytes INTEGER, blocks INTEGER) WITHOUT ROWID;
CREATE TABLE dirty(stream TEXT PRIMARY KEY) WITHOUT ROWID;
CREATE TRIGGER added AFTER INSERT ON blocks BEGIN
 INSERT INTO totals VALUES(new.stream,new.size,1) ON CONFLICT(stream)
 DO UPDATE SET bytes=bytes+new.size, blocks=blocks+1;
 INSERT INTO totals VALUES('',new.size,1) ON CONFLICT(stream)
 DO UPDATE SET bytes=bytes+new.size, blocks=blocks+1;
END;
CREATE TRIGGER removed AFTER DELETE ON blocks BEGIN
 UPDATE totals SET bytes=bytes-old.size, blocks=blocks-1 WHERE stream IN ('',old.stream);
 DELETE FROM totals WHERE blocks=0 AND stream IN ('',old.stream);
END;
PRAGMA user_version=1;
"""


def directory(root, stream):
    path = root / stream
    if not re.fullmatch('[0-9a-f]{64}',stream) or path.resolve()!=path:
        raise ValueError('Unsafe event partition.')
    return path


class Index:
    def __init__(self,root,db):
        self.root, self.db = root,db

    def add(self,path):
        from .venue_events import _range
        lo,hi,_ = _range(path)
        self.db.execute('INSERT INTO blocks VALUES(?,?,?,?,?)',
                        (path.parent.name,path.name,lo,hi,path.stat().st_size))

    def remove(self,paths):
        self.db.executemany('DELETE FROM blocks WHERE stream=? AND name=?',
                            ((p.parent.name,p.name) for p in paths))

    def scan(self,stream):
        from .venue_events import _verified,recover
        folder = directory(self.root,stream)
        recover(folder)
        self.db.execute('DELETE FROM blocks WHERE stream=?',(stream,))
        for path in folder.glob('*.parquet'):
            self.add(path)
            _verified(path)
        self.db.execute('DELETE FROM dirty WHERE stream=?',(stream,))

    def rebuild(self,cancel=None):
        with self.db:
            self.db.execute('DELETE FROM blocks; DELETE FROM totals; DELETE FROM dirty')
            for path in self.root.iterdir():
                if path.is_dir() and re.fullmatch('[0-9a-f]{64}',path.name):
                    if cancel and cancel():raise InterruptedError('Maintenance stopped.')
                    self.scan(path.name)

    def usage(self,stream=''):
        return self.db.execute('SELECT bytes,blocks FROM totals WHERE stream=?',(stream,)).fetchone() or (0,0)

    def blocks(self,folder,lo=0,hi=2**63):
        from .venue_events import _range
        for first,last,name in self.db.execute('SELECT first,last,name FROM blocks WHERE stream=? AND last>=? AND first<=? ORDER BY first,last,name',
                                                (folder.name,lo,hi-1)):
            path=folder/name
            if path.parent!=folder or _range(path)[:2]!=(first,last):
                raise ValueError('Event index range mismatch.')
            yield first,last,path

    @contextmanager
    def writing(self,folder):
        # Durable before the first rename/unlink. Interrupted transactions leave
        # only this stream marked, so restart need not scan unrelated markets.
        self.db.execute('INSERT INTO dirty VALUES(?)',(folder.name,))
        with self.db:
            yield
            self.db.execute('DELETE FROM dirty WHERE stream=?',(folder.name,))


def _open(root,path):
    with closing(apsw.Connection(str(path))) as db:
        db.execute('PRAGMA trusted_schema=OFF; PRAGMA synchronous=FULL')
        idx=Index(root,db)
        version=db.pragma('user_version')
        if not version:
            with db:
                db.execute(_SCHEMA)
                idx.rebuild()
            sync_directory(root)
        elif version!=1:
            raise ValueError('Unsupported event index version.')
        for stream, in list(db.execute('SELECT stream FROM dirty')):
            with db:idx.scan(stream)
        yield idx


@contextmanager
def opened(root):
    path=root/'index.sqlite3'
    for suffix in ('','-journal','-wal','-shm'):
        candidate=path.with_name(path.name+suffix)
        if candidate.resolve()!=candidate:raise ValueError('Unsafe event index path.')
    source=_open(root,path)
    try:
        index=next(source)
    except (apsw.CorruptError,apsw.NotADBError):
        # Preserve corrupt metadata for diagnostics. The immutable files stay put.
        prefix=uuid.uuid4().hex
        for suffix in ('','-journal','-wal','-shm'):
            candidate=path.with_name(path.name+suffix)
            if candidate.exists():os.replace(candidate,root/(prefix+'.damaged'+suffix))
        source=_open(root,path)
        index=next(source)
    try:yield index
    finally:source.close()
