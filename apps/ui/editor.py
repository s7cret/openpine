"""Bounded session-only view of Pine messages. Never expose raw worker stderr."""
from collections import OrderedDict
import json
import re

from apps.openpine.diagnostics import _source

_LIMIT = 1024**2
_LINE = re.compile(rb'(INFO|WARNING|ERROR) line=(\d+) column=(\d+) bar=(\d+) time=(\d+) (".*")')


def attach(jobs):
    # The coordinator owns its lock while collecting the last attempt.
    jobs.pine_logs = OrderedDict()

    def capture(job_id, path):
        jobs.pine_logs.pop(job_id, None)
        with path.open('rb') as stream:
            raw = stream.read(_LIMIT+256)
        if not raw:
            return
        lines = [line for line in raw.splitlines() if _LINE.fullmatch(line)]
        if lines:
            jobs.pine_logs[job_id] = (lines[:5000], len(lines)>5000 or len(raw)>_LIMIT
                                      or b'Pine log reached its 1 MiB limit.' in raw)
            while len(jobs.pine_logs)>32 or sum(sum(map(len,rows)) for rows,_ in jobs.pine_logs.values())>8*_LIMIT:
                jobs.pine_logs.popitem(last=False)

    jobs.capture_pine_log = capture


def pine_log(jobs, job_id):
    request = jobs.request(job_id)
    with jobs.lock:
        lines, truncated = jobs.pine_logs.get(job_id, ([], False))
        available = list(reversed(jobs.pine_logs))
    source = _source(jobs.objects, request['input_ref'])
    rows = []
    for line in lines:
        level, number, column, bar, stamp, text = _LINE.fullmatch(line).groups()
        rows.append(dict(level=level.decode().lower(), line=int(number), column=int(column),
                         bar=int(bar), time=int(stamp), message=json.loads(text)))
    return dict(schema_version='openpine.console.1', job_id=job_id, source=source,
                available=available, truncated=truncated, rows=rows)
