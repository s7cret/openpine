"""Versioned local terminal layouts. A workspace contains editor text, never executable HTML."""
import re
from packages.contracts.wire import canonical,digest,loads

PREFIX='terminal:workspace:'


def catalogue(db):
    result=[]
    for name,value in db.execute("SELECT name,value FROM settings WHERE name GLOB 'terminal:workspace:*' ORDER BY name"):
        item=loads(value)
        result.append(dict(name=name[len(PREFIX):],revision=digest(item)))
    return result


def change(db,payload):
    if type(payload)!=dict or set(payload)-{'name','revision','action','state'}:
        raise ValueError('Invalid workspace request.')
    name=payload.get('name')
    if type(name)!=str or not re.fullmatch(r'[\w .()-]{1,60}',name) or name.strip()!=name:
        raise ValueError('Укажите название до 60 символов без специальных знаков.')
    action=payload.get('action')
    key=PREFIX+name
    with db.transaction():
        rows=db.execute('SELECT value FROM settings WHERE name=?',(key,))
        current=loads(rows[0][0]) if rows else None
        revision=digest(current) if current else None
        if action=='open' and current:return dict(name=name,revision=revision,state=current)
        if action!='validate' and payload.get('revision')!=revision:raise ValueError('Версия изменилась. Откройте актуальную раскладку.')
        if action=='delete' and current:
            db.execute('DELETE FROM settings WHERE name=?',(key,))
            return dict(deleted=name)
        if action not in ('save','validate'):raise ValueError('Неизвестная раскладка.')
        state=payload.get('state')
        if type(state)!=dict or state.get('schema')!=1 or len(canonical(state))>524288:
            raise ValueError('Размер рабочего пространства ограничен 512 КиБ.')
        tabs=state.get('tabs')
        if type(tabs)!=list or not 1<=len(tabs)<=24:raise ValueError('Expected 1..24 tabs.')
        for item in tabs:
            if (type(item)!=dict or type(item.get('text'))!=str or len(item['text'].encode())>65536
                    or type(item.get('name'))!=str or not 1<=len(item['name'])<=128):
                raise ValueError('Invalid Pine document.')
            for attr in ('folder','lastJob'):
                if attr in item and not isinstance(item[attr],str):
                    raise ValueError('Invalid document metadata.')
            revisions=item.get('revisions',[])
            if type(revisions)!=list or len(revisions)>12 or any(
                    type(v)!=dict or type(v.get('text'))!=str or len(v['text'].encode())>65536
                    or v.get('ref') and not re.fullmatch('[a-f0-9]{64}',v['ref']) for v in revisions):
                raise ValueError('Invalid editor revisions.')
        if state.get('ref') and not re.fullmatch('[a-f0-9]{64}',state['ref']):
            raise ValueError('Invalid snapshot.')
        if type(state.get('active',0))!=int or not 0<=state.get('active',0)<len(tabs):
            raise ValueError('Invalid active tab.')
        if action=='validate':return dict(valid=True)
        if not current and len(catalogue(db))>=32:raise ValueError('Максимум 32 рабочих пространства.')
        db.execute('INSERT OR REPLACE INTO settings(name,value) VALUES(?,?)',(key,canonical(state)))
        return dict(name=name,revision=digest(state))
