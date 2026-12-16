"""Bounded transfer shelf backed by the same durable acquisition checkpoints."""
from packages.contracts.calendar import floor_open
from packages.contracts.market import InstrumentKey
from packages.contracts.wire import loads
from packages.marketdata.coverage import count_slots, first_open
from .instrument_routes import cache_rows

ROUTE = '/api/studio/transfers'
HISTORY = 'openpine.history-request.1'
KINDS = {HISTORY:'history', 'openpine.quotes.1':'quotes',
         'openpine.catalog-acquisition.1':'catalog', 'openpine.venue-catalog.1':'catalog'}
ACTIVE = ('running','queued')


def describe(history, state, req):
    kind = KINDS[req['schema_version']]
    key = InstrumentKey.from_payload(req['instrument']) if 'instrument' in req else None
    status = state['status']
    paused = (state['cancel_requested'] or status=='cancelled') and history.scanner.load(
        'studio-pause:'+state['task_id'],False)
    if status == 'cancelled' and paused:
        status = 'paused'
    elif state['cancel_requested'] and status in ACTIVE:
        status = 'pausing' if paused else 'cancelling'
    item = {k:state.get(k) for k in ('task_id','created_at','updated_at','bars','pages','snapshot_id',
                                      'error','waiting','quotes','partial','catalog','attempts','cursor')}
    item.update(kind=kind, status=status, profile=key.profile if key else 'binance.spot')
    if kind!='history':
        return item
    tf = req['timeframe']
    start,end = req['start_ms'],req['end_ms']
    item.update(symbol=key.pine_symbol,timeframe=tf,start=start,end=end,expected=None,confirmed=None)
    report = state.get('coverage')
    if report:
        gaps = report['counts']['missing_candle']+report['counts']['not_fetched']
        item.update(confirmed=report['bars'],expected=report['bars']+gaps,gaps=gaps)
    elif state.get('as_of') and key.exchange!='moex':
        # No row scans during polling. If a partly superseded sparse chunk
        # cannot be counted from its manifest, defer to final coverage.
        first = state['first_available_ms']
        left = max(first_open(start,tf),floor_open(first,tf) if first is not None else start)
        item['expected'] = count_slots(left,end,tf)
        cache = cache_rows(history,tf,left,end,key=key,source=req['source'])
        item['confirmed'] = cache.get(key.pine_symbol,{}).get('count',0)
    return item


def listing(history):
    rows = history.manager.db.execute(
        """SELECT state,request FROM data_tasks
        WHERE json_extract(CAST(request AS TEXT),'$.schema_version') IN (?,?,?,?)
        ORDER BY status IN ('running','queued') DESC, created_at DESC LIMIT 64""",tuple(KINDS))
    return dict(tasks=[describe(history,loads(state),loads(request)) for state,request in rows])


def control(history, action, identifier):
    if action not in ('pause','cancel','resume','restart','gaps'):
        raise ValueError('Неизвестная операция загрузки.')
    with history.lock, history.manager.db.transaction():
        repo = history.repository
        state = history.status(identifier)
        req = repo.request(identifier)
        if req.get('schema_version') not in KINDS:
            raise ValueError('Этот тип загрузки не поддерживается.')
        pause_key = 'studio-pause:'+identifier
        if action in ('cancel','pause'):
            if state['status'] not in ACTIVE and not (state['status']=='cancelled' and history.scanner.load(pause_key,False)):
                raise ValueError('Загрузка уже завершилась.')
            history.cancel(identifier)
            history.scanner.save(pause_key,action=='pause')
        elif action=='resume':
            if state['status'] not in ('cancelled','failed','interrupted'):
                raise ValueError('Загрузка ещё не остановлена.')
            # resume() bypasses submit(). Apply the same queue and duplicate checks.
            active = history.manager.db.execute(
                """SELECT count(*),sum(request_key=(SELECT request_key FROM data_tasks WHERE task_id=?))
                   FROM data_tasks WHERE status IN ('queued','running','interrupted') AND task_id<>?""",
                (identifier,identifier))[0]
            if active[0]>=32 or active[1]:
                raise ValueError('Очередь заполнена или эта загрузка уже выполняется.')
            history.scanner.save(pause_key,False)
            history.resume(identifier)
        else:
            if state['status'] in ACTIVE:
                raise ValueError('Сначала остановите загрузку.')
            if action=='gaps':
                if req['schema_version']!=HISTORY or not state['coverage']:
                    raise ValueError('Нет отчёта о покрытии.')
                holes = [[v['start_ms'],v['end_ms']] for v in state['coverage']['intervals']
                         if v['reason']=='missing_candle']
                if not holes and not state['coverage']['counts']['not_fetched']:
                    raise ValueError('Нет известных интервалов для догрузки.')
                req = dict(req,refresh=False,sync=dict(holes=holes,tail=0))
            elif req['schema_version']==HISTORY:
                req.pop('sync',None)
                req['refresh'] = True
            identifier = repo.submit(req)['task_id']
            history.wake.set()
        return dict(task_id=identifier)


def get(handler,path):
    if path!=ROUTE:
        return False
    with handler.server.jobs.limiter.slot('read'):
        value = listing(handler.server.history)
    handler.send(200,value)
    return True


def post(handler,path,payload):
    if path!=ROUTE and not path.startswith(ROUTE+'/'):
        return False
    if type(payload) is not dict or set(payload)!={'action','task_id'}:
        raise ValueError('Укажите действие и идентификатор загрузки.')
    action = payload['action']
    if path!=(ROUTE+'/'+action if action in ('pause','cancel','resume') else ROUTE):
        raise ValueError('Некорректный адрес запроса.')
    handler.send(202,control(handler.server.history,action,payload['task_id']))
    return True
