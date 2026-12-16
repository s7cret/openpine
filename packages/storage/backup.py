"""Consistent SQLite backups plus immutable objects; restore only to a new root."""

import os
import re
import shutil
import tempfile
import time
from pathlib import Path

from packages.contracts.wire import immutable_json, read_json
from .database import Database
from .objects import ObjectStore, file_hash, sync_directory
from .lifecycle import reachable


POLICY_MEMBER = re.compile(r'venue-events/[0-9a-f]{64}/policy[.]json')
EVENT_MEMBER = re.compile(r'venue-events/[0-9a-f]{64}/([0-9]{1,19})_([0-9]{1,19})_([0-9a-f]{64})[.]parquet')


def valid_member(name, sha):
    if name == 'catalog.sqlite3' or re.fullmatch(r'objects/[0-9a-f]{2}/[0-9a-f]{64}', name):
        return True
    if POLICY_MEMBER.fullmatch(name):
        return True
    event = EVENT_MEMBER.fullmatch(name)
    return bool(event and int(event[1]) <= int(event[2]) < 2**63 and event[3] == sha)


def _event_files(root):
    from .venue_events import recover, _policy
    folder = root / 'venue-events'
    for marker in folder.glob('*/.merge.json'):
        if marker.resolve() != marker or not re.fullmatch('[0-9a-f]{64}', marker.parent.name):
            raise ValueError('Invalid event merge path.')
        recover(marker.parent)
    from .event_index import opened
    with opened(folder) as index:
        inventory={(stream,name) for stream,name in index.db.execute('SELECT stream,name FROM blocks')}
        members = sorted([*folder.glob('*/*.parquet'), *folder.glob('*/policy.json')])
        for path in members:
            if path.suffix=='.parquet' and (path.parent.name,path.name) not in inventory:
                raise ValueError('Unindexed event block before backup.')
            inventory.discard((path.parent.name,path.name))
        if inventory:raise ValueError('Missing indexed event block before backup.')
    for path in members:
        name = path.relative_to(root).as_posix()
        if path.resolve() != path or not (EVENT_MEMBER.fullmatch(name) or POLICY_MEMBER.fullmatch(name)):
            raise ValueError('Invalid event backup path.')
        if POLICY_MEMBER.fullmatch(name):
            _policy(path.parent)
    return members


def event_snapshot(root):
    """Estimate backup space. Re-check the current set during publication."""
    from .lease import Lease
    folder = root / 'venue-events'
    if not folder.exists():
        return []
    if folder.resolve() != folder:
        raise ValueError('Invalid event store path.')
    with Lease(folder / '.publication.lock', wait_seconds=15):
        return _event_files(root)


def copy_events(root, target, files):
    from .lease import Lease
    folder = root / 'venue-events'
    if not folder.exists():
        return
    if folder.resolve() != folder:
        raise ValueError('Invalid event store path.')
    # Retention and compaction may unlink inputs. Keep each policy and its
    # published blocks consistent throughout the copy.
    with Lease(folder / '.publication.lock', wait_seconds=15):
        _copy_events(root, target, _event_files(root), files)


def _copy_events(root, target, members, files):
    for path in members:
        name = path.relative_to(root).as_posix()
        sha = file_hash(path)
        if not valid_member(name, sha):
            raise ValueError('Event block hash mismatch.')
        output = target / name
        output.parent.mkdir(parents=True, exist_ok=True)
        durable_copy(path, output)
        if file_hash(output) != sha:
            raise ValueError('Event block copy differs.')
        files[name] = sha
    for parent in {path.parent for path in members}:
        sync_directory(target / parent.relative_to(root))
    if members:
        sync_directory(target / 'venue-events')


def audit(database, root):
    """Check both database integrity and every referenced immutable object."""
    database.check()
    reachable(database, ObjectStore(Path(root) / "objects"))


def durable_copy(source, target):
    from .disk import guard
    guard(target.parent,Path(source).stat().st_size)
    shutil.copyfile(source, target)
    with target.open("r+b") as stream:
        os.fsync(stream.fileno())


def publish_directory(source, target):
    """Windows scanners can briefly retain handles after all writers close."""
    deadline=time.monotonic()+2
    while True:
        if target.exists(): raise FileExistsError('Publication destination must remain new.')
        try:
            source.rename(target)
            return
        except PermissionError as error:
            if os.name!='nt' or getattr(error,'winerror',None) not in (5,32,33) or time.monotonic()>=deadline:
                raise
            time.sleep(.02)


def backup(database, root, destination):
    root, destination = Path(root).resolve(), Path(destination).resolve()
    if destination.exists() or destination == root or root in destination.parents:
        raise ValueError("Backup destination must be new and outside the live store.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    from .disk import DiskAdmission
    events = event_snapshot(root)
    size=sum(p.stat().st_size for p in events)+sum(p.stat().st_size for p in (root/'objects').glob('[0-9a-f][0-9a-f]/*') if p.is_file())+sum(p.stat().st_size for p in root.glob('catalog.sqlite3*'))
    with DiskAdmission(destination.parent).slot(size,kind='backup'),tempfile.TemporaryDirectory(prefix=".backup-", dir=destination.parent) as temporary:
        temporary = Path(temporary)
        (temporary / "objects").mkdir()
        # Pin the event file set across the SQLite cut. The derived event
        # directory is deliberately omitted and rebuilt from verified members.
        from .venue_events import EventStore
        files = {}
        store = EventStore(root)
        with store._lock():
            database.backup(temporary / "catalog.sqlite3")
            _copy_events(root, temporary, _event_files(root), files)
        objects = ObjectStore(root / "objects")
        copied = Database(temporary / "catalog.sqlite3")
        try:
            marked = reachable(copied,objects)
        finally:
            copied.close()
        for sha in sorted(marked):
            source = objects.verify(sha)
            relative = source.relative_to(root)
            target = temporary / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            durable_copy(source, target)
            if file_hash(target) != source.name:
                raise ValueError("Backup object copy failed verification.")
            files[relative.as_posix()] = source.name
        files["catalog.sqlite3"] = file_hash(temporary / "catalog.sqlite3")
        copied = Database(temporary / "catalog.sqlite3")
        try:
            audit(copied, temporary)
        finally:
            copied.close()
        # Opening the copy may checkpoint it; checksum its final closed bytes.
        files["catalog.sqlite3"] = file_hash(temporary / "catalog.sqlite3")
        immutable_json(temporary / "backup.json", {"schema_version": "openpine.backup.1", "files": files})
        if (temporary / "backup.json").stat().st_size > 16 * 1024**2:
            raise ValueError("Backup manifest exceeds the restore limit.")
        for directory in (temporary / "objects").iterdir():
            if directory.is_dir():
                sync_directory(directory)
        sync_directory(temporary / "objects"); sync_directory(temporary)
        publish_directory(temporary,destination)
        sync_directory(destination.parent)
    return destination


def restore(source, destination, *, migrate=True):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if destination.exists() or source == destination or source in destination.parents:
        raise ValueError("Restore destination must be new and outside the backup.")
    manifest = read_json(source / "backup.json")
    if manifest.keys() != {"schema_version", "files"} or manifest["schema_version"] != "openpine.backup.1":
        raise ValueError("Unknown backup schema.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    from .disk import DiskAdmission
    if type(manifest["files"]) is not dict or "catalog.sqlite3" not in manifest["files"]:
        raise ValueError("Backup has no catalog.")
    for name, sha in manifest["files"].items():
        if not valid_member(name, sha):
            raise ValueError("Invalid backup member path.")
    size = sum((source/name).stat().st_size for name in manifest["files"])
    with DiskAdmission(destination.parent).slot(size,kind='restore'),tempfile.TemporaryDirectory(prefix=".restore-", dir=destination.parent) as temporary:
        temporary = Path(temporary)
        for name, sha in manifest["files"].items():
            path = Path(name)
            original, target = source / path, temporary / path
            if not original.resolve().is_relative_to(source) or original.is_symlink() or file_hash(original) != sha:
                raise ValueError("Backup hash mismatch: " + name)
            target.parent.mkdir(parents=True, exist_ok=True)
            durable_copy(original, target)
            if file_hash(target) != sha:
                raise ValueError("Restore copy hash mismatch.")
        if migrate:
            db = Database(temporary / "catalog.sqlite3")
            try:
                audit(db, temporary)
            finally:
                db.close()
        else:
            from .inspection import ReadDatabase
            with ReadDatabase(temporary/'catalog.sqlite3') as db: db.check()
        for directory in sorted(temporary.rglob("*"),reverse=True):
            if directory.is_dir():
                sync_directory(directory)
        sync_directory(temporary)
        publish_directory(temporary,destination)
        sync_directory(destination.parent)
    return destination
