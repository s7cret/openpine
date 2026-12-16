"""Index executable Pine examples from the same package as the manual.

The reference describes a spelling. A match does not imply that every overload
or language construct with that name occurs in the example.
"""
from functools import lru_cache
import json
import re

from packages.compiler.semantic.specification import ROOT


TOKENS = re.compile(
    r'''(?P<quote>"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(?P<comment>//[^\n]*)'''
    r'|(?P<name>[a-zA-Z_]\w*(?:\.[a-zA-Z_]\w*)*)'
    r'|(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?'
    r'|!=|==|<=|>=|=>|:=|[+*/%-]=|[+*/%<>=?!:()[\],.]'
)


def spellings(code):
    found = set()
    for match in TOKENS.finditer(code):
        value = match[0]
        if match.lastgroup == 'quote':
            found.add(value[0])
        elif match.lastgroup == 'comment':
            found.add('//')
            if value.startswith('//@'):
                found.add(value[2:].split(' ')[0].split('=')[0])
        else:
            found.add(value)
            if match.lastgroup == 'name' and '.' in value:
                found.add('.')
    return found


@lru_cache(maxsize=1)
def _inventory():
    groups = {v: [] for v in range(1,7)}
    for path in sorted((ROOT/'conformance').glob('*/cases.json')):
        for case in json.loads(path.read_bytes())['cases']:
            if case['expected']['status'] != 'executed':
                continue
            context = any(k in case for k in ('context_inputs','broker_settings','inputs',
                          'market_input','corporate_actions','fx_rates','visible_range','libraries'))
            groups[case['language_version']].append((
                path.parent/case['source'],path.parent.name+'/'+case['case_id'],context))
    corpus = json.loads((ROOT/'examples/corpus/manifest.json').read_bytes())
    for case in corpus['cases']:
        if case['expected']['status'] == 'compiled':
            groups[case['version']].append((
                ROOT/case['files']['source']['path'],'corpus/'+case['id'],bool(case.get('inputs'))))
    return groups


@lru_cache(maxsize=6)
def extra_examples(version):
    from .reference import records
    names = {row['name'] for row in records(version)}
    best = {}
    seen = set()
    for path, source_id, context in _inventory()[version]:
        if path in seen:
            continue
        seen.add(path)
        raw = path.read_bytes()
        if len(raw)>65536:
            continue
        code = raw.decode('utf-8-sig')
        # Incomplete snippets are inappropriate for "open as a new document".
        directive = re.search(r'(?m)^//@version=(\d+)\b',code)
        if (int(directive[1]) if directive else 1)!=version:
            continue
        rank = (context,len(raw),source_id)
        for key in names.intersection(spellings(code)):
            if key not in best or rank<best[key][0]:
                best[key] = rank, path, code
    index = {}
    for key, ((context,_,source_id),path,code) in sorted(best.items()):
        example = index.setdefault(source_id,dict(
            title=source_id, names=[], code=code, source_id=source_id,
            provenance=path.relative_to(ROOT).as_posix(), fixture_required=context))
        example['names'].append(key)
    return list(index.values())
