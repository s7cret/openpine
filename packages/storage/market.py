"""Short transactions for instrument discovery and resumable acquisition tasks."""

import re
import time
import uuid
from dataclasses import asdict, replace

from packages.contracts.market import InstrumentKey, InstrumentMetadata, timestamp
from packages.contracts.wire import canonical, digest, loads


class MarketRepository:
    def __init__(self, database): self.db = database

    def option_part(self,currency,observed):
        """One resumable, unpublished shard. Never use as a live catalogue."""
        name='market:deribit-options:1:'+currency
        result=self.db.execute('SELECT value FROM settings WHERE name=?',(name,))
        if not result:return None
        payload=loads(result[0][0])
        if digest(payload['rows'])!=payload['sha256']:raise ValueError('Damaged option shard.')
        if not 0<=observed-payload['as_of']<60000:return None
        return payload['as_of'],tuple(InstrumentMetadata.from_payload(r) for r in payload['rows'])

    def save_option_part(self,currency,observed,items):
        rows=[r.payload() for r in items]
        name='market:deribit-options:1:'+currency
        payload=canonical(dict(rows=rows,sha256=digest(rows),as_of=observed))
        if len(payload)>16*1024*1024:raise ValueError('Oversized contract partition.')
        self.db.execute('INSERT OR REPLACE INTO settings(name,value) VALUES(?,?)',(name,payload))

    def clear_option_parts(self):
        self.db.execute("DELETE FROM settings WHERE name GLOB 'market:deribit-options:1:*'")

    def replace_instruments(self, rows, scope='binance/spot/'):
        """Publish one complete, nonempty market and price-kind observation."""
        rows = tuple(rows)
        if not rows or any(type(row) is not InstrumentMetadata for row in rows):
            raise ValueError('Invalid or empty instrument catalogue.')
        first = rows[0]
        kind = first.instrument.price_kind
        if scope != first.instrument.exchange + '/' + first.instrument.market + '/':
            raise ValueError('Invalid catalogue scope.')
        seen = set()
        for row in rows:
            key = row.instrument.key
            if (not key.startswith(scope) or row.instrument.price_kind != kind
                    or row.observed_at != first.observed_at or key in seen):
                raise ValueError('Duplicate or mismatched catalogue observation.')
            seen.add(key)
        with self.db.transaction():
            old = {key: InstrumentMetadata.from_payload(loads(raw)) for key, raw in
                   self.db.execute('SELECT instrument_key,metadata FROM market_instruments '
                                   'WHERE instrument_key>=? AND instrument_key<?',
                                   (scope, scope[:-1] + '0')) if key.endswith('/' + kind)}
            for row in rows:
                self._publish(row, old.get(row.instrument.key))
            # Absence is evidence of unavailability as of this poll, not proof
            # of the actual delisting date. Preserve explicit delisted status.
            for key in old.keys() - seen:
                if old[key].status not in ('UNAVAILABLE', 'DELISTED'):
                    self._publish(replace(old[key], status='UNAVAILABLE',
                                          observed_at=first.observed_at), old[key])

    def _publish(self, row, previous):
        key = row.instrument.key
        if previous is not None:
            if previous.first_available_ms is not None:
                row = replace(row, first_available_ms=previous.first_available_ms)
            if row == previous:
                return
            if row.observed_at <= previous.observed_at:
                raise ValueError('Stale or conflicting instrument observation.')
            # The current row stays in its original v17 table. Superseded
            # observations use the existing indexed, backed-up settings store.
            name = f'market:versions:{key}:{previous.observed_at:019d}'
            self.db.execute('INSERT INTO settings(name,value) VALUES(?,?)',
                            (name, canonical(previous.payload())))
        self.db.execute('INSERT OR REPLACE INTO market_instruments VALUES(?,?)',
                        (key, canonical(row.payload())))

    def _dated(self, prefix, as_of, limit=1):
        if as_of is None:
            as_of = 2**63 - 1
        if not timestamp(as_of) or type(limit) is not int or not 1 <= limit <= 200:
            raise ValueError('Invalid dated catalogue lookup.')
        return [loads(raw) for (raw,) in self.db.execute(
            'SELECT value FROM settings WHERE name BETWEEN ? AND ? ORDER BY name DESC LIMIT ?',
            (prefix, prefix + f'{as_of:019d}', limit))]

    def instrument(self, instrument, *, as_of=None):
        if type(instrument) is not InstrumentKey or as_of is not None and not timestamp(as_of):
            raise ValueError('Invalid instrument lookup.')
        with self.db.lock:
            rows = self.db.execute('SELECT metadata FROM market_instruments WHERE instrument_key=?', (instrument.key,))
            if not rows:
                return None
            row = InstrumentMetadata.from_payload(loads(rows[0][0]))
            if as_of is None or row.observed_at <= as_of:
                return row
            older = self._dated('market:versions:' + instrument.key + ':', as_of)
            return InstrumentMetadata.from_payload(older[0]) if older else None

    def versions(self, instrument, limit=100):
        with self.db.lock:
            current = self.instrument(instrument)
            older = self._dated('market:versions:' + instrument.key + ':', None, limit)
            return [current.payload(), *older][:limit] if current else []

    @staticmethod
    def _alias_prefix(alias):
        if type(alias) is not str or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,30}:[A-Z0-9][A-Z0-9_.-]{0,63}', alias):
            raise ValueError('Use an explicit EXCHANGE:ALIAS.')
        return 'market:aliases:' + alias + ':'

    def bind_alias(self, alias, instrument, observed_at):
        prefix = self._alias_prefix(alias)
        with self.db.transaction():
            if (not timestamp(observed_at) or not self.instrument(instrument, as_of=observed_at)
                    or alias.split(':')[0] != instrument.exchange.upper()):
                raise ValueError('Alias must target a known instrument on its exchange.')
            name = prefix + f'{observed_at:019d}'
            payload = canonical(asdict(instrument))
            self.db.execute('INSERT OR IGNORE INTO settings(name,value) VALUES(?,?)', (name, payload))
            if self.db.execute('SELECT value FROM settings WHERE name=?', (name,)) != [(payload,)]:
                raise ValueError('Conflicting alias binding.')

    def resolve_alias(self, alias, *, as_of=None):
        rows = self._dated(self._alias_prefix(alias), as_of)
        return InstrumentKey.from_payload(rows[0]) if rows else None

    def first_available(self, instrument, timestamp):
        with self.db.transaction():
            row = self.instrument(instrument)
            if row is not None:
                row = replace(row, first_available_ms=timestamp)
                self.db.execute('UPDATE market_instruments SET metadata=? WHERE instrument_key=?',
                                (canonical(row.payload()), instrument.key))

    def upsert_instrument(self, row):
        if type(row) is not InstrumentMetadata:
            raise ValueError('Invalid instrument metadata.')
        with self.db.transaction():
            self._publish(row, self.instrument(row.instrument))

    def search_instruments(self, query='', limit=100, *, as_of=None):
        if (type(query) is not str or len(query)>64 or type(limit) is not int or not 1<=limit<=200
                or as_of is not None and not timestamp(as_of)):
            raise ValueError('Invalid bounded instrument search.')
        # instr treats wildcard characters as literal text. A correlated lookup
        # can fall back to earlier versions without excluding legacy rows.
        if as_of is None:
            return [loads(raw) for (raw,) in self.db.execute(
                'SELECT metadata FROM market_instruments WHERE instr(upper(instrument_key),?)>0 '
                'ORDER BY instrument_key LIMIT ?', (query.upper(), limit))]
        return [loads(raw) for (raw,) in self.db.execute("""
            WITH candidates AS (
              SELECT instrument_key, CASE WHEN json_extract(CAST(metadata AS TEXT),'$.observed_at') <= ?
                  THEN metadata ELSE (SELECT value FROM settings
                      WHERE name BETWEEN 'market:versions:' || instrument_key || ':'
                                     AND 'market:versions:' || instrument_key || ':' || ?
                      ORDER BY name DESC LIMIT 1) END AS payload
              FROM market_instruments WHERE instr(upper(instrument_key),?)>0)
            SELECT payload FROM candidates WHERE payload IS NOT NULL ORDER BY instrument_key LIMIT ?
            """, (as_of, f'{as_of:019d}', query.upper(), limit))]

    def submit(self, request):
        key = digest(request)
        with self.db.transaction():
            rows = self.db.execute("SELECT state FROM data_tasks WHERE request_key=? AND status IN ('queued','running','interrupted')", (key,))
            if rows: return {**loads(rows[0][0]),'joined':True}
            if self.db.execute("SELECT count(*) FROM data_tasks WHERE status IN ('queued','running','interrupted')")[0][0]>=32:
                raise ValueError('Acquisition queue is full.')
            identifier = uuid.uuid4().hex
            state = {'task_id':identifier,'status':'queued','cursor':None,'pages':0,'bars':0,'snapshot_id':None,
                'coverage':None,'as_of':None,'first_available_ms':None,'error':None,'cancel_requested':False,
                'attempts':0,'created_at':time.time(),'updated_at':time.time()}
            self.db.execute('INSERT INTO data_tasks VALUES(?,?,?,?,?,?)',
                (identifier,key,'queued',canonical(request),canonical(state),state['created_at']))
            return state

    def task(self, identifier):
        if type(identifier) is not str or len(identifier)!=32: raise ValueError('Invalid acquisition identifier.')
        rows = self.db.execute('SELECT state FROM data_tasks WHERE task_id=?',(identifier,))
        if not rows: raise ValueError('Unknown acquisition task.')
        return loads(rows[0][0])

    def request(self, identifier):
        self.task(identifier)
        return loads(self.db.execute('SELECT request FROM data_tasks WHERE task_id=?',(identifier,))[0][0])

    def save_task(self, state, *, reset_cancel=False):
        with self.db.lock:
            previous=self.task(state['task_id'])
            state = {**state,'updated_at':time.time(),
                'cancel_requested':state['cancel_requested'] or previous['cancel_requested'] and not reset_cancel}
            self.db.execute('UPDATE data_tasks SET status=?,state=? WHERE task_id=?', (state['status'],canonical(state),state['task_id']))

    def tasks(self, status=None, limit=100):
        return [loads(row[0]) for row in self.db.execute('SELECT state FROM data_tasks '+
            ('WHERE status=? ' if status else '')+'ORDER BY created_at DESC LIMIT ?', (status,limit) if status else (limit,))]

    def recover(self):
        for state in [*self.tasks('running'),*self.tasks('interrupted')]:
            self.save_task({**state,'status':'queued','error':'Coordinator restarted; continuing the durable page cursor.'})

    def commit_page(self, state, store, namespace, query, start, stop, snapshot_id):
        with self.db.transaction():
            current = self.task(state['task_id'])
            if current['status']!='running' or current['cancel_requested']: raise InterruptedError('Acquisition cancelled before publication.')
            store.cover(namespace,query,start,stop,snapshot_id)
            self.db.execute('INSERT INTO data_pages VALUES(?,?,?,?)',(state['task_id'],start,stop,snapshot_id))
            self.save_task(state)
