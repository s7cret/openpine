"""Local Pine documents and immutable revisions in the backed-up settings table."""
from hashlib import sha256
import re
import time
import unicodedata
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from packages.contracts.wire import canonical, loads


_HEAD = 'terminal:script:head:'
_BODY = 'terminal:script:revision:'
_NAME = 'terminal:script:name:'
_ID = r'[0-9a-f]{32}'


class Conflict(ValueError):
    def __init__(self, message, current):
        super().__init__(message)
        self.current = current


def _lookup(db, key):
    rows = db.execute('SELECT value FROM settings WHERE name=?', (key,))
    return loads(rows[0][0]) if rows else None


def _name(value):
    if type(value) is not str:
        raise ValueError('Укажите имя скрипта.')
    base = re.sub(r'(?i)\.pine$', '', unicodedata.normalize('NFC',value.strip())).strip()
    if (not 1 <= len(base) <= 100 or base.endswith('.')
            or re.search(r'[\\/:*?"<>|\x00-\x1f\x7f]',base)
            or re.fullmatch(r'(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?',base)):
        raise ValueError('Укажите допустимое имя файла длиной до 100 символов.')
    return base+'.pine'


def catalogue(db):
    heads = [loads(raw) for (raw,) in db.execute(
        'SELECT value FROM settings WHERE name GLOB ?', (_HEAD+'*',))]
    return sorted(heads,key=lambda h:(h['at'],h['id']),reverse=True)


def read(db, key, revision=None):
    if not isinstance(key,str) or not re.fullmatch(_ID,key):
        raise ValueError('Некорректный идентификатор скрипта.')
    if revision is not None and (type(revision) is not int or not 1 <= revision < 2**63):
        raise ValueError('Некорректный номер версии.')
    with db.transaction():
        head = _lookup(db,_HEAD+key)
        if not head or revision and revision > head['revision']:
            return None
        return _lookup(db,_BODY+key+':'+str(revision or head['revision']))


def change(db, payload):
    if type(payload) is not dict:
        raise ValueError('Некорректная операция со скриптом.')
    action = payload.get('action')
    fields = {'action','id','revision'}
    if action == 'save':
        fields.update(('name','code'))
    if action not in ('save','delete') or set(payload) != fields:
        raise ValueError('Некорректные поля скрипта.')
    key, expected = payload['id'],payload['revision']
    if key is None:
        if action != 'save' or expected is not None:
            raise ValueError('Для нового скрипта не указывайте версию.')
    elif (type(key) is not str or not re.fullmatch(_ID,key)
          or type(expected) is not int or not 1 <= expected < 2**63):
        raise ValueError('Требуются идентификатор и версия скрипта.')
    if action == 'save':
        name = _name(payload['name'])
        code = payload['code']
        if type(code) is not str or len(code.encode('utf-8')) > 65536:
            raise ValueError('Размер скрипта ограничен 64 КиБ.')
        fingerprint = sha256(code.encode('utf-8')).hexdigest()
    with db.transaction():
        previous = _lookup(db,_HEAD+key) if key else None
        if key and (not previous or expected != previous['revision']):
            raise Conflict('Скрипт изменён или удалён. Откройте свежую версию или сохраните копию.',previous)
        if action == 'delete':
            db.execute('DELETE FROM settings WHERE name IN (?,?) OR name GLOB ?',
                       (_HEAD+key,_NAME+previous['name'].casefold(),_BODY+key+':*'))
            return dict(deleted=key)
        owner = _lookup(db,_NAME+name.casefold())
        if owner and owner != key:
            raise Conflict('Скрипт с таким именем уже существует.',_lookup(db,_HEAD+owner))
        if previous:
            if previous['name'] != name:
                raise ValueError('Для смены имени используйте «Сохранить как…».')
            if previous['hash'] == fingerprint:
                return previous
        else:
            key = uuid4().hex
            db.execute('INSERT INTO settings(name,value) VALUES(?,?)',(_NAME+name.casefold(),canonical(key)))
        version = re.search(r'(?m)^\s*//@version\s*=\s*(\d{1,2})\b',code)
        kind = re.search(r'(?m)^\s*(indicator|study|strategy|library)\s*\(',code)
        kind = kind[1] if kind else 'script'
        head = dict(id=key,revision=(expected or 0)+1,name=name,hash=fingerprint,
                    at=time.time_ns()//1_000_000,version=int(version[1]) if version else 1,
                    kind='indicator' if kind == 'study' else kind)
        db.execute('INSERT INTO settings(name,value) VALUES(?,?)',
                   (_BODY+key+':'+str(head['revision']),canonical(dict(head,code=code))))
        db.execute('INSERT OR REPLACE INTO settings(name,value) VALUES(?,?)',(_HEAD+key,canonical(head)))
        return head


def get(handler, path):
    db = handler.server.jobs.db
    query = parse_qs(urlsplit(handler.path).query,strict_parsing=True,keep_blank_values=True)
    if path == '/api/scripts' and not query:
        return handler.send(200,catalogue(db))
    match = re.fullmatch('/api/scripts/('+_ID+')',path)
    if not match or query and (set(query) != {'revision'} or len(query['revision']) != 1):
        raise ValueError('Некорректный адрес скрипта.')
    doc = read(db,match[1],int(query['revision'][0]) if query else None)
    if doc is None:
        return handler.send(404,dict(diagnostics=[dict(code='SCRIPT_NOT_FOUND',message='Скрипт или версия не найдены.')]))
    handler.send(200,doc)


def post(handler, payload):
    try:
        result = change(handler.server.jobs.db,payload)
    except Conflict as error:
        return handler.send(409,dict(current=error.current,
                            diagnostics=[dict(code='SCRIPT_CONFLICT',message=str(error))]))
    handler.send(200,result)
