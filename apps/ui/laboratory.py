"""One immutable chart window against explicit external observations."""
import csv
from datetime import datetime, timezone
from hashlib import sha256
import io
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import zipfile

from packages.contracts.wire import canonical
from packages.storage.columnar import connection, quoted


PRICES = ('open','high','low','close','volume')


def timestamp(value):
    value = value.strip()
    if re.fullmatch(r'-?\d{1,13}',value):
        n = int(value)
        return n if len(value.lstrip('-')) > 10 else n * 1000
    dt = datetime.fromisoformat(value)
    if not dt.tzinfo or dt.microsecond % 1000:
        raise ValueError('Время ISO должно включать часовой пояс и точность до миллисекунд.')
    delta = dt.astimezone(timezone.utc) - datetime(1970,1,1,tzinfo=timezone.utc)
    return delta.days * 86400000 + delta.seconds * 1000 + delta.microseconds//1000


def scalar(value):
    if value is None or type(value) is str and value.strip().lower() in ('','na','nan','null','n/a'):
        return None
    if isinstance(value,str):
        value = value.strip().replace(',','.')
        if value.lower() in ('true','false'):
            return int(value.lower()=='true')
    number = float(value)
    if not math.isfinite(number):
        raise ValueError('Нужно конечное число или na.')
    return number


def columns(page):
    result = {k:[b.get(k) for b in page['bars']] for k in PRICES}
    for i, out in enumerate(page.get('outputs',())):
        result[f"#{i+1} {out.get('title') or out['output_id']}"] = out['values']
    return result


def compare_page(page, payload):
    raw = payload['csv']
    if not isinstance(raw, str) or not 1 <= len(raw.encode()) <= 8*1024**2:
        raise ValueError('Выберите CSV до 8 МиБ.')
    delimiter = payload.get('separator',',')
    if delimiter not in (',',';','\t'):
        raise ValueError('Неизвестный разделитель.')
    atol, rtol = (scalar(payload.get(k,0)) for k in ('absolute','relative'))
    if any(v is None or v<0 for v in (atol,rtol)):
        raise ValueError('Допуск не может быть отрицательным.')
    mapping, clock = payload['mapping'], payload['time']
    computed = columns(page)
    if not isinstance(mapping,dict) or not 1 <= len(mapping) <= 64 or set(mapping)-computed.keys():
        raise ValueError('Укажите от 1 до 64 известных рядов.')
    rows = csv.reader(io.StringIO(raw.lstrip('\ufeff')), delimiter=delimiter, strict=True)
    observed = {}
    bars = page['bars']
    if not bars:
        raise ValueError('Пустой диапазон.')
    first,last = bars[0]['time'],bars[-1]['time']
    try:
        labels = next(rows,[])
        if len(set(labels))!=len(labels) or not {clock,*mapping.values()}<=set(labels):
            raise ValueError('Проверьте соответствие и уникальность заголовков.')
        ti = labels.index(clock)
        index = {k:labels.index(v) for k,v in mapping.items()}
        for row in rows:
            if not row:
                continue
            if len(row)!=len(labels):
                raise ValueError(f'Число полей в строке {rows.line_num} отличается от заголовка.')
            t = timestamp(row[ti])
            if not first <= t <= last:
                continue
            if t in observed:
                raise ValueError(f'Повтор времени {t}.')
            if len(observed)>=20000:
                raise ValueError('Слишком много строк в выбранном интервале.')
            observed[t] = {k:scalar(row[j]) for k,j in index.items()}
    except (csv.Error,OverflowError) as error:
        raise ValueError('Невозможно прочитать CSV.') from error
    times = {b['time']:i for i,b in enumerate(bars)}
    if len(times)!=len(bars):
        raise ValueError('Дубли времени на основном графике.')
    differences, counts = [], {}
    for t in sorted(times.keys() | observed.keys()):
        i = times.get(t)
        def record(kind,field='',actual=None,expected=None):
            counts[kind]=counts.get(kind,0)+1
            if len(differences)<500:
                differences.append(dict(kind=kind,field=field,actual=actual,expected=expected,
                    time=t,bar=None if i is None else page['start']+i))
        if i is None or t not in observed:
            record('extra_reference' if i is None else 'missing_reference')
            continue
        for key in mapping:
            a,b = scalar(computed[key][i]),observed[t][key]
            if a is None or b is None:
                if a is b:
                    continue
            elif math.isclose(a,b,abs_tol=atol,rel_tol=rtol):
                continue
            record('data' if key in PRICES else 'series',key,a,b)
    return dict(schema_version='openpine.external-comparison.1',status='different' if counts else 'equal',
                counts=counts,first=differences[0] if counts else None,differences=differences,
                matched_times=len(times.keys()&observed.keys()),bars=len(bars),start=page['start'],
                first_ms=first,last_ms=last,reference_sha256=sha256(raw.encode()).hexdigest(),
                mapping=mapping,time=clock,separator=delimiter,absolute=atol,relative=rtol,
                checked_prices=[k for k in PRICES if k in mapping],visual='unverified')


def experiment(server,payload,archive=False):
    key,start,limit = (payload[k] for k in ('job','start','limit'))
    if not re.fullmatch('[a-f0-9]{32}',key) or type(start)!=int or type(limit)!=int or not 0<=start<2**53 or not 1<=limit<=5000:
        raise ValueError('Invalid experiment window.')
    jobs = server.jobs
    page = jobs.chart(key,start,limit)
    cfg = server.launches.configuration(key)
    info = dict(job=key,snapshot=cfg['request']['snapshot_id'],input_ref=cfg['input_ref'],
                start=start,limit=limit,result_sha256=cfg['state']['result_sha256'])
    report = dict(info,status='unverified')
    if payload.get('csv') or not archive:
        report.update(compare_page(page,payload))
    if not archive:
        return report
    if not cfg.get('source') or not page['bars']:
        raise ValueError('Нет исходника или баров.')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf,'w',compression=zipfile.ZIP_DEFLATED) as z:
        def table(name, titles, data):
            text = io.StringIO()
            writer = csv.writer(text)
            writer.writerow(titles)
            for row in data:
                writer.writerow(row)
                if text.tell()>16*1024**2:
                    raise ValueError('Слишком большой экспорт. Уменьшите окно.')
            z.writestr(name,text.getvalue())
        z.writestr('source.pine',cfg['source']['source'])
        z.writestr('symbol.json',canonical(jobs.market.manifest(info['snapshot'])))
        z.writestr('settings.json',canonical(dict(request=cfg['request'],inputs=cfg['inputs'],datasets=cfg['datasets'])))
        z.writestr('comparison.json',canonical(report))
        if payload.get('csv'):
            z.writestr('reference/observations.csv',payload['csv'])
        else:
            z.writestr('reference/',b'')
        from .strategy_routes import _FIELDS, csv_cell
        data = columns(page)
        table('openpine/series.csv',['time',*[csv_cell(k) for k in data]],
              ([b['time'],*[csv_cell(values[i]) for values in data.values()]] for i,b in enumerate(page['bars'])))
        with TemporaryDirectory() as d, connection() as db:
            path = Path(d)/'marketdata.parquet'
            db.execute('create table bars(time bigint, open double, high double, low double, close double, volume double)')
            db.executemany('insert into bars values (?,?,?,?,?,?)',[[b['time'],*[b.get(k) for k in PRICES]] for b in page['bars']])
            db.execute('copy bars to '+quoted(path)+' (format parquet)')
            z.write(path,path.name)
        summary = jobs.summary(key)['result']
        metrics = dict(strategy=False)
        if (summary.get('simulation') or {}).get('journal'):
            from .strategy_report import Report
            metrics = Report(jobs,key).summary()
            fields = _FIELDS['trade']
            table('openpine/trades.csv',fields,
                  ([csv_cell(t.get(k)) for k in fields] for t in Report(jobs,key).rows('trade')
                   if start<=t['exit_bar']<start+limit))
        z.writestr('openpine/metrics.json',canonical(dict(scope='entire_job',metrics=metrics)))
    return buf.getvalue()
