"""Offline Pine manual. The packaged matrix is the build-time status index."""
from functools import lru_cache
from hashlib import sha256
import re
from urllib.parse import urlsplit

from packages.compiler.semantic.specification import ROOT
from packages.contracts.wire import loads


@lru_cache(maxsize=1)
def implementation():
    matrix = {}
    page = ROOT/'docs/PINE_FUNCTION_COVERAGE.md'
    for block in re.split(r'^## ',page.read_text(encoding='utf-8'),flags=re.M):
        version = re.match(r'Pine v([1-6])\n',block)
        if not version:
            continue
        for line in block.splitlines():
            match = re.fullmatch(r'\| `([^`]+)` \| (\d+|—) \| (FULL|PARTIAL|MISSING) \| (.+) \|',line)
            if match:
                name,number,status,note = match.groups()
                note = re.sub(r'\[([^]]+)\]\([^)]+\)',r'\1',note).replace('`','')
                matrix[int(version[1]),name,number] = (status,note)
    return matrix


@lru_cache(maxsize=6)
def records(version):
    if type(version) is not int or not 1 <= version <= 6:
        raise ValueError('Choose a Pine version from 1 to 6.')
    bundle = ROOT/loads((ROOT/'spec/lock.json').read_bytes())['snapshot']
    return loads((bundle/f'reference/v{version}.json').read_bytes())['entries']


def examples(version):
    head = 'indicator' if version>=5 else 'study'
    prefix = 'ta.' if version>=5 else ''
    def script(title,body):
        return f'//@version={version}\n{head}("{title}", overlay=true)\n{body}\n'
    values = [
        dict(title='OHLCV',names=['plot','open','high','low','close','volume',head,'//@version','@version'],
             code=script('OHLCV','plot(open)\nplot(high)\nplot(low)\nplot(close)\nplot(volume)')),
        dict(title='SMA',names=[prefix+'sma','close','plot'],code=script('SMA',f'plot({prefix}sma(close, 3))')),
        dict(title='EMA',names=[prefix+'ema','plot'],code=script('EMA',f'plot({prefix}ema(close, 3))')),
        dict(title='History',names=['var','nz','[]',':=','=>','if','else','float','+','>'],
             code=(ROOT/f'examples/pipeline/v{version}.pine').read_text(encoding='utf-8')),
        dict(title='Strategy',names=['strategy','strategy.entry','strategy.exit','bar_index'],
             code=(ROOT/f'examples/protection/v{version}.pine').read_text(encoding='utf-8')),
    ]
    if version>=5:
        values.append(dict(title='Log',names=['log.info','log.warning','log.error'],
                           code=script('Log','if bar_index == 0\n    log.info("Start")\n    log.warning("Check")\n    log.error("Example")\nplot(close)')))
    from .manual_examples import extra_examples
    values.extend(extra_examples(version))
    return values


@lru_cache(maxsize=1)
def evidence():
    pin = loads((ROOT/'spec/evidence.lock.json').read_bytes())
    folder = ROOT/'spec/reviews'/pin['version']
    manifest = (folder/'manifest.json').read_bytes()
    raw = (folder/'review.json').read_bytes()
    if (sha256(manifest).hexdigest() != pin['manifest_sha256']
            or sha256(raw).hexdigest() != loads(manifest)['files']['review.json']
            or sha256((ROOT/'spec/lock.json').read_bytes()).hexdigest() != pin['execution_lock_sha256']):
        raise ValueError('Manual evidence pin does not match the installed specification.')
    return loads(raw)['entries']


@lru_cache(maxsize=6)
def manual(version):
    rows = []
    statuses = implementation()
    for entry in records(version):
        name = entry['name']
        overload = entry['entry_id'].partition(':overload:')[2] or '—'
        status,scope = ('UNKNOWN','')
        if entry['category']=='functions':
            status,scope = statuses.get((version,name,overload),(status,scope))
        params = [dict(name=p['name'],required=p['requiredness_claim'],types=p['type_spellings'],
                       defaults=p['default_claim']['spellings']) for p in entry['parameters']]
        sources = [dict(label=s['label'],url=s['url']) for s in entry['sources']
                   if urlsplit(s['url']).scheme=='https']
        review = evidence()[entry['entry_id']]
        if review['source_record_sha256'] != entry['source_record_sha256']:
            raise ValueError('Manual review differs from the reference entry.')
        claims = [dict(claim=c['claim'],status=c['status']) for c in review['rules']]
        rows.append(dict(name=name,id=entry['entry_id'],category=entry['category'],basis=entry['basis'],
                         syntax=entry['syntax_spellings'],params=params,returns=entry['result_type_spellings'],
                         namespace=entry['namespace'],implementation=status,scope=scope,
                         tradingview='OBSERVED' if review['observed'] else 'UNCHECKED',
                         review=review['status'],claims=claims,issues=review['issues'],sources=sources))
    return dict(schema_version='openpine.manual.1',version=version,rows=rows,examples=examples(version))


def get(handler,path):
    match = re.fullmatch('/api/studio/manual/([1-6])',path)
    if not match:
        raise ValueError('Invalid manual version.')
    handler.send(200,manual(int(match[1])))
