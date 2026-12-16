"""One cancellable maintenance worker per history service."""
from threading import Thread
import time


def _state(history):
    return dict(getattr(history,'partition_state',{'status':'idle'}))


def get(history,action,params):
    if action=='revisions':
        from packages.contracts.market import InstrumentKey
        from packages.contracts.marketdata import DataQuery
        required={'symbol','start','stop','timeframe'}
        if not required<=params.keys()<=required|{'profile','offset','limit'}:
            raise ValueError('Invalid candle revision query.')
        key=InstrumentKey.from_pine(params['symbol'])
        source=params.get('profile','rest')
        if source not in ('archive','auto','rest'):raise ValueError('Unknown history source.')
        query=DataQuery(key.pine_symbol,params['timeframe'],int(params['start']),int(params['stop']))
        return history.manager.market.revisions(query,namespace=key.profile+'.'+source+'.1',
                                                  offset=int(params.get('offset',0)),limit=int(params.get('limit',100)))
    if action!='summary' or set(params)-{'offset','limit'}:
        raise ValueError('Expected partition summary with optional offset and limit.')
    result=history.event_store().summary(int(params.get('offset',0)),int(params.get('limit',100)))
    with history.lock:
        return dict(result,maintenance=_state(history))


def _maintain(history,operation):
    try:
        result=history.event_store().maintain(operation,history.stopping.is_set)
        update=dict(status='succeeded',result=result)
    except InterruptedError:
        update=dict(status='interrupted')
    except Exception as exc:
        update=dict(status='failed',error=str(exc)[:512])
    with history.lock:
        history.partition_state.update(update,finished_at=time.time())


def post(history,action,payload):
    if (action!='maintain' or type(payload)!=dict or set(payload)!={'operation'}
            or payload['operation'] not in ('verify','compact','rebuild')):
        raise ValueError('Expected partition operation verify, compact or rebuild.')
    with history.lock:
        worker=getattr(history,'partition_thread',None)
        if history.stopping.is_set() or worker and worker.is_alive():
            raise ValueError('Partition maintenance unavailable or already running.')
        operation=payload['operation']
        history.partition_state=dict(status='running',operation=operation,started_at=time.time())
        thread=Thread(target=_maintain,args=(history,operation),name='openpine-partitions',daemon=True)
        history.partition_thread=thread
        thread.start()
        return _state(history)


def close(history):
    with history.lock:
        thread=getattr(history,'partition_thread',None)
    if thread:thread.join()
