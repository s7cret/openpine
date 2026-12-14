"""Observed-event execution. Runtime kernels and the market broker are shared.

Only committed bars reach the output sink. Preview branches isolate ordinary
variables, kernels and history; the opt-in calculation profile carries varip roots.
"""

import copy
import re
from dataclasses import asdict
from decimal import Decimal
from functools import partial

from packages.contracts import BarFrame, Diagnostic, HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.alerts import CONDITION_TEMPLATE_PROFILE, definitions as alert_definitions
from packages.contracts.contexts import MarketContext
from packages.contracts.calendar import aligned,next_open,requestable
from packages.contracts.chart_clock import validate_history_position
from packages.contracts.context_ir import request_nodes, request_flags
from packages.contracts.realtime import MarketEvent, PROFILE, policy
from packages.contracts.live import RECEIVED_PROFILE, REQUEST_HISTORY, event_policy
from packages.contracts.request_results import packet_cost
from packages.contracts.arrays import MAX_CELLS as REQUEST_CELLS
from packages.contracts.strategy_ir import broker_policy
from packages.contracts.wire import digest, read_json
from packages.execution.identity import ROOT
from packages.execution.trading import TradingExecution
from packages.runtime.engine import program_hash
from packages.runtime.rollback import branch
from packages.contracts import TupleType

STATE = 'openpine.replay-state.2'


class ReplayRequestValues(dict):
    """Record the routes actually read by Pine on confirmed historical bars."""
    def __init__(self, values, dynamic_sites, visited, phase, confirmed, aliases=None):
        super().__init__(values)
        self.dynamic_sites = dynamic_sites
        self.visited = visited
        self.phase = phase
        self.confirmed = confirmed
        self.aliases = aliases

    def __getitem__(self, site):
        value = super().__getitem__(site)
        if self.aliases is not None:
            site = self.aliases[site]
        if site in self.dynamic_sites:
            if self.phase == 'historical':
                if self.confirmed:
                    self.visited.add(site)
            elif site not in self.visited:
                node = self.dynamic_sites[site]
                raise OpenPineError(Diagnostic('RUNTIME_ERROR', 'DYNAMIC_REQUEST_FIRST_REALTIME',
                    'Requested market and expression were never selected on a historical bar.',
                    span=node.span))
        return value


class Capture:
    def __init__(self): self.values = {}
    def emit(self, site, title, value_type, value, index, timestamp, *, presentation=None):
        self.values[site] = {'output_id': site, 'title': title, 'value_type': asdict(value_type), 'value': value}
        if presentation is not None:self.values[site]['presentation']=dict(presentation)


def requested_frame(record, event, count, *, commit=False):
    result = frame(event, count)
    if 'ha_pair' in record:
        from .heikin_ashi import candle
        result, pair = candle(result, record['ha_pair'])
        if commit:
            record['ha_pair'] = pair
    return result


def closed_value(record,end):
    value=captured(record['sink'])
    convert=record.get('conversion')
    return convert(value,end-1) if convert else value


def captured(sink):
    return sink.last if hasattr(sink,'last') else next(iter(sink.values.values()))['value']


def decoded_request(value,typ):
    if isinstance(typ,TupleType) and type(value) is not dict:
        if type(value) not in (tuple,list):raise ValueError('Invalid requested tuple encoding.')
        return tuple(value)
    return value


def frame(event, count, *, trigger=None):
    return BarFrame(event.context_id, count, event.time, event.close, event.open, event.high, event.low, event.volume,
                    observation_time_ms=(trigger or event).event_time)


def fork(evaluation):
    sink = Capture()
    return branch(evaluation,sink), sink


class ReplayEngine:
    def __init__(self, session, program, contexts, primary_id, sink, *, broker_settings=None, profile=PROFILE,settings=None,environments=None,broker_profile=None,calculation_profile=None,cycle_settings=None,lower_tf=None,alert_sink=None,order_fill_alerts=False,alert_condition_profile=None,corporate_actions=None,fx_rates=None,symbol_catalog=None,security_warmup=None):
        from packages.contracts.footprint import requests as footprint_requests
        if footprint_requests(program):
            raise ValueError('Footprint requires a historical run on pinned one-minute candles.')
        if session.profile_id != HISTORICAL_PROFILE_ID: raise ValueError('Replay requires the historical typed IR profile.')
        from packages.contracts.visible_range import uses_visible_range
        if uses_visible_range(program):
            from packages.contracts import Diagnostic, OpenPineError
            raise OpenPineError(Diagnostic('PROFILE_UNCOVERED', 'VISIBLE_RANGE_REPLAY',
                'Visible candle boundaries require a historical snapshot.', language_version=program.identity.language_version))
        from packages.contracts.magnifier import source_setting
        if source_setting(program):raise ValueError('Bar magnifier requires a historical job with a pinned lower snapshot.')
        self.runtime = session.validate_program(program)
        from packages.contracts.intrabar import resolve,source_setting
        from packages.contracts.strategy_cycle import configuration,PROFILE as CYCLE
        self.calculation_profile,self.cycle_settings=configuration(program,calculation_profile,cycle_settings)
        self.cycle_mode=self.calculation_profile==CYCLE
        from packages.contracts.observed_broker import PROFILE as OBSERVED_BROKER
        if broker_profile not in (None,OBSERVED_BROKER):raise ValueError('Unknown observed broker profile.')
        from packages.contracts.trading import STRATEGY_DECLARATIONS
        if (self.calculation_profile or source_setting(program) is not None) and program.statements[0].operation in STRATEGY_DECLARATIONS:broker_profile=broker_profile or OBSERVED_BROKER
        self.broker_profile=broker_profile
        from packages.contracts.strategy_ir import strategy_nodes
        if broker_profile is None and any(n.operation=='simulation.exit_extended' for n in strategy_nodes(program)):
            from packages.contracts import Diagnostic,OpenPineError
            raise OpenPineError(Diagnostic('PROFILE_UNCOVERED','PROTECTION_CONFIRMED_ONLY','Relative and trailing exits require confirmed historical jobs.',language_version=program.identity.language_version))
        from packages.contracts.protection import PROFILE as PROTECTION_PROFILE
        from packages.contracts.risk import program_rules
        risk=program_rules(program,validate=True)
        selected=None if risk else broker_policy(program,broker_settings)
        if broker_profile is None and (risk or selected and selected.profile_id in (PROTECTION_PROFILE,'openpine.partial-broker.1','openpine.pending-entry-broker.1','openpine.lot-broker.1','openpine.order-group-broker.1','openpine.trailing-broker.1','openpine.economics-broker.1','openpine.risk-broker.1','openpine.performance-broker.1')):
            from packages.contracts import Diagnostic,OpenPineError
            raise OpenPineError(Diagnostic('PROFILE_UNCOVERED','PROTECTION_CONFIRMED_ONLY',
                'Protective OHLC exits require confirmed historical jobs; observed/live tick execution is outside this profile.',
                language_version=program.identity.language_version))
        qualification = read_json(ROOT/'spec/replay-profile.json')
        if (qualification['source_lock_sha256'] != digest(session.snapshot.lock)
                or qualification['versions'][str(program.identity.language_version)]['policy'] != policy(program.identity.language_version)):
            raise ValueError('Observed-event profile differs from the pinned specification/execution choices.')
        if broker_profile:
            from packages.contracts.observed_broker import policy as observed_policy
            observed=read_json(ROOT/'spec/observed-broker-profile.json')
            if (observed['source_lock_sha256']!=digest(session.snapshot.lock) or observed['legacy_replay_sha256']!=digest(qualification)
                    or observed['versions'][str(program.identity.language_version)]!=observed_policy(program.identity.language_version)):
                raise ValueError('Observed broker differs from its pinned per-version execution contract.')
        if self.calculation_profile and not self.cycle_mode:
            from packages.contracts.intrabar import policy as calculation_policy
            pinned=read_json(ROOT/'spec/intrabar-profile.json')
            if pinned['source_lock_sha256']!=digest(session.snapshot.lock) or pinned['observed_broker_sha256']!=digest(read_json(ROOT/'spec/observed-broker-profile.json')) or pinned['versions'][str(program.identity.language_version)]['policy']!=calculation_policy(program.identity.language_version):raise ValueError('Calculation profile differs from pinned policy.')
        self.program, self.sink = program, sink
        event_policy(program.identity.language_version,profile)
        self.profile=profile
        from packages.contracts.dynamic_requests import additional_market_limit
        if (type(contexts) is not tuple or not 1 <= len(contexts) <= 1 + additional_market_limit(program)
                or any(type(c) is not MarketContext for c in contexts)
                or len({c.context_id for c in contexts}) != len(contexts)
                or len({(c.symbol, c.timeframe) for c in contexts}) != len(contexts)):
            raise ValueError('Replay market contexts exceed the program limit or are ambiguous.')
        self.contexts = {c.context_id: c for c in contexts}
        if primary_id not in self.contexts: raise ValueError('Unknown primary replay context.')
        self.alert_condition_profile = alert_condition_profile
        self.condition_templates = None
        if alert_condition_profile is not None:
            if alert_condition_profile != CONDITION_TEMPLATE_PROFILE:
                raise ValueError('Unknown alertcondition replay profile.')
            if program.identity.language_version < 4 or not alert_definitions(program):
                raise ValueError('Alert template rendering requires an indicator with alertcondition() in Pine v4–v6.')
            from .alert_templates import ConditionTemplates
            self.condition_templates = ConditionTemplates(program, self.contexts[primary_id])
        from packages.contracts.prepared_requests import uses_prepared,graph
        self.prepared_graph=graph(program,settings,primary=self.contexts[primary_id]) if uses_prepared(program) else None
        from packages.contracts.lower_events import configuration as lower_configuration
        available = {(c.symbol, c.timeframe): c.context_id for c in contexts}
        from packages.contracts.prepared_requests import resolved_requests
        from packages.contracts.optional_symbols import resolve_nodes
        local_sites = set()
        nodes = resolved_requests(program,settings,primary=self.contexts[primary_id],local_sites=local_sites)
        from packages.contracts.legacy_data import literal_service
        if any(literal_service(node) for node in nodes):
            raise ValueError('Pine Seeds and Quandl require pinned historical archive snapshots.')
        self.dynamic_sites = {n.call_site_id: n for n in nodes
                              if n.overload_id.endswith('.dynamic') or n.call_site_id in local_sites}
        self.visited_dynamic_sites = set()
        self.route_error = None
        from packages.contracts.security_currency import bind_conversion, target_currency
        receipts = resolve_nodes(nodes,available,symbol_catalog,language_version=program.identity.language_version)
        skipped_sites = {r['call_site_id'] for r in receipts if r['resolution']=='unknown_symbol'}
        from packages.contracts.context_ir import security_count
        counted = {available[(r["symbol"],r["timeframe"])] for n,r in zip(nodes,receipts,strict=True)
                   if security_count(n) is not None and r["resolution"]=="bound"}
        self.security_warmup = copy.deepcopy(security_warmup) if security_warmup is not None else {}
        if type(self.security_warmup) is not dict or self.security_warmup.keys()!=counted:
            raise ValueError("Counted security requires a frozen security_warmup prefix for each bound context.")
        for prefix in self.security_warmup.values():
            if (type(prefix) is not dict or prefix.keys()!={"count","end_ms"}
                    or type(prefix["count"]) is not int or not 0<=prefix["count"]<2**63
                    or type(prefix["end_ms"]) is not int or not 0<=prefix["end_ms"]<253402214400000):
                raise ValueError("Invalid counted security warmup prefix.")
        self.lower_config=lower_configuration(program,contexts,primary_id,lower_tf,settings=settings,skipped_sites=skipped_sites)
        if self.lower_config:
            from packages.contracts.lower_events import policy as lower_policy
            pinned=read_json(ROOT/'spec/lower-events-profile.json')
            if (pinned['source_lock_sha256']!=digest(session.snapshot.lock) or pinned['policy']!=lower_policy()
                    or pinned['historical_profile_sha256']!=digest(read_json(ROOT/'spec/lower-tf-profile.json'))):
                raise ValueError('Lower events differ from the pinned execution policy.')
        from packages.contracts.environment import Environment,uses_environment
        self.has_environment=uses_environment(program) or environments is not None
        if environments is not None and (type(environments) is not dict or not environments.keys()<=self.contexts.keys()):raise ValueError('Invalid replay environment contexts.')
        from packages.contracts.execution_time import validate_execution_time
        execution_time_ms = None
        primary_environment = (environments or {}).get(primary_id)
        if type(primary_environment) is dict and 'execution_time_ms' in primary_environment:
            execution_time_ms = primary_environment['execution_time_ms']
            validate_execution_time(execution_time_ms)
        self.environments={}
        self.environment_inputs={}
        fields={'instrument','history_last_ms'}
        for key,context in self.contexts.items():
            selected=(environments or {}).get(key,{'instrument':None,'history_last_ms':None})
            optional = {'history_last_index'} | ({'execution_time_ms'} if key == primary_id else set())
            if type(selected) is not dict or not fields <= selected.keys() <= fields | optional:
                raise ValueError('Replay environment requires instrument and historical-end fields.')
            environment=Environment(key,context.symbol,context.timeframe,None,selected['instrument'],
                'observed',selected['history_last_ms'],history_last_index=selected.get('history_last_index'),
                execution_time_ms=execution_time_ms)
            self.environments[key]=environment
            value=environment.payload()
            self.environment_inputs[key]={name:value[name] for name in ('instrument','history_last_ms','history_last_index')
                                          if name in value}
            if key == primary_id and execution_time_ms is not None:
                self.environment_inputs[key]['execution_time_ms'] = execution_time_ms
        self.primary_id = primary_id
        self.members = {key: {'active': None, 'last_closed': None, 'count': 0} for key in self.contexts}
        self.evaluation = self.runtime.prepare(program, output_sink=sink,settings=settings)
        from .corporate import attach
        instrument = self.environments[primary_id].instrument
        if self.condition_templates:
            self.condition_templates.bind_instrument(instrument)
        rates=attach(self.evaluation,corporate_actions,self.contexts[primary_id].symbol,self.contexts[primary_id].timeframe,
               instrument.currency if instrument else None,fx_rates,replay=True)
        if self.has_environment or self.dynamic_sites:self.evaluation.environment=self.environments[primary_id]
        self.input_settings=self.evaluation.input_settings
        from packages.contracts.prepared_requests import uses_prepared,graph
        from packages.runtime.environment import frozen_reference
        selected = broker_policy(program, broker_settings, inputs=self.input_settings,
                                 reference=lambda node:frozen_reference(self.environments[primary_id],node,program.identity.language_version))
        if selected is None and broker_settings is not None: raise ValueError('Broker settings require a strategy program.')
        if self.has_environment:
            from packages.execution.environment import broker_environment
            selected=broker_environment(self.environments[primary_id],selected,program)
        if selected and broker_profile:
            from packages.contracts.observed_broker import promote
            from packages.execution.observed_trading import ObservedTrading
            selected=promote(selected,program.identity.language_version,self.contexts[primary_id].timeframe)
            self.simulation=ObservedTrading(self.evaluation,selected,trade_history_factory=getattr(sink,'trade_history_factory',None) or session.trade_history_factory)
        else:self.simulation = TradingExecution(self.evaluation, selected) if selected else None
        from packages.contracts.alerts import nodes as alert_nodes
        from packages.contracts.fill_alerts import configuration as fill_alert_configuration
        from .replay_alerts import ReplayAlerts
        self.alerts = None
        self.order_fill_alerts = fill_alert_configuration(program, order_fill_alerts)
        if self.order_fill_alerts or alert_nodes(program.statements):
            every_tick = bool(self.cycle_settings['calc_on_every_tick']) if self.cycle_mode else bool(self.calculation_profile)
            self.alerts = ReplayAlerts(program, alert_sink, every_tick=every_tick, fills=self.order_fill_alerts)
        if self.order_fill_alerts:
            self.simulation.fill_alerts = self.alerts
            self.simulation.broker.on_fill = self.alerts.capture_fill
        self.broker_boundary = None
        self.sequence, self.event_time, self.order_key = -1, None, None
        self.chain = digest({'profile': self.profile, 'program': program_hash(program),
            **({'broker_execution':self.qualification()['broker_execution']} if broker_profile else {}),
            **({'calculation_execution':self.qualification()['calculation_execution']} if self.calculation_profile else {}),
            **({'symbol_catalog_sha256':digest(symbol_catalog)} if symbol_catalog is not None else {}),
            **({'security_warmup':self.security_warmup} if self.security_warmup else {}),
            'contexts': [asdict(c) for c in contexts], 'primary_id': primary_id,
            **({'corporate_snapshot_id':self.evaluation.corporate.sha256} if self.evaluation.corporate and self.evaluation.corporate.sha256 else {}),
            **({'fx_snapshot_id':self.evaluation.corporate.fx_sha256} if self.evaluation.corporate and self.evaluation.corporate.fx_sha256 else {}),
            **({'lower_execution':self.qualification()['lower_execution']} if self.lower_config else {}),
            **({'fill_alert_execution':self.qualification()['fill_alert_execution']} if self.order_fill_alerts else {}),
            **({'alert_condition_execution':self.qualification()['alert_condition_execution']} if self.alert_condition_profile else {}),
            **({'environments':self.environment_inputs} if self.has_environment else {}),
            'broker': asdict(selected) if selected else None,**({'settings_sha256':self.input_settings['sha256']} if self.input_settings else {})})
        self.identity = self.chain
        self.last_event = None
        self.preview = None
        self.requests = {}
        from packages.contracts.context_ir import missing_request
        self.skipped = {}
        self.symbol_resolutions = receipts if any('ignore_invalid_symbol' in r for r in receipts) else []
        from packages.contracts.nested_requests import enclosing_intervals
        enclosing = enclosing_intervals(nodes)
        from packages.contracts.security_currency import conversion_inputs
        currencies = {key:env.instrument.currency for key,env in self.environments.items() if env.instrument}
        conversion = conversion_inputs(nodes,
            {r['call_site_id']:currencies.get(available.get((r['symbol'],r['timeframe']))) for r in receipts},
            currencies.get(primary_id))
        for node, receipt in zip(nodes,receipts,strict=True):
            from packages.contracts.synthetic_tickers import CandleView, resolved_view
            if isinstance(resolved_view(node), CandleView):
                raise ValueError('Synthetic tickers require a historical run on pinned confirmed candles.')
            key = tuple(node.arguments[i].expression.value for i in (0, 1))
            callers = enclosing.get(node.call_site_id,(self.contexts[primary_id].timeframe,))
            if receipt['resolution'] == 'unknown_symbol':
                if node.operation=='context.lower_tf':
                    from packages.contracts.lower_tf import validate_skipped_timeframe
                    validate_skipped_timeframe(node,self.contexts[primary_id].timeframe,key[1])
                elif not all(requestable(t,key[1]) for t in callers):raise ValueError("Invalid requested timeframe.")
                self.skipped[node.call_site_id] = missing_request(node.value_type,program.identity.language_version)
                continue
            context_id = available[key]
            lower=node.operation=='context.lower_tf'
            if not lower and not all(requestable(t,key[1]) for t in callers): raise ValueError('Replay requests require supported same/higher timeframes.')
            capture = Capture()
            from .contexts import prepare_expression
            self.requests[node.call_site_id] = {'context_id': context_id, 'node': node,
                'evaluation':prepare_expression(program,node,self.runtime,capture,self.input_settings,raw=lower), 'sink': capture,
                'last': None, 'primary_cursor': 0,'history':[]}
            from packages.contracts.heikin_ashi import transforms
            if target_currency(node):
                self.requests[node.call_site_id]['conversion']=bind_conversion(node,
                    *conversion[node.call_site_id],rates)
            if (limit:=security_count(node)) is not None:
                self.requests[node.call_site_id]['start']=max(0,self.security_warmup[context_id]['count']-limit)
            if transforms(node):self.requests[node.call_site_id]['ha_pair'] = None
            if self.has_environment or self.dynamic_sites:self.requests[node.call_site_id]['evaluation'].environment=self.environments[context_id]

        from .lower_events import LowerEvents
        self.inner_cursors = {}
        from packages.contracts.nested_requests import child_routes,private_route
        self.inner_sources = {}
        self.cursor_edges = {}
        self.nested_owners = {}
        children = child_routes(nodes)
        for site,record in self.requests.items():
            for child in children.get(site,()):
                child_site = child.call_site_id
                self.nested_owners[child_site] = record['context_id']
                cursor = None
                if child_site in self.requests and request_flags(child,program.identity.language_version)[0]=='on':
                    cursor = child_site if child.overload_id.endswith('.dynamic') else site
                    self.inner_cursors[cursor] = 0
                    self.cursor_edges[cursor] = site,child_site
                self.inner_sources.setdefault(site,[]).append((private_route(child),child_site,cursor,child))
        self.lower=LowerEvents(self) if self.lower_config else None
        from .intrabar import IntrabarCalculation
        if self.cycle_mode:
            from .strategy_cycle import ObservedCycle
            from packages.contracts.strategy_cycle import policy as cycle_policy
            pinned=read_json(ROOT/'spec/strategy-cycle-profile.json')
            if pinned['source_lock_sha256']!=digest(session.snapshot.lock) or pinned['versions'][str(program.identity.language_version)]['policy']!=cycle_policy(program.identity.language_version):raise ValueError('Cycle policy differs from pinned artifacts.')
            self.calculation=ObservedCycle(self,self.cycle_settings)
        else:self.calculation=IntrabarCalculation(self) if self.calculation_profile else None

    def phase(self,event):
        env=self.environments[event.context_id]
        if env.history_last_ms is not None and event.time<=env.history_last_ms:return 'historical'
        return 'close_first' if event.kind=='close' and event.revision==0 else event.kind

    def visible(self,record,event):
        ceiling=next_open(event.time,self.contexts[event.context_id].timeframe)
        history=record['history']
        for row in reversed(history):
            if row['end']<=ceiling:return row['value'],row['count']
        if history and history[0]['count']>1+record.get('start',0):raise ValueError('Primary lag exceeds the retained requested-value history; rebuild this replay from its recording.')
        return None,0

    def key(self, event):
        # At a shared timestamp, secondary close/update precedes primary close;
        # all closing events precede openings of the next interval.
        if self.profile==RECEIVED_PROFILE:return (event.event_time,event.sequence)
        return (event.event_time, 2 if event.kind == 'open' or event.event_time == event.time else 1 if event.context_id == self.primary_id else 0)

    def validate(self, event):
        if type(event) is not MarketEvent or event.context_id not in self.contexts: raise ValueError('Unknown replay event/context.')
        if event.sequence != self.sequence + 1: raise ValueError('Missing/out-of-order event sequence; replay the missing prefix.')
        key = self.key(event)
        if self.order_key is not None and key < self.order_key: raise ValueError('Event availability/tie order moved backwards.')
        for context_id, state in self.members.items() if self.profile==PROFILE else ():
            if state['active'] is None: continue
            end = next_open(state['active']['time'],self.contexts[context_id].timeframe)
            if (end < event.event_time or event.kind == 'open' and end <= event.event_time
                    or event.kind == 'close' and event.context_id == self.primary_id and context_id != self.primary_id and end <= event.event_time):
                raise ValueError('Missing candle close before advancing availability; supply the missing event prefix.')
        member = self.members[event.context_id]
        validate_history_position(self.environments[event.context_id], event.time, member['count'])
        if self.has_environment and self.phase(event)=='historical' and (event.kind!='close' or event.revision!=0):raise ValueError('Pinned historical range accepts standalone confirmed closes only.')
        tf=self.contexts[event.context_id].timeframe;end=next_open(event.time,tf)
        if self.profile==PROFILE and (not aligned(event.time,tf) or (event.kind == 'open' and event.event_time != event.time
                or event.kind == 'update' and not event.time <= event.event_time < end
                or event.kind == 'close' and event.event_time != end)):
            raise ValueError('Event violates aligned UTC open/update/close availability.')
        if self.profile==RECEIVED_PROFILE and (not aligned(event.time,tf) or event.event_time<event.time
                or event.kind=='close' and event.event_time<end):
            raise ValueError('Arrival-time event precedes its candle availability.')
        active, last = member['active'], member['last_closed']
        if active is None:
            if event.kind == 'update' or event.revision != 0: raise ValueError('A new bar starts with revision zero open or historical close.')
            if last is not None and event.time < next_open(last,tf): raise ValueError('Closed candles are immutable; create a new replay for corrections.')
        else:
            if (event.kind == 'open' or event.time != active['time'] or event.revision != active['revision'] + 1
                    or event.open != active['open'] or event.high < active['high'] or event.low > active['low']
                    or event.volume < active['volume']):
                raise ValueError('Missing revision, overlapping bar, or inconsistent cumulative OHLCV update.')
        if self.lower:self.lower.validate_event(event)

    def bind_inner_value(self, record, event, evaluation, *, commit=False):
        sources = self.inner_sources.get(record['node'].call_site_id)
        if not sources:
            return
        values,aliases = {},{}
        for key,child_site,cursor,child in sources:
            aliases[key] = child_site
            if cursor is not None:
                value,count = self.visible(self.requests[child_site],event)
                if count == self.inner_cursors[cursor] or value is None:
                    from packages.contracts.context_ir import missing_request
                    value = missing_request(child.value_type,self.program.identity.language_version)
                values[key] = value
                if commit:
                    self.inner_cursors[cursor] = count
            else:
                values[key] = self.request_values(event,only=child_site)[child_site]
        evaluation.request_values = ReplayRequestValues(values,self.dynamic_sites,self.visited_dynamic_sites,
            self.phase(event),commit,aliases)

    def request_values(self, event, *, only=None):
        result = dict(self.skipped)
        records = self.requests.items() if only is None else (
            ((only,self.requests[only]),) if only in self.requests else ())
        for site, record in records:
            if self.lower and self.lower.is_lower(site):
                result[site]=self.lower.value(site,event);continue
            member = self.members[record['context_id']]
            gaps, _ = request_flags(record['node'], self.program.identity.language_version)
            value,count = self.visible(record,event)
            if gaps == 'on':
                if count == record['primary_cursor']: value = None
            elif (member['active'] is not None and member['active']['kind']!='close'
                  and member['count']>=record.get('start',0)):
                developing = MarketEvent.from_payload(member['active'])
                end=next_open(developing.time,self.contexts[developing.context_id].timeframe)
                if developing.time <= event.time < end:
                    if self.calculation:value=self.calculation.request_value(site,developing)
                    else:
                        temporary, capture = fork(record['evaluation'])
                        temporary.environment_phase=self.phase(developing)
                        self.bind_inner_value(record,developing,temporary)
                        temporary.step(requested_frame(record, developing, temporary.count))
                        value = captured(capture)
                    if convert:=record.get('conversion'):
                        value=convert(value,min(developing.event_time,end-1))
            if value is None:
                from packages.contracts.context_ir import missing_request
                value=missing_request(record['node'].value_type,self.program.identity.language_version)
            result[site] = value
            if self.evaluation.observer:self.evaluation.observer.record(self.evaluation,'request_visibility',record['node'],value=value,
                requested_context=record['context_id'],requested_cursor=count,available_at=event.event_time,lookahead=request_flags(record['node'],self.program.identity.language_version)[1])
        if self.dynamic_sites and only is None:
            return ReplayRequestValues(result, self.dynamic_sites, self.visited_dynamic_sites,
                                       self.phase(event), event.kind == 'close')
        return result

    def refresh_preview(self, event):
        if self.calculation:return
        active = self.members[self.primary_id]['active']
        if active is None or self.simulation is not None:
            self.preview = None
            return
        current = MarketEvent.from_payload(active)
        temporary, capture = fork(self.evaluation)
        temporary.request_values = self.request_values(current)
        temporary.environment_phase=self.phase(current)
        temporary.step(frame(current, temporary.count, trigger=event))
        if temporary.observer:temporary.observer.record(temporary,'branch_discard',reason='preview_only')
        self.preview = {'time': current.time, 'revision': current.revision,
            'observed_at': event.event_time, 'confirmed': False, 'outputs': list(capture.values.values())}
        self.preview.update(temporary.drawing_snapshots())
        return temporary.alert_intents

    def apply(self, event):
        if self.route_error is not None:
            raise OpenPineError(self.route_error)
        try:
            return self._apply(event)
        except OpenPineError as error:
            if error.diagnostic.code == 'DYNAMIC_REQUEST_FIRST_REALTIME':
                self.route_error = error.diagnostic
            raise

    def _apply(self, event):
        # Arbitrarily old duplicates are resolved by the durable input journal.
        # The engine also supports immediate retransmission without a journal.
        if type(event) is MarketEvent and event.sequence == self.sequence:
            if event.payload() != self.last_event: raise ValueError('Conflicting duplicate event.')
            return self.status()
        self.validate(event)
        if event.kind=='close':
            prefix=self.security_warmup.get(event.context_id)
            if prefix is not None:
                ordinal=self.members[event.context_id]['count']+1
                end=next_open(event.time,self.contexts[event.context_id].timeframe)
                if (ordinal<=prefix['count']) != (end<=prefix['end_ms']):
                    raise ValueError('Secondary close contradicts its frozen security warmup prefix.')
            if event.context_id==self.primary_id:
                end=next_open(event.time,self.contexts[self.primary_id].timeframe)
                for cid,prefix in self.security_warmup.items():
                    if end>=prefix['end_ms'] and self.members[cid]['count']+int(cid==self.primary_id)<prefix['count']:
                        raise ValueError('Primary close reached the end of an incomplete security warmup prefix.')
        bar_index = self.evaluation.count
        reached = ()
        primary_alerts = self.alerts is not None and event.context_id == self.primary_id
        observed_alerts = primary_alerts and self.phase(event) != 'historical'
        if primary_alerts and self.order_fill_alerts:
            self.alerts.start(self.evaluation, observed=observed_alerts, frame=frame(event,bar_index))
        if self.evaluation.observer:self.evaluation.observer.cursor(primary_bar=self.evaluation.count,mode='replay',event=event.payload())
        member = self.members[event.context_id]
        first = member['active'] is None
        member['active'] = event.payload()
        fills_before=self.simulation.broker.fill_count if self.simulation else 0
        if event.context_id == self.primary_id and self.simulation is not None:
            if self.broker_profile:self.simulation.observe(event,first=first)
            elif first: self.simulation.begin(event)
            else:
                self.simulation.broker.mark = Decimal(str(event.close))
                self.evaluation.strategy_values = self.simulation.broker.views()
        if self.calculation and event.kind!='close':
            for site,record in self.requests.items():
                if record['context_id']==event.context_id and member['count']>=record.get('start',0) and not (self.lower and self.lower.is_lower(site)):self.calculation.request_update(site,event)
        if event.kind == 'close':
            if self.lower:self.lower.note_event(event)
            for site,record in self.requests.items():
                if record['context_id'] == event.context_id:
                    if self.lower and self.lower.is_lower(site):
                        self.lower.close(site,event,member['count']+1);continue
                    if member['count']<record.get('start',0):continue
                    selected = record['evaluation']
                    if self.calculation:self.calculation.request_close_before(site)
                    selected.environment_phase=self.phase(event)
                    self.bind_inner_value(record,event,selected,commit=True)
                    selected.step(requested_frame(record, event, selected.count, commit=True))
                    record['last'] = closed_value(record,next_open(event.time,self.contexts[event.context_id].timeframe))
                    if self.calculation:self.calculation.request_close_after(site)
                    record['history'].append({'time':event.time,'end':next_open(event.time,self.contexts[event.context_id].timeframe),
                        'count':member['count']+1,'value':record['last']})
                    if len(record['history'])>REQUEST_HISTORY:
                        removed=record['history'].pop(0)
                        record['graph_cells']=record.get('graph_cells',0)-packet_cost(removed['value'])
                    if type(record['last']) is dict:
                        record['graph_cells']=record.get('graph_cells',0)+packet_cost(record['last'])
                        if sum(r.get('graph_cells',0) for r in self.requests.values())>REQUEST_CELLS:
                            raise ValueError('Requested replay graphs exceed the shared cell budget.')
            member['count'] += 1
            member['last_closed'] = event.time
            member['active'] = None
            if event.context_id == self.primary_id:
                if self.cycle_mode:reached = self.calculation.primary(event,self.simulation.broker.fill_count>fills_before)
                else:
                    if self.calculation:self.calculation.primary_close_before()
                    self.evaluation.request_values = self.request_values(event)
                    self.evaluation.environment_phase=self.phase(event)
                    render = (partial(self.condition_templates.render, event)
                              if observed_alerts and self.condition_templates and self.condition_templates.templates else None)
                    self.evaluation.step(frame(event, self.evaluation.count), render_alerts=render)
                    reached = self.evaluation.alert_intents
                    if self.simulation:
                        self.simulation.commit(event)
                        self.broker_boundary = copy.deepcopy(self.simulation.checkpoint())
                for site,record in self.requests.items():
                    if not (self.lower and self.lower.is_lower(site)):record['primary_cursor']=self.visible(record,event)[1]
                if self.calculation and not self.cycle_mode:self.calculation.primary_close_after(event)
                if self.lower:self.lower.primary_closed(event)
        elif self.calculation and event.context_id==self.primary_id:
            if self.cycle_mode:reached = self.calculation.primary(event,self.simulation.broker.fill_count>fills_before)
            else:reached = self.calculation.primary_update(event)
        self.sequence, self.event_time, self.order_key = event.sequence, event.event_time, self.key(event)
        self.last_event = event.payload()
        self.chain = digest({'previous': self.chain, 'event': self.last_event})
        if self.broker_profile and self.simulation and event.context_id==self.primary_id:
            self.broker_boundary=self.simulation.checkpoint()
        preview_alerts = self.refresh_preview(event)
        if primary_alerts and self.order_fill_alerts:
            if not self.cycle_mode:
                self.alerts.script(reached)
            self.alerts.finish(event, frame(event, bar_index), self.evaluation, self.simulation.broker)
        elif observed_alerts:
            self.alerts.observe(event, bar_index, reached if preview_alerts is None else preview_alerts)
        return self.status()

    def status(self):
        from packages.contracts.drawings import PLURALS
        snapshots = self.evaluation.drawing_snapshots()
        number_format = getattr(self.evaluation.declaration, 'number_format', None)
        chart_scale = getattr(self.evaluation.declaration, 'chart_scale', None)
        visual_order = getattr(self.evaluation.declaration, 'visual_order', None)
        return {'schema_version': 'openpine.replay-status.1', 'profile_id': self.profile,
            'sequence': self.sequence, 'event_time': self.event_time, 'input_chain': self.chain,
            'confirmed_bars': self.evaluation.count, 'preview': self.preview,
            'plot_overlay': self.evaluation.declaration.overlay,
            **({'number_format': asdict(number_format)} if number_format is not None else {}),
            **({'chart_scale': chart_scale} if chart_scale is not None else {}),
            **({'visual_order': asdict(visual_order)} if visual_order is not None else {}),
            **snapshots,
            **{f'{kind}_overlay': self.evaluation.declaration.overlay for kind, plural in PLURALS.items()
               if plural in snapshots},
            'contexts': copy.deepcopy(self.members),
            **({'alerts': self.alerts.status()} if self.alerts else {}),
            'simulation': self.simulation.summary() if self.simulation else None,
            **({'settings':self.input_settings} if self.input_settings else {}),
            **({'calculation':self.calculation.summary()} if self.calculation else {}),
            **({'lower_tf':self.lower.summary()} if self.lower else {}),
            **({'context_graph':copy.deepcopy(self.prepared_graph)} if self.prepared_graph else {})}

    def checkpoint_schema(self):
        if self.dynamic_sites:
            return 'openpine.replay-state.6'
        return ('openpine.replay-state.5' if self.lower else 'openpine.replay-state.4' if self.cycle_mode
                else 'openpine.replay-state.3' if self.calculation else STATE)

    def checkpoint(self,*,streaming=False):
        if self.route_error is not None:
            raise OpenPineError(self.route_error)
        return {'schema_version': self.checkpoint_schema(), 'identity': self.identity, 'sequence': self.sequence,
            'event_time': self.event_time, 'order_key': self.order_key, 'chain': self.chain,
            'last_event': self.last_event, 'members': copy.deepcopy(self.members),
            **({'inner_cursors': dict(self.inner_cursors)} if self.inner_cursors else {}),
            **({'historical_dynamic_sites': sorted(self.visited_dynamic_sites)} if self.dynamic_sites else {}),
            'runtime': self.evaluation.checkpoint(streaming=streaming) if self.evaluation.count else None,
            'broker_boundary': self.broker_boundary,
            'requests': {site: self.lower.record_state(site,streaming=streaming) if self.lower and self.lower.is_lower(site) else {'runtime': r['evaluation'].checkpoint(streaming=streaming) if r['evaluation'].count else None,
                'last': r['last'], 'primary_cursor': r['primary_cursor'],'history':copy.deepcopy(r['history']),
                **({'ha_pair':r['ha_pair']} if 'ha_pair' in r else {})} for site, r in self.requests.items()},
            **({'intrabar':self.calculation.checkpoint(streaming=streaming)} if self.calculation else {}),
            **({'alerts': self.alerts.checkpoint()} if self.alerts else {}),
            **({'lower_tf':self.lower.checkpoint()} if self.lower else {})}

    def restore(self, state):
        try:return self._restore(state)
        except BaseException:
            if self.lower:
                self.evaluation.closed=True
                for record in self.requests.values():record['evaluation'].closed=True
            raise

    def _restore(self,state):
        expected = {'schema_version', 'identity', 'sequence', 'event_time', 'order_key', 'chain', 'last_event',
            'members', 'runtime', 'broker_boundary', 'requests'}
        if self.calculation:expected.add('intrabar')
        if self.lower:expected.add('lower_tf')
        if self.alerts:expected.add('alerts')
        if self.dynamic_sites:expected.add('historical_dynamic_sites')
        if self.inner_cursors:expected.add('inner_cursors')
        if (self.sequence != -1 or type(state) is not dict or state.keys() != expected
                or state['schema_version'] != self.checkpoint_schema() or state['identity'] != self.identity
                or type(state['sequence']) is not int or not -1 <= state['sequence'] <= 2**63-2
                or type(state['members']) is not dict or state['members'].keys() != self.members.keys()
                or type(state['requests']) is not dict or state['requests'].keys() != self.requests.keys()):
            raise ValueError('Replay checkpoint belongs to another program/context/policy.')
        if type(state['chain']) is not str or not re.fullmatch(r'[0-9a-f]{64}',state['chain']): raise ValueError('Invalid replay hash chain.')
        state = copy.deepcopy(state)
        for key, member in state['members'].items():
            if (type(member) is not dict or member.keys() != {'active', 'last_closed', 'count'}
                    or type(member['count']) is not int or not 0 <= member['count'] <= state['sequence']+1
                    or (member['last_closed'] is None) != (member['count'] == 0)):
                raise ValueError('Invalid replay context boundary.')
            if member['last_closed'] is not None and (type(member['last_closed']) is not int
                    or not aligned(member['last_closed'],self.contexts[key].timeframe)
                    or type(state['event_time']) is not int or next_open(member['last_closed'],self.contexts[key].timeframe)>state['event_time']):
                raise ValueError('Invalid confirmed context time.')
            if member['last_closed'] is not None:
                validate_history_position(self.environments[key], member['last_closed'], member['count'] - 1)
            if member['active'] is not None:
                active = MarketEvent.from_payload(member['active'])
                tf=self.contexts[key].timeframe
                if (active.context_id != key or active.kind == 'close' or active.sequence > state['sequence']
                        or not aligned(active.time,tf) or active.event_time > state['event_time']
                        or not active.time <= active.event_time
                        or self.profile==PROFILE and active.event_time>=next_open(active.time,tf)
                        or member['last_closed'] is not None and active.time < next_open(member['last_closed'],tf)):
                    raise ValueError('Invalid active replay candle.')
                validate_history_position(self.environments[key], active.time, member['count'])
                environment = self.environments[key]
                if environment.history_last_index is not None and active.time <= environment.history_last_ms:
                    raise ValueError('Pinned historical prefix cannot contain an active replay candle.')
        primary = state['members'][self.primary_id]
        if self.dynamic_sites:
            sites = state['historical_dynamic_sites']
            if (type(sites) is not list or len(sites) > len(self.dynamic_sites)
                    or any(type(s) is not str or s not in self.dynamic_sites for s in sites)
                    or sites != sorted(set(sites))
                    or any(not state['members'][self.nested_owners.get(s,self.primary_id)]['count'] for s in sites)):
                raise ValueError('Invalid historical dynamic request routes.')
            self.visited_dynamic_sites = set(sites)
        if (state['runtime'] is None) != (primary['count'] == 0): raise ValueError('Missing primary runtime boundary.')
        if state['runtime'] is not None:
            self.evaluation.restore(state['runtime'])
            if (self.evaluation.count, self.evaluation.last_time, self.evaluation.context_id) != (primary['count'], primary['last_closed'], self.primary_id):
                raise ValueError('Runtime cursor differs from confirmed market cursor.')
        self.members = state['members']
        if self.inner_cursors:
            cursors = state['inner_cursors']
            if type(cursors) is not dict or cursors.keys()!=self.inner_cursors.keys():
                raise ValueError('Invalid nested request cursor set.')
            for site,count in cursors.items():
                parent_site,child_site = self.cursor_edges[site]
                outer = self.requests[parent_site]
                child = self.requests[child_site]
                if (type(count) is not int or not 0<=count<=self.members[child['context_id']]['count']
                        or count and not self.members[outer['context_id']]['count']):
                    raise ValueError('Invalid nested request cursor.')
            self.inner_cursors = dict(cursors)
        for site, row in state['requests'].items():
            if self.lower and self.lower.is_lower(site):
                self.lower.restore_record(site,row,state);continue
            record = self.requests[site]; member = self.members[record['context_id']]
            evaluated=max(0,member['count']-record.get('start',0))
            fields = {'runtime', 'last', 'primary_cursor', 'history'}
            if 'ha_pair' in record:fields.add('ha_pair')
            if (type(row) is not dict or row.keys() != fields
                    or type(row['primary_cursor']) is not int or not 0 <= row['primary_cursor'] <= member['count']
                    or (row['runtime'] is None) != (evaluated == 0)):
                raise ValueError('Invalid requested replay cursor.')
            if 'ha_pair' in record:
                from .heikin_ashi import restore_pair
                record['ha_pair'] = restore_pair(row['ha_pair'], member['count'])
            row=dict(row)
            if evaluated:row['last']=decoded_request(row['last'],record['node'].value_type)
            history=row['history']
            if type(history) is not list or len(history)!=min(evaluated,REQUEST_HISTORY):raise ValueError('Invalid requested-value history size.')
            history=[dict(item) if type(item) is dict else item for item in history]
            prior=None
            for index,item in enumerate(history,member['count']-len(history)+1):
                if (type(item) is not dict or item.keys()!={'time','end','count','value'} or item['count']!=index
                        or not aligned(item['time'],self.contexts[record['context_id']].timeframe)
                        or item['end']!=next_open(item['time'],self.contexts[record['context_id']].timeframe)
                        or prior is not None and item['time']<prior):raise ValueError('Invalid requested-value history boundary.')
                from packages.contracts import ValueType
                item['value']=decoded_request(item['value'],record['node'].value_type)
                if not record['evaluation'].matches_request(item['value'],record['node'].value_type):raise ValueError('Invalid requested historical value.')
                prior=item['end']
            if history and (history[-1]['time']!=member['last_closed'] or history[-1]['value']!=row['last']):raise ValueError('Requested history differs from its committed cursor.')
            if row['runtime'] is not None:
                record['evaluation'].restore(row['runtime'])
                evaluation = record['evaluation']
                if (evaluation.count, evaluation.last_time, evaluation.context_id) != (evaluated, member['last_closed'], record['context_id']):
                    raise ValueError('Requested runtime differs from its confirmed context.')
                from packages.contracts import ValueType
                if not evaluation.matches_request(row['last'],record['node'].value_type): raise ValueError('Invalid requested last value.')
            elif row['last'] is not None: raise ValueError('Empty requested context has a last value.')
            record['last'], record['primary_cursor'],record['history'] = row['last'], row['primary_cursor'],history
            record['graph_cells']=sum(packet_cost(item['value']) for item in history)
        if sum(r.get('graph_cells',0) for r in self.requests.values())>REQUEST_CELLS:
            raise ValueError('Restored request graphs exceed the shared cell budget.')
        if self.lower:self.lower.restore(state['lower_tf'],state)
        self.broker_boundary = state['broker_boundary']
        if self.simulation:
            if self.broker_profile:
                if self.broker_boundary is None:
                    if primary['count'] or primary['active']:raise ValueError('Missing observed broker boundary.')
                else:self.simulation.restore_observation(self.broker_boundary,primary['count'],primary['last_closed'],primary['active'],
                    sequence=state['sequence'],context_id=self.primary_id,available_at=state['event_time'])
            else:
                if (self.broker_boundary is None) != (primary['count'] == 0): raise ValueError('Missing confirmed broker boundary.')
                if self.broker_boundary is not None: self.simulation.restore(self.broker_boundary, primary['count'], primary['last_closed'])
                # Legacy market fills are regenerated from the immutable open.
                if primary['active'] is not None: self.simulation.begin(MarketEvent.from_payload(primary['active']))
        elif self.broker_boundary is not None: raise ValueError('Unexpected broker state.')
        self.sequence, self.event_time, self.chain = state['sequence'], state['event_time'], state['chain']
        self.order_key = tuple(state['order_key']) if state['order_key'] is not None else None
        self.last_event = state['last_event']
        if self.calculation:self.calculation.restore(state['intrabar'],self.sequence)
        if self.alerts:
            self.alerts.restore(state['alerts'], self.sequence, primary['active'],
                                self.simulation.broker if self.order_fill_alerts else None)
        if self.sequence >= 0:
            event = MarketEvent.from_payload(self.last_event)
            if event.sequence != self.sequence or event.event_time != self.event_time or self.key(event) != self.order_key:
                raise ValueError('Replay checkpoint event boundary differs.')
            self.refresh_preview(event)

    def qualification(self):
        value=event_policy(self.program.identity.language_version,self.profile)
        if self.order_fill_alerts:
            value={**value,'fill_alert_execution':{'profile_id':self.alerts.fill_profile,'observed_only':True}}
        if self.alert_condition_profile:
            value={**value,'alert_condition_execution':{'profile_id':self.alert_condition_profile,'observed_only':True}}
        if self.security_warmup:value={**value,'security_warmup':copy.deepcopy(self.security_warmup)}
        if getattr(self, 'symbol_resolutions', None):
            value = {**value,'symbol_resolutions':copy.deepcopy(self.symbol_resolutions)}
        if self.prepared_graph:value={**value,'context_graph':copy.deepcopy(self.prepared_graph)}
        if self.lower_config:
            from packages.contracts.lower_events import policy as lower_policy
            value={**value,'lower_execution':{**lower_policy(),'configuration':copy.deepcopy(self.lower_config)}}
        if self.broker_profile:
            from packages.contracts.observed_broker import policy as observed_policy
            value={**value,'broker_execution':observed_policy(self.program.identity.language_version)}
        if self.cycle_mode:
            from packages.contracts.strategy_cycle import policy as cycle_policy
            value={**value,'calculation_execution':{**cycle_policy(self.program.identity.language_version),'settings':self.cycle_settings}}
        elif self.calculation_profile:
            from packages.contracts.intrabar import policy as calculation_policy
            value={**value,'calculation_execution':calculation_policy(self.program.identity.language_version)}
        return value
