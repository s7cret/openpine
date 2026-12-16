"""The terminal's private, disposable replay. All Pine runs use the normal worker."""
from collections import Counter, deque
from contextlib import ExitStack
from dataclasses import asdict
import heapq
from pathlib import Path
import tempfile
import threading

from apps.openpine.bootstrap import local_services
from apps.openpine.replay import Replays
from packages.contracts.calendar import next_open
from packages.contracts.contexts import MarketContext
from packages.contracts.realtime import MarketEvent, replay_id

BATCH = 2000
WINDOW = 128
_initialization = threading.Lock()


class Scratch:
    """Private catalog, shared host admission and worker supervision."""

    def __init__(self, owner, stack):
        self.owner = owner
        self.directory = Path(stack.enter_context(tempfile.TemporaryDirectory(
            dir=owner.directory, prefix='debug-replay-')))
        services = stack.enter_context(local_services(self.directory))
        self.db, self.objects = services.db, services.objects

    def __getattr__(self, name):
        return getattr(self.owner, name)

    def copy(self, ref):
        if self.objects.put(self.owner.objects.get(ref)) != ref:
            raise ValueError('Replay input identity mismatch.')


def closed(source, context, offset, primary):
    for bar in source.rows(offset=offset, limit=BATCH):
        end = next_open(bar.time, context['timeframe'])
        yield end, int(primary), context['context_id'], bar


def snapshot_events(sources, cursors, sequence):
    # At equal timestamps, requested contexts close before the primary.
    streams = [closed(source, context, cursors[context['context_id']], i == 0)
               for i, (source, context) in enumerate(sources)]
    try:
        for i, (end, _, key, bar) in enumerate(heapq.merge(*streams)):
            if i >= BATCH:
                break
            if None in (bar.open, bar.high, bar.low, bar.close, bar.volume):
                raise ValueError('Для Replay нужны полные свечи OHLCV.')
            yield MarketEvent(sequence+i, key, 'close', bar.time, end, 0,
                              bar.open, bar.high, bar.low, bar.close, bar.volume)
    finally:
        for stream in streams:
            stream.close()


class Playback:
    def __init__(self, server, stack, payload):
        self.scratch = scratch = Scratch(server.jobs, stack)
        self.service = Replays(scratch)
        self.repo = self.service.repository
        self.origin = server.replays.repository
        self.recording = payload.get('replay_id')
        self.job = payload.get('job_id')
        self.sources = []
        if self.recording is not None:
            config = self.origin.config(replay_id(self.recording))
            self.total_events = self.origin.row(self.recording)[3]
            if not self.total_events:
                raise ValueError('В записи нет обновлений.')
            for key in ('artifact_ref', 'input_ref', 'corporate_snapshot_id', 'fx_snapshot_id'):
                if config.get(key):
                    scratch.copy(config[key])
            self.key = self.repo.create(config)
        else:
            request = server.jobs.request(replay_id(self.job))
            if server.jobs.get(self.job)['status'] != 'succeeded':
                raise ValueError('Сначала завершите исторический расчёт.')
            if request.get('magnifier') or request.get('evaluation_window'):
                raise ValueError('Для запуска с уточнением баров или окном оценки выберите запись Replay.')
            source = server.store.source(request['snapshot_id'])
            self.total_bars = source.identity.count
            context = request.get('primary_context') or asdict(MarketContext(
                source.identity.context_id, source.identity.symbol, source.identity.timeframe,
                source.manifest['provenance']['provider']))
            self.sources.append((source, context))
            for binding in request.get('contexts', []):
                self.sources.append((server.store.source(binding['snapshot_id']), binding['context']))
            content = server.jobs.objects.get(request['input_ref'])
            scratch.copy(request['input_ref'])
            if 'artifact_ref' in content:
                scratch.copy(content['artifact_ref'])
            config = dict(input_ref=request['input_ref'], contexts=[c for _, c in self.sources],
                          primary_id=context['context_id'], broker_settings=request.get('broker_settings'),
                          timeout_seconds=request['timeout_seconds'])
            for key in ('settings', 'inputs', 'fx_snapshot_id', 'corporate_snapshot_id'):
                if request.get(key) is not None:
                    config[key] = request[key]
                    if key.endswith('_snapshot_id'):
                        scratch.copy(request[key])
            self.key = self.service.create(config)['replay_id']
        self.primary = config['primary_id']
        self.cursors = Counter()
        self.candles = deque(maxlen=WINDOW)
        self.markers = deque(maxlen=32)
        self.save()

    def save(self):
        # The catalog and objects belong exclusively to this temporary session.
        # Save only bounded cursor metadata and a reference to the worker state.
        _, checkpoint, sequence, _, _, raw = self.repo.row(self.key)
        self.markers.append((checkpoint, sequence, raw, self.cursors.copy(), self.candles.copy()))

    def rewind(self):
        if len(self.markers) < 2:
            raise ValueError('Нет более ранней контрольной точки.')
        checkpoint, sequence, raw, cursors, candles = self.markers[-2]
        with self.repo.db.transaction():
            self.repo.db.execute('UPDATE replays SET checkpoint_ref=?,applied=?,state=? WHERE replay_id=?',
                                 (checkpoint, sequence, raw, self.key))
            self.repo.checkpoint(self.key)  # Validate the selected chain and engine cursor.
        self.markers.pop()
        self.cursors, self.candles = cursors.copy(), candles.copy()

    def advance(self, target=None, update=False, steps=1):
        state = self.service.status(self.key)
        begin = state['sequence'] + 1
        if self.recording:
            events = self.origin.events(self.recording, begin, min(self.total_events, begin+BATCH))
        else:
            if update:
                raise ValueError('У снимка нет внутрибаровых обновлений.')
            if state['confirmed_bars'] >= self.total_bars:
                return
            target = min(self.total_bars, target or state['confirmed_bars'] + steps)
            events = snapshot_events(self.sources, self.cursors, begin)
        selected = []
        confirmed = state['confirmed_bars']
        try:
            for event in events:
                selected.append(event)
                if event.context_id == self.primary and event.kind == 'close':
                    confirmed += 1
                if (update and len(selected)>=steps) or (not update and confirmed >= (target or state['confirmed_bars'] + steps)):
                    break
        finally:
            events.close()
        if not selected:
            return
        # A rewind leaves the accepted tape immutable. Append validates duplicates.
        self.service.append(self.key, [event.payload() for event in selected])
        state = self.service.advance(self.key, max_events=len(selected), checkpoint_every=BATCH+1)
        if state['sequence'] != selected[-1].sequence:
            raise ValueError('Replay worker did not reach the requested cursor.')
        for event in selected:
            self.cursors[event.context_id] += 1
            if event.context_id != self.primary:
                continue
            if self.candles and self.candles[-1]['time'] == event.time:
                self.candles.pop()
            self.candles.append(dict(time=event.time, open=event.open, high=event.high,
                                     low=event.low, close=event.close, volume=event.volume,
                                     preview=event.kind != 'close'))
        self.save()

    def view(self):
        state = self.service.status(self.key)
        confirmed, sequence = state['confirmed_bars'], state['sequence']
        done = sequence + 1 >= self.total_events if self.recording else confirmed >= self.total_bars
        count = min(WINDOW, 5000 // max(1, len(state['outputs'])))
        start = max(0, confirmed - count)
        page = self.service.view(self.key, 'chart', start, count, styled=True) if confirmed and count else {'rows': []}
        current = next(self.repo.events(self.key, sequence, sequence+1)) if sequence >= 0 else None
        return dict(session=self.key, sequence=sequence, confirmed=confirmed, done=done,
                    checkpoint=state['checkpoint_ref'], can_back=len(self.markers)>1,
                    bars=list(self.candles), event=current.payload() if current else None,
                    rows=page['rows'], preview=(state.get('preview') or {}).get('outputs', []),
                    outputs=[{'id':o['output_id'], 'title':o.get('title')} for o in state['outputs']],
                    recorded=bool(self.recording), equity=((state.get('simulation') or {}).get('statistics') or {}).get('equity'))

    def compare(self):
        if not self.job:
            raise ValueError('Сравнение доступно для исторического запуска.')
        view = self.view()
        index = view['confirmed'] - 1
        if index < 0:
            raise ValueError('Ещё нет закрытых баров.')
        page = self.scratch.owner.chart(self.job, index, 1)
        replay = {site: val for i, _, site, val in view['rows'] if i == index}
        comparison = []
        for output in page['outputs']:
            site = output['output_id']
            if not output.get('values'):
                continue
            value = output['values'][0]
            comparison.append(dict(title=output.get('title') or site, historical=value,
                                   replay=replay.get(site), equal=site in replay and value == replay[site]))
        return dict(index=index, time=page['bars'][0]['time'], outputs=comparison)


class DebugReplay:
    """One active playback per local terminal. Stale controls cannot advance a replacement."""

    def __init__(self, server):
        self.server = server
        self.lock = threading.RLock()
        self.stack = ExitStack()
        self.active = None

    def close(self):
        with self.lock:
            self.active = None
            self.stack.close()

    def action(self, payload):
        if type(payload) is not dict:
            raise ValueError('Provide a replay action.')
        action = payload.get('action')
        target = payload.get('target')
        with self.lock:
            if action == 'start':
                if payload.keys() not in ({'action','job_id','target'}, {'action','replay_id','target'}):
                    raise ValueError('Select one replay source.')
                if type(target) is not int or not 0 <= target <= 10_000_000:
                    raise ValueError('Invalid start cursor.')
                with ExitStack() as stack:
                    candidate = Playback(self.server, stack, payload)
                    if not candidate.recording and target >= candidate.total_bars:
                        raise ValueError('Укажите первый бар в пределах снимка.')
                    if target:
                        candidate.advance(target)
                    result = candidate.view()
                    self.close()
                    self.active, self.stack = candidate, stack.pop_all()
                    return result
            run = self.active
            if run is None or payload.get('session') != run.key:
                raise ValueError('Откройте воспроизведение заново.')
            optional = {'steps'} if action in ('bar', 'update') else set()
            if payload.keys()-optional != {'session', 'action', 'sequence'} or type(payload['sequence']) is not int:
                raise ValueError('Provide an exact replay cursor.')
            steps = payload.get('steps', 1)
            if type(steps) is not int or not 1 <= steps <= BATCH:
                raise ValueError('Invalid playback stride.')
            if payload['sequence'] != run.repo.row(run.key)[2]:
                raise ValueError('Позиция воспроизведения изменилась.')
            if action == 'close':
                self.close()
                return {'closed':True}
            if action == 'compare':
                return run.compare()
            if action == 'back':
                run.rewind()
            elif action in ('bar', 'update'):
                run.advance(update=action == 'update', steps=steps)
            elif action != 'view':
                raise ValueError('Unknown playback action.')
            return run.view()


def post(handler, path, payload):
    if path != '/api/debug/replay':
        return False
    server = handler.server
    with _initialization:
        if not hasattr(server, 'debug_replay'):
            server.debug_replay = DebugReplay(server)
    handler.send(200, server.debug_replay.action(payload))
    return True
