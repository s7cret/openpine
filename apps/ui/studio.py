"""Local language catalogue, process telemetry and reproducible bar inspections."""
from functools import lru_cache
import os
import re

from packages.compiler.semantic.specification import ROOT
from packages.contracts.wire import loads
from packages.execution.resources import resident_bytes


@lru_cache(maxsize=6)
def reference(version):
    if type(version) is not int or version not in range(1, 7):
        raise ValueError('Unknown Pine version.')
    bundle = ROOT / loads((ROOT/'spec/lock.json').read_bytes())['snapshot']
    entries = loads((bundle/f'reference/v{version}.json').read_bytes())['entries']
    kinds = {'functions': 'функция', 'variables': 'переменная', 'constants': 'константа',
             'keywords': 'ключевое слово', 'operators': 'оператор', 'types': 'тип',
             'annotations': 'аннотация', 'methods': 'метод'}
    rows = []
    for entry in entries:
        name = entry['name']
        if not re.fullmatch(r'[@\w.]+', name):
            continue
        args = []
        for p in entry['parameters']:
            arg = p['name']
            types = list(dict.fromkeys(t.split()[-1] for t in p['type_spellings'] if t.strip()))
            if types:
                arg += ': ' + '|'.join(types)
            args.append('['+arg+']' if p['requiredness_claim']=='optional' else arg)
        text = name
        if args or entry['category'] in ('functions','methods'):
            text += '('+', '.join(args)+')'
        if entry['result_type_spellings']:
            text += ' → ' + ' | '.join(entry['result_type_spellings'])
        rows.append(dict(name=name, signature=text, kind=kinds.get(entry['category'],'справочник')))
    return rows


def get(handler, path):
    jobs = handler.server.jobs
    if match := re.fullmatch(r'/api/studio/reference/([1-6])', path):
        return handler.send(200, reference(int(match[1])))
    if path == '/api/studio/monitor':
        with jobs.lock:
            active = list(jobs.repository.active())
        return handler.send(200, dict(workers=jobs.max_workers, rss=resident_bytes(os.getpid()),
            budget_mb=jobs.policy.total_memory_mb, host=jobs.limiter.host.snapshot(),
            active=[dict(job_id=j['job_id'],status=j['status']) for j in active]))
    handler.send(404, {'error':'Unknown studio route.'})
