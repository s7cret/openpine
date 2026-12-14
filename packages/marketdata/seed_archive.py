"""Read a selected immutable edition of an offline Pine Seeds data file."""
from datetime import date
from hashlib import sha256
from math import isfinite
import re

from packages.contracts.calendar import UTC_DAY_MS
from packages.contracts.legacy_data import REVISION, SEED_SCHEMA, seed_symbol
from packages.marketdata import MAX_BYTES, MAX_BARS

ARCHIVE = 'openpine.pine-seeds-csv.1'
NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')
FIELDS = ('open', 'high', 'low', 'close', 'volume')


def select(payload):
    if payload.keys() != {'schema_version', 'source', 'symbol', 'revision', 'editions'}:
        raise ValueError('Unexpected Pine Seeds archive fields.')
    seed_symbol(payload['source'], payload['symbol'])
    editions = payload['editions']
    if type(editions) is not list or not 1 <= len(editions) <= 64:
        raise ValueError('Expected 1..64 Pine Seeds editions.')
    selected = None
    seen = set()
    remaining = MAX_BYTES
    for edition in editions:
        if type(edition) is not dict or edition.keys() != {'revision', 'csv', 'sha256'}:
            raise ValueError('Invalid Pine Seeds edition.')
        revision, text = edition['revision'], edition['csv']
        if (type(revision) is not str or not REVISION.fullmatch(revision) or revision in seen
                or type(text) is not str or not text.isascii() or not text or len(text) > remaining):
            raise ValueError('Invalid or duplicate Pine Seeds revision or file.')
        seen.add(revision)
        remaining -= len(text)
        if sha256(text.encode('ascii')).hexdigest() != edition['sha256']:
            raise ValueError('Pine Seeds CSV digest mismatch.')
        if revision == payload['revision']:
            selected = text
    if selected is None:
        raise ValueError('Pinned Pine Seeds edition missing.')
    return selected


def decode_csv(payload):
    text = select(payload)
    rows = []
    previous = -1
    for line in text.removesuffix('\n').split('\n'):
        stamp, *fields = line.removesuffix('\r').split(',', 6)
        if (not re.fullmatch('[0-9]{8}T', stamp) or len(fields) != 5
                or len(rows) >= MAX_BARS
                or any(len(x)>64 or not NUMBER.fullmatch(x) for x in fields)):
            raise ValueError('Malformed Pine Seeds EOD row.')
        time = (date.fromisoformat(stamp[:-1]) - date(1970, 1, 1)).days * UTC_DAY_MS
        values = tuple(map(float, fields))
        opening, high, low, close, volume = values
        if (time <= previous or not all(map(isfinite, values)) or volume < 0
                or high < max(opening, close) or low > min(opening, close)):
            raise ValueError('Invalid or unordered Pine Seeds OHLCV.')
        previous = time
        rows.append(dict(time=time, **dict(zip(FIELDS, values, strict=True))))
    return dict(schema_version=SEED_SCHEMA, source=payload['source'], symbol=payload['symbol'],
                revision=payload['revision'], rows=rows)
