"""Bounded bar windows over committed historical broker events."""

import csv
import io
import shutil
import tempfile
from contextlib import closing
from decimal import Decimal as D, InvalidOperation
from itertools import islice
from urllib.parse import parse_qs, urlsplit

from .strategy_report import Report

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


_FIELDS = {
    'trade': ('sequence entry_time exit_time entry_bar exit_bar entry_id exit_id direction quantity '
              'entry_price exit_price gross_profit commission net_profit mae mfe extremes bars duration_ms '
              'depth remaining_quantity position_remaining_quantity trade_id entry_fill_id exit_fill_id exit_order'),
    'journal': ('sequence time bar kind role direction entry_id exit_id order_id parent_order fill_id quantity price '
                'limit stop reference commission slippage depth reason'),
    'curve': 'time bar equity balance drawdown hold commission position',
}
_PERIOD = 'period start equity profit return_pct trades wins losses closed gain loss fees profit_factor win_rate average mean_bars'


def report_rows(report, tab, side='', kind='', query='', outcome='', start='', end=''):
    for row in report.rows(tab):
        if side and row.get('direction') != int(side):
            continue
        if kind and kind not in (row.get('kind'), row.get('role')):
            continue
        if query and not any(query.casefold() in str(value).casefold() for value in row.values() if value is not None):
            continue
        if outcome and (D(row['net_profit']) * int(outcome) <= 0):
            continue
        time = row.get('time',row.get('exit_time'))
        if start and time < int(start) or end and time >= int(end):
            continue
        yield row


def csv_cell(value):
    # Prevent spreadsheet formula evaluation in user-controlled identifiers.
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        try:
            if D(value).is_finite():
                return value
        except InvalidOperation:
            pass
        return "'" + value
    return value


def send_csv(handler, job_id, tab, rows):
    fields = _FIELDS.get(tab, _PERIOD).split()
    with tempfile.TemporaryFile() as output:
        output.write(b'\xef\xbb\xbf')
        line = io.StringIO()
        writer = csv.writer(line)
        def write(cells):
            line.seek(0)
            line.truncate()
            writer.writerow(cells)
            output.write(line.getvalue().encode('utf-8'))
        write(fields)
        for row in rows:
            write(csv_cell(row.get(field)) for field in fields)
        handler.send_response(200)
        handler.send_header('Content-Type','text/csv; charset=utf-8')
        handler.send_header('Content-Length', str(output.tell()))
        handler.send_header('Content-Disposition', f'attachment; filename="{job_id}-{tab}.csv"')
        handler.send_header('Cache-Control','no-store')
        handler.send_header('X-Content-Type-Options','nosniff')
        handler.send_header('Connection','close')
        handler.end_headers()
        handler.close_connection = True
        output.seek(0)
        shutil.copyfileobj(output, handler.wfile)


def strategy_report_route(handler, job_id, export):
    raw = parse_qs(urlsplit(handler.path).query, strict_parsing=True, keep_blank_values=True)
    if any(len(values) != 1 for values in raw.values()):
        raise ValueError('Provide only one value per report parameter.')
    filters = {k: v[0] for k, v in raw.items()}
    tab = filters.pop('tab', 'summary')
    offset = int(filters.pop('offset','0'))
    allowed = {'query','side','start','end'} if tab in ('trade','journal') else set()
    if tab == 'trade':
        allowed.add('outcome')
    if tab == 'journal':
        allowed.add('kind')
    if (tab not in (*_FIELDS, 'day','month','year','summary') or filters.keys() - allowed
            or not 0 <= offset <= 2**63-52 or export and (offset or tab == 'summary')
            or any(filters.get(key,'') not in ('','1','-1') for key in ('side','outcome'))
            or any(not 0 <= int(filters[key]) < 2**63 for key in ('start','end') if filters.get(key))
            or any(len(value) > 160 for value in filters.values())):
        raise ValueError('Invalid strategy report parameters.')
    report = Report(handler.server.jobs, job_id)
    if tab == 'summary':
        handler.send(200, report.summary())
        return
    with closing(report_rows(report, tab, **filters)) as rows:
        if export:
            send_csv(handler, job_id, tab, rows)
            return
        page = list(islice(rows, offset, offset + 51))
    handler.send(200, dict(schema_version='openpine.strategy-table.1', job_id=job_id, tab=tab,
                           offset=offset, rows=page[:50], next=offset+50 if len(page)>50 else None))
