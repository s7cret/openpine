"""Point-in-time catalogue and per-channel evidence for local HTTP clients."""
import time
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from packages.contracts.market import InstrumentKey, positive_decimal, asset_text, timestamp
from packages.storage import instrument_catalog as catalog


def _validate(terms):
    if type(terms) is not dict or not terms:
        raise ValueError('Expected non-empty contract terms.')
    result={}
    for name,value in terms.items():
        valid=False
        if name in ('listed_ms','delisted_ms','expiry_ms'):
            valid=timestamp(value)
        elif name in ('last_trade_date','delivery_date'):
            valid=type(value) is str and date.fromisoformat(value).isoformat()==value
        elif name in ('multiplier','strike','tick_size','quantity_step'):
            value=positive_decimal(str(value))
            valid=True
        elif name=='settlement':
            valid=asset_text(value)
        elif name in ('underlying','asset_code','board'):
            valid=type(value) is str and 0<len(value)<=64 and value.isprintable()
        elif name=='inverse':
            valid=type(value) is bool
        elif name=='right':
            valid=value in ('call','put')
        elif name=='timezone' and type(value) is str:
            try:ZoneInfo(value)
            except ZoneInfoNotFoundError as e:raise ValueError('Unknown timezone.') from e
            valid=True
        elif name=='holidays':
            valid=(type(value) is list and len(value)<=1000 and
                   all(type(v) is str and v==date.fromisoformat(v).isoformat() for v in value))
            if valid:value=sorted(set(value))
        elif name=='sessions':
            # ISO weekday 1..7 and local minutes. End may spill into the next day.
            valid=(type(value) is list and len(value)<=100 and all(type(r) is list and len(r)==3
                   and all(type(v) is int for v in r) and 1<=r[0]<=7 and 0<=r[1]<1440
                   and r[1]<r[2]<=r[1]+1440 for r in value))
        if not valid:raise ValueError('Invalid instrument term '+str(name))
        result[name]=value
    for end in ('delisted_ms','expiry_ms'):
        if end in result and result.get('listed_ms',-1)>=result[end]:raise ValueError('Inverted listing dates.')
    return result


def observe_terms(history,key,channel,rows,identifier):
    if channel!='expiry' or len(rows)!=1:return
    data=rows[0]
    terms={k:data[k] for k in ('expiry_ms','multiplier','inverse','settlement','strike','right','board',
        'underlying','asset_code','last_trade_date','delivery_date') if k in data}
    if 'option_type' in data:terms['right']=data['option_type']
    repo=history.repository
    at=time.time_ns()//1000000
    if terms and repo.instrument(key,as_of=at):
        catalog.add_terms(repo,key,at,_validate(terms),'expiry:'+identifier)


def _matrix(history):
    output=[]
    for p in history.capabilities():
        cells={}
        for channel,entry in p['coverage'].items():
            status={'OBSERVED':'VERIFIED','UNVERIFIED':'UNVERIFIED','RESTRICTED':'RESTRICTED'}.get(entry['status'],entry['status'])
            cells[channel]=dict(entry,status=status)
        profile=p['exchange']+'.'+p['market']
        latest=history.scanner.load('quotes:'+profile,{})
        if latest.get('partial') and 'quotes.sample' in cells:
            cells['quotes']=dict(status='PARTIAL',evidence=dict(task_id=latest.get('task_id'),reason=latest.get('reason')))
        elif p.get('quote_scope')=='BTC' and cells.get('quotes',{}).get('status')=='VERIFIED':
            cells['quotes']['status']='PARTIAL'
        failures=history.scanner.load('failed:'+profile,{})
        for name,f in failures.items():
            current=cells.get(name,{})
            if f.get('manifest_sha256')!=p['manifest_sha256']:continue
            if (current.get('evidence') or {}).get('observed_at',0)>=f['observed_at']:continue
            cells[name]=dict(status=f['status'],evidence=f)
        states={c['status'] for c in cells.values()}
        status=next(iter(states)) if len(states)==1 else 'PARTIAL' if states & {'PARTIAL','VERIFIED'} else (
            'UNAVAILABLE' if 'UNAVAILABLE' in states else 'UNVERIFIED')
        output.append(dict(profile=profile,sample=p['sample'],manifest_sha256=p['manifest_sha256'],
                           status=status,channels=cells))
    return output


def failure(history,payload,error,task_id):
    """Retain the latest negative observation per channel, separate from positive proof."""
    if 'instrument' not in payload:return
    from packages.marketdata.registry import manifest
    k=InstrumentKey.from_payload(payload['instrument'])
    version=payload['schema_version']
    channel={'openpine.quotes.1':'quotes','openpine.venue-catalog.1':'catalog'}.get(version)
    if version=='openpine.venue-events.1':channel='rest.'+payload['channel']
    if channel is None:return
    status='RESTRICTED' if 'HTTP 403' in str(error) or 'HTTP 451' in str(error) else 'UNAVAILABLE'
    with history.manager.db.transaction():
        name='failed:'+k.profile
        cells=history.scanner.load(name,{})
        cells[channel]=dict(task_id=task_id,status=status,observed_at=time.time_ns()//1000000,
                          error=type(error).__name__,manifest_sha256=manifest(k.exchange,k.market)['manifest_sha256'])
        history.scanner.save(name,cells)


def get(history,action,params):
    repo=history.repository
    if action=='matrix':return _matrix(history)
    at=int(params['as_of']) if 'as_of' in params else None
    if action=='catalog':
        return catalog.page(repo,q=params.get('q',''),profile=params.get('profile',''),after=params.get('after',''),
            limit=int(params.get('limit',100)),as_of=at,trading=params.get('trading')=='1')
    if action=='details':
        symbol=params['symbol']
        k=InstrumentKey.from_pine(symbol)
        meta=repo.instrument(k,as_of=at)
        seen=set()
        while not meta or meta.status=='RENAMED':
            if symbol in seen or len(seen)>=32:raise ValueError('Cyclic or excessive alias chain.')
            seen.add(symbol)
            alias=repo.resolve_alias(symbol,as_of=at) if symbol==symbol.upper() and len(symbol.split(':')[1])<=64 else None
            if not alias:break
            k=alias
            symbol=k.pine_symbol
            meta=repo.instrument(k,as_of=at)
        if not meta:raise ValueError('No instrument at this date.')
        terms=catalog.revisions(repo,k,at)
        bases=('BTC','XBT') if meta.base_asset in ('BTC','XBT') else (meta.base_asset,)
        candidates=[catalog.page(repo,base=base,as_of=at,trading=True,limit=1000) for base in bases]
        related,alternatives=[],[]
        for row in (r for batch in candidates for r in batch['rows']):
            other=InstrumentKey.from_payload(row['instrument'])
            if other==k or k.price_kind!=other.price_kind:continue
            if other.market==k.market=='spot' and row['quote_asset']==meta.quote_asset:
                alternatives.append(other.pine_symbol)
            else:related.append(other.pine_symbol)
        return dict(instrument=dict(meta.payload(),symbol=k.pine_symbol,terms=terms[0]['terms'] if terms else {}),
                    versions=[r for r in repo.versions(k,200) if r['observed_at']<=catalog.cutoff(at)],
                    terms_versions=terms,aliases=catalog.aliases(repo,k,at),alternatives=alternatives,
                    related=related,truncated=any(batch['next'] for batch in candidates))
    raise ValueError('Unknown instrument query.')


def post(history,action,payload):
    if type(payload) is not dict:raise ValueError('Invalid instrument request.')
    if action=='probe' and payload.keys()=={'profile'}:return history.scanner.refresh([payload['profile']])[0]
    repo=history.repository
    if action=='dividends' and payload.keys()=={'symbol','iss'}:
        from packages.marketdata.moex_venue import dividend_schedule
        from packages.contracts.wire import digest
        key=InstrumentKey.from_pine(payload['symbol'])
        rows=dividend_schedule(key,payload['iss'])
        if not rows:raise ValueError('Empty dividend import.')
        source=digest(payload['iss'])
        received=time.time_ns()//1000000
        imported=[dict(row,source='iss_file',source_sha256=source) for row in rows]
        return history.event_store().save(key,'dividends',tuple(imported),received)
    if action=='rename' and payload.keys()=={'symbol','alias','observed_at'}:
        return catalog.rename(repo,InstrumentKey.from_pine(payload['symbol']),payload['alias'],payload['observed_at'])
    if action=='terms' and payload.keys()=={'symbol','observed_at','terms'}:
        key=InstrumentKey.from_pine(payload['symbol'])
        with repo.db.transaction():
            prior=catalog.revisions(repo,key)
            terms=_validate(payload['terms'])
            _validate({**(prior[0]['terms'] if prior else {}),**terms})
            return catalog.add_terms(repo,key,payload['observed_at'],terms,'manual')
    raise ValueError('Invalid instrument operation.')
