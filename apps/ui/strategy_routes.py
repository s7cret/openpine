"""Bounded bar windows over committed historical broker events."""

from contextlib import closing

from packages.contracts.wire import canonical


_MARK_FIELDS = ('equity', 'position_size', 'position_avg_price', 'protection',
                'protections', 'entries', 'exit_states')
_EVENT_LIMIT = 5000
_BYTE_LIMIT = 2 * 1024 * 1024


def strategy_window(jobs, job_id, start=0, limit=500, sequence=0):
    """Include the previous close to resolve levels working on the first bar."""
    if (any(type(n) is not int for n in (start, limit, sequence))
            or not 0 <= start < 2**63 - 5000 or not 1 <= limit <= 5000
            or not 0 <= sequence < 2**63):
        raise ValueError('Invalid strategy bar range or journal cursor.')
    response = jobs.summary(job_id)
    result = response.get('result') or {}
    journal = (result.get('simulation') or {}).get('journal')
    if response['status'] != 'executed' or not journal:
        raise ValueError('This result has no committed simulation ledger.')
    total = result['observation_count']
    if start >= total or sequence > journal['records']:
        raise ValueError('Strategy window outside this result.')
    end = min(total, start + limit)
    reader = jobs.queries
    events = []
    size = 2
    cursor = None
    with closing(reader.read_events(reader.objects, journal, sequence, _EVENT_LIMIT + 1,
                                    bar_start=max(0, start - 1), bar_end=end)) as rows:
        for event in rows:
            if event['kind'] == 'mark':
                value = event['value']
                event = dict(event, value={k: value[k] for k in _MARK_FIELDS if k in value})
            size += len(canonical(event)) + 1
            if len(events) == _EVENT_LIMIT or size > _BYTE_LIMIT:
                cursor = event['sequence']
                break
            events.append(event)
    return dict(schema_version='openpine.strategy-window.1', job_id=job_id, start=start,
                end=end, total=total, sequence=sequence, next=cursor, events=events)
