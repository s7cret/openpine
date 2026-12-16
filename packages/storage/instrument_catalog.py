"""Versioned auxiliary contract terms and keyset paging over the legacy catalogue."""
from dataclasses import replace
from packages.contracts.market import InstrumentKey, timestamp
from packages.contracts.wire import loads, canonical


def cutoff(value):
    if value is None:return 2**63-1
    if not timestamp(value):raise ValueError('Invalid catalogue observation time.')
    return value


def _prefix(key):
    return 'market:terms:'+key.key+':'


def revisions(repository,key,as_of=None):
    return repository._dated(_prefix(key),cutoff(as_of),200)


def add_terms(repository,key,observed_at,terms,origin):
    if not timestamp(observed_at):raise ValueError('Missing observation time.')
    with repository.db.transaction():
        if not repository.instrument(key,as_of=observed_at):raise ValueError('Unknown instrument at this date.')
        previous=repository._dated(_prefix(key),None)
        current=previous[0] if previous else {}
        item=dict(observed_at=observed_at,origin=origin,terms={**current.get('terms',{}),**terms})
        if current==item:return item
        if observed_at<=current.get('observed_at',-1):raise ValueError('Conflicting or stale contract revision.')
        repository.db.execute('INSERT INTO settings(name,value) VALUES(?,?)',
                              (_prefix(key)+f'{observed_at:019d}',canonical(item)))
        return item


def rename(repository,key,alias,observed_at):
    """Treat the old and new tickers as distinct, retaining dated alias resolution."""
    old=InstrumentKey.from_pine(alias)
    if (old==key or old.market!=key.market or old.exchange!=key.exchange or old.price_kind!=key.price_kind
            or alias!=old.pine_symbol or not timestamp(observed_at)):
        raise ValueError('Rename requires distinct tickers in one market.')
    with repository.db.transaction():
        before=repository.instrument(old,as_of=observed_at)
        after=repository.instrument(key,as_of=observed_at)
        if not after or after.status in ('DELISTED','UNAVAILABLE','RENAMED') or not before or before.quote_asset!=after.quote_asset:
            raise ValueError('Both tickers must be known in the same quote currency.')
        if before.status!='RENAMED':
            repository.upsert_instrument(replace(before,status='RENAMED',observed_at=observed_at))
        repository.bind_alias(alias,key,observed_at)
        name='market:rename:'+key.key+':'+f'{observed_at:019d}:'+old.symbol
        repository.db.execute('INSERT OR IGNORE INTO settings(name,value) VALUES(?,?)',
                              (name,canonical(dict(alias=alias,observed_at=observed_at))))
    return dict(alias=alias,symbol=key.pine_symbol,observed_at=observed_at)


def aliases(repository,key,as_of):
    prefix='market:rename:'+key.key+':'
    return [loads(row[0]) for row in repository.db.execute(
        'SELECT value FROM settings WHERE name BETWEEN ? AND ? ORDER BY name DESC LIMIT 200',
        (prefix,prefix+f'{cutoff(as_of):019d}:~'))]


def page(repository,*,q='',profile='',after='',limit=100,as_of=None,trading=False,base=''):
    """Both metadata and extended terms use knowledge time before filtering and LIMIT."""
    t=cutoff(as_of)
    if (not all(type(v) is str for v in (q,profile,after,base)) or len(q)>64 or len(after)>128
            or type(limit) is not int or not 1<=limit<=1000 or type(trading) is not bool):
        raise ValueError('Invalid catalogue page.')
    prefix=''
    if profile:
        e,_,m=profile.partition('.')
        InstrumentKey(e,m,'SAMPLE')
        prefix=e+'/'+m+'/'
    upper=prefix[:-1]+'0' if prefix else '~'
    # Never infer the historical universe from today's survivors. A vanished
    # instrument is retained with a dated inactive observation by the publisher.
    query="""
        WITH visible AS (
          SELECT instrument_key k, CASE WHEN json_extract(CAST(metadata AS TEXT),'$.observed_at')<=:cut
            THEN metadata ELSE (SELECT value FROM settings WHERE name BETWEEN
              'market:versions:'||instrument_key||':' AND 'market:versions:'||instrument_key||':'||:stamp
              ORDER BY name DESC LIMIT 1) END raw
          FROM market_instruments WHERE instrument_key>=:prefix AND instrument_key<:upper
            AND instrument_key>:after AND instr(upper(instrument_key),:q)>0
        ), enriched AS (
          SELECT k,raw,(SELECT value FROM settings WHERE name BETWEEN
            'market:terms:'||k||':' AND 'market:terms:'||k||':'||:stamp
            ORDER BY name DESC LIMIT 1) terms FROM visible WHERE raw IS NOT NULL
            AND (:base='' OR json_extract(CAST(raw AS TEXT),'$.base_asset')=:base)
        )
        SELECT k,raw,terms FROM enriched WHERE (:active=0 OR (
          json_extract(CAST(raw AS TEXT),'$.status') IN ('TRADING','A') AND
          coalesce(json_extract(CAST(terms AS TEXT),'$.terms.listed_ms'),0)<=:cut AND
          coalesce(json_extract(CAST(terms AS TEXT),'$.terms.delisted_ms'),9223372036854775807)>:cut AND
          coalesce(json_extract(CAST(terms AS TEXT),'$.terms.expiry_ms'),9223372036854775807)>:cut))
          ORDER BY k LIMIT :lim
    """
    now=t
    if as_of is None:
        import time
        now=time.time_ns()//1000000
    data=repository.db.execute(query,dict(prefix=prefix,upper=upper,after=after,q=q.upper(),cut=now,
                                          stamp=f'{now:019d}',lim=limit+1,active=int(trading),base=base))
    rows=[]
    for _,raw,encoded in data[:limit]:
        row=loads(raw)
        key=InstrumentKey.from_payload(row['instrument'])
        revision=loads(encoded) if encoded else {}
        rows.append(dict(row,symbol=key.pine_symbol,profile=key.profile,terms=revision.get('terms',{}),
                         terms_observed_at=revision.get('observed_at')))
    return dict(rows=rows,next=data[limit-1][0] if len(data)>limit else None,as_of=now)
