"""Names and snapshot bindings for frozen EOD data services."""

import re


SEED_SCHEMA = 'openpine.pine-seeds-input.1'
QUANDL_SCHEMA = 'openpine.quandl-input.1'
SEED_PROVIDER = 'pine-seeds-file.1'
QUANDL_PROVIDER = 'quandl-archive-file.1'
SEED_PREFIX = 'OPENPINE-SEED:'
QUANDL_PREFIX = 'OPENPINE-QUANDL:'
MAX_COLUMNS = 64
REVISION = re.compile(r'[0-9a-f]{40}|[0-9a-f]{64}')
PIN = re.compile(r'[0-9a-f]{64}')
PART = r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,95}'
FIELD = re.compile(PART)
DATASET = re.compile(f'{PART}/{PART}')
PARAMETERS = {
    'request.seed': ('source','symbol','expression','ignore_invalid_symbol','calc_bars_count'),
    'quandl': ('ticker','gaps','index','ignore_invalid_symbol'),
    'request.quandl': ('ticker','gaps','index','ignore_invalid_symbol'),
}


def supported(name, version):
    return name == 'quandl' if version == 4 else name in ('request.seed','request.quandl') if version in (5,6) else False


def seed_symbol(source, symbol):
    if (type(source) is not str or type(symbol) is not str
            or not FIELD.fullmatch(source) or not FIELD.fullmatch(symbol)):
        raise ValueError('Pine Seeds requires literal repository and feed names.')
    return f'{SEED_PREFIX}{source}/{symbol}'


def quandl_symbol(ticker, index):
    if type(ticker) is not str or not DATASET.fullmatch(ticker):
        raise ValueError('Quandl requires a literal DATABASE/CODE dataset.')
    if type(index) is not int or not 0 <= index < MAX_COLUMNS:
        raise ValueError('Quandl requires a literal numeric column index in 0..63.')
    return f'{QUANDL_PREFIX}{ticker}/{index}'


def kind(symbol):
    if type(symbol) is not str:
        return None
    if symbol.startswith(SEED_PREFIX):
        return 'pine_seed'
    if symbol.startswith(QUANDL_PREFIX):
        return 'quandl_archive'
    return None


def validate_key(symbol):
    """Validate a computed archive identity before looking up a snapshot."""
    if kind(symbol) == 'pine_seed':
        source, _, feed = symbol.removeprefix(SEED_PREFIX).partition('/')
        seed_symbol(source, feed)
    if kind(symbol) == 'quandl_archive':
        dataset, _, index = symbol.removeprefix(QUANDL_PREFIX).rpartition('/')
        if not index.isascii() or not index.isdigit() or len(index)>2 or quandl_symbol(dataset,int(index))!=symbol:
            raise ValueError('Invalid Quandl archive column.')


def literal_service(node):
    from .model import LiteralIR
    target = node.arguments[0].expression
    return kind(target.value) if isinstance(target,LiteralIR) else None


def columns_valid(columns):
    return (type(columns) is list and 1 <= len(columns) <= MAX_COLUMNS
            and all(type(name) is str and 0 < len(name) <= 96 and name.strip()==name for name in columns)
            and len(set(columns)) == len(columns))


def validate_binding(symbol, timeframe, provenance):
    family = kind(symbol)
    provider = provenance.get('provider')
    if family is None and provider not in (SEED_PROVIDER,QUANDL_PROVIDER):
        return
    meta = provenance.get('legacy_data')
    if (timeframe != 'D' or type(meta) is not dict or type(meta.get('source_sha256')) is not str
            or not PIN.fullmatch(meta['source_sha256'])):
        raise ValueError('Legacy data requires a pinned daily snapshot.')
    if family == 'pine_seed':
        if (provider != SEED_PROVIDER or meta.keys() != {'source','symbol','revision','source_sha256'}
                or type(meta['revision']) is not str or not REVISION.fullmatch(meta['revision'])
                or symbol != seed_symbol(meta['source'],meta['symbol'])):
            raise ValueError('Pine Seeds snapshot provenance differs from its repository and feed.')
    elif family == 'quandl_archive':
        if (provider != QUANDL_PROVIDER or meta.keys() != {'ticker','columns','index','source_sha256'}
                or not columns_valid(meta['columns']) or type(meta['index']) is not int
                or not 0 <= meta['index'] < len(meta['columns'])
                or symbol != quandl_symbol(meta['ticker'],meta['index'])):
            raise ValueError('Quandl snapshot provenance differs from its dataset and column.')
    else:
        raise ValueError('Legacy snapshot provenance requires its data-service symbol.')
