"""Pinned local library sources and the dependency identity carried by saved IR."""

from dataclasses import dataclass
from hashlib import sha256
import re

BUNDLE_SCHEMA = 'openpine.library-bundle.1'
GENERATED_PREFIX = '__openpine_library_'
MAX_LIBRARIES = 16
PATH = re.compile(r'[A-Za-z_][A-Za-z_0-9]{0,63}/[A-Za-z_][A-Za-z_0-9]{0,63}/[1-9][0-9]{0,8}')
HASH = re.compile(r'[0-9a-f]{64}')


@dataclass(frozen=True)
class LibraryPin:
    path: str
    sha256: str
    language_version: int

    def __post_init__(self):
        if (type(self.path) is not str or not PATH.fullmatch(self.path)
                or type(self.sha256) is not str or not HASH.fullmatch(self.sha256)
                or type(self.language_version) is not int or self.language_version not in (5,6)):
            raise ValueError('Invalid Pine library identity.')


def sources(payload):
    if payload is None:
        return {}
    if (type(payload) is not dict or payload.keys() != {'schema_version','libraries'}
            or payload['schema_version'] != BUNDLE_SCHEMA or type(payload['libraries']) is not list
            or not 1 <= len(payload['libraries']) <= MAX_LIBRARIES):
        raise ValueError('Expected a pinned Pine library bundle with 1–16 sources.')
    result = {}
    size = 0
    for row in payload['libraries']:
        if (type(row) is not dict or row.keys() != {'path','sha256','source'}
                or type(row['source']) is not str):
            raise ValueError('Invalid Pine library source record.')
        pin = LibraryPin(row['path'],row['sha256'],5)
        encoded = row['source'].encode('utf-8')
        size += len(encoded)
        if pin.path in result or size > 65536 or sha256(encoded).hexdigest() != pin.sha256:
            raise ValueError('Duplicate library, mismatched source SHA-256 or library source limit exceeded.')
        result[pin.path] = (pin.sha256,row['source'])
    return result
