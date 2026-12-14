"""Audit an independent Wiki review against every R6 reference and function row."""
import argparse
from collections import Counter
import json
import re
from pathlib import Path
from tools.specification import read_json, sha, encode

ROOT = Path(__file__).resolve().parents[1]

def matrix():
    out = {}
    for line in (ROOT/'docs/PINE_FUNCTION_COVERAGE.md').read_text('utf8').splitlines():
        if line.startswith('## Pine v'):
            v = int(line[-1])
        m = re.match(r'^\| `([^`]+)` \| (\d+|—) \| (FULL|PARTIAL|MISSING) \| (.*) \|$', line)
        if m:
            out[v, m[1], m[2]] = (m[3], m[4])
    return out


def export(wiki, source):
    from tools.import_spec import catalog, reference_projection
    snapshot = ROOT / read_json(ROOT/'spec/lock.json')['snapshot']
    rows = matrix()
    entries = {}
    for version in range(1, 7):
        data = catalog(wiki, version)
        digest = sha((wiki/f'catalog-v{version}.js').read_bytes())
        if reference_projection(data, digest) != read_json(snapshot/f'reference/v{version}.json'):
            raise ValueError(f'catalog changed: v{version}')
        for e in data['entries']:
            if e['category'] != 'functions':
                continue
            key = e['id']
            status, detail = rows.pop((version, e['name'], key.partition(':overload:')[2] or '—'))
            docs = re.findall(r'\]\(([\w.-]+\.md)', detail)
            files = ['tests/test_semantic_matrix.py']
            for doc in docs:
                module = 'drawing_core_contracts' if doc == 'DRAWING_CORE.md' else doc[:-3].lower()
                test = 'tests/test_' + module + '.py'
                if (ROOT / test).is_file():
                    files.append(test)
            entries[key] = dict(implementation=status, tests=[
                f'https://github.com/s7cret/openpine/blob/{source}/{file}' for file in sorted(set(files))])
    if rows or len(entries) != 2046:
        raise ValueError('incomplete function mapping')
    dest = wiki/'spec/review/implementation.json'
    dest.parent.mkdir(exist_ok=True)
    dest.write_bytes(encode(dict(source=source, entries=entries)))


def verify(root=ROOT):
    """Check all records without changing the execution snapshot or its ABI."""
    pin = read_json(root/'spec/evidence.lock.json')
    lock = root/'spec/lock.json'
    if (not re.fullmatch(r'pine-review-[0-9]{8}\.[0-9]+', pin['version'])
            or sha(lock.read_bytes()) != pin['execution_lock_sha256']):
        raise ValueError('review version or execution lock mismatch')
    folder = root/'spec/reviews'/pin['version']
    manifest = folder/'manifest.json'
    if sha(manifest.read_bytes()) != pin['manifest_sha256']:
        raise ValueError('review manifest mismatch')
    meta = read_json(manifest)
    raw = (folder/'review.json').read_bytes()
    if meta['version'] != pin['version'] or meta['files'] != {'review.json': sha(raw)}:
        raise ValueError('review payload mismatch')
    data = json.loads(raw)
    records = data['entries']
    snapshot = root/read_json(lock)['snapshot']
    seen, functions = set(), {}
    for v in range(1, 7):
        ref = read_json(snapshot/f'reference/v{v}.json')
        if ref['source_catalog_sha256'] != meta['catalogs'][f'catalog-v{v}.js']:
            raise ValueError(f'catalog mismatch v{v}')
        for e in ref['entries']:
            key = e['entry_id']
            row = records[key]
            if key in seen or row['source_record_sha256'] != e['source_record_sha256']:
                raise ValueError(key)
            seen.add(key)
            if row['observed'] != any(r['status']=='OBSERVED' for r in row['rules']):
                raise ValueError(key)
            if e['category'] == 'functions':
                match = v, e['name'], key.partition(':overload:')[2] or '—'
                if match in functions:
                    raise ValueError(match)
                functions[match] = row
    if seen != records.keys() or len(seen) != meta['records'] or Counter(x['status'] for x in records.values()) != meta['counts']:
        raise ValueError('incomplete evidence')
    return functions


def summary(rows):
    evidence = verify()
    totals = Counter()
    for version, items in rows.items():
        for name, suffix, status, _ in items:
            source = evidence.pop((version, name, suffix))
            if status == 'FULL':
                totals[source['status']] += 1
    if evidence:
        raise ValueError('missing matrix rows')
    return ('Источники для FULL по [аудиту Wiki](WIKI_REVIEW.md) — '
            + ', '.join(f'{key} {totals[key]}' for key in sorted(totals)) + '.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('wiki', type=Path)
    parser.add_argument('source')
    args = parser.parse_args()
    export(args.wiki, args.source)
