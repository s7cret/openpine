"""Connect the pure broker to runtime commands and a bounded persistence port."""

from dataclasses import asdict,fields,replace
from packages.contracts.trading import (
    StrategyBoxRunResult, StrategyLabelRunResult, StrategyLineFillRunResult, StrategyLineRunResult,
    StrategyPolylineRunResult, StrategyRunResult, StrategyTableRunResult,
)
from packages.contracts import Diagnostic,OpenPineError
from packages.contracts.strategy_ir import strategy_nodes
from packages.simulation.broker import Broker
from packages.runtime.engine import program_hash


class TradingExecution:
    def __init__(self,evaluation,policy,*,orders_start_ms=None,trade_history_factory=None,observed=False):
        from packages.contracts.protection import PROFILE
        from packages.simulation.broker.protective import ProtectiveBroker
        from packages.contracts.partial_exits import PROFILE as PARTIAL_PROFILE
        from packages.simulation.broker.partial import PartialBroker
        from packages.contracts.pending_entries import PROFILE as PENDING_PROFILE
        from packages.simulation.broker.pending import PendingEntryBroker
        from packages.contracts.lots import PROFILE as LOT_PROFILE
        from packages.simulation.broker.lots import LotBroker
        if policy.profile_id in ('openpine.trailing-broker.1','openpine.economics-broker.1','openpine.risk-broker.1','openpine.performance-broker.1') and policy.language_version!=evaluation.program.identity.language_version:
            raise ValueError('Trailing policy belongs to another language version.')
        self.evaluation=evaluation;self.broker=(LotBroker if policy.profile_id in (LOT_PROFILE,'openpine.order-group-broker.1','openpine.trailing-broker.1','openpine.economics-broker.1','openpine.risk-broker.1','openpine.performance-broker.1') else PendingEntryBroker if policy.profile_id==PENDING_PROFILE else PartialBroker if policy.profile_id==PARTIAL_PROFILE else ProtectiveBroker if policy.profile_id==PROFILE else Broker)(policy,program_hash(evaluation.program))
        from packages.contracts.strategy_queries import queue_ticks
        from decimal import Decimal
        from packages.contracts.strategy_queries import margins
        header=evaluation.program.statements[0]
        self.broker.stop_path_sites = frozenset(n.call_site_id for n in strategy_nodes(evaluation.program)
                                                if '.openpine.ohlc-stop.' in n.overload_id)
        if isinstance(self.broker,LotBroker):
            self.broker.path_enabled=evaluation.program.identity.language_version>=3
            self.broker.early_global_exits=evaluation.program.identity.language_version in (1,2)
            self.broker.ordered_trails=frozenset(n.call_site_id for n in strategy_nodes(evaluation.program)
                                                  if '.openpine.path-trailing.' in n.overload_id)
        if getattr(self.broker,'economics',None):
            instrument=getattr(getattr(evaluation,'environment',None),'instrument',None)
            if instrument and instrument.pointvalue!='1':
                self.broker.pointvalue=self.broker.ledger.pointvalue=Decimal(instrument.pointvalue)
                from packages.contracts.wire import digest
                self.broker.identity=digest({'program':self.broker.identity,'pointvalue':instrument.pointvalue})
        rates=margins(header)
        default_margin=evaluation.program.identity.language_version in (4,6)
        if isinstance(self.broker,LotBroker):
            if rates is not None or default_margin:
                from packages.simulation.broker.margin import Margin
                self.broker.margin=Margin(self.broker,rates or (100,100),header.call_site_id,implicit=rates is None)
        else:
            self.broker.default_margin=default_margin
        ticks = queue_ticks(header)
        if ticks:
            self.broker.limit_verification = Decimal(policy.settings.tick_size) * ticks
        self.orders_start_ms=orders_start_ms
        self.fill_alerts = None
        self.sites={node.call_site_id for node in strategy_nodes(evaluation.program)}
        if policy.profile_id in ('openpine.order-group-broker.1','openpine.trailing-broker.1','openpine.economics-broker.1','openpine.risk-broker.1','openpine.performance-broker.1'):
            from packages.contracts.strategy_ir import group_site_rules
            self.sites=group_site_rules(evaluation.program)
            self.broker.all_exit_sites=frozenset(site for site,rule in self.sites.items()
                                                 if rule['command']=='exit' and rule['entry_id']=='')
        from packages.contracts.strategy_queries import uses_queries, account_currency
        if uses_queries(evaluation.program):
            evaluation.strategy_query = self.strategy_query
        if account_currency(evaluation.program) and getattr(self.broker,'economics',None):
            self.broker.economics.cash_rate = self.cash_rate
        self.events=[];self.sink=evaluation.output_sink
        if self.sink is not None:
            if observed:self.sink.enable_simulation(indexed=bool(getattr(self.broker,'performance',None)),observed=True)
            elif getattr(self.broker,'performance',None):self.sink.enable_simulation(indexed=True)
            else:self.sink.enable_simulation()
        if getattr(self.broker,'performance',None):
            factory=trade_history_factory or getattr(self.sink,'trade_history_factory',None)
            if factory is None:raise OpenPineError(Diagnostic('INPUT_UNAVAILABLE','TRADE_HISTORY_PORT','Trade observations require an injected history adapter.'))
            from packages.contracts.context_ir import ir_nodes
            from packages.contracts import CallIR
            from packages.contracts.trade_identity import observes_identity
            self.broker.performance.identity_enabled=any(isinstance(n,CallIR) and observes_identity(n) for n in ir_nodes(evaluation.program.statements))
            from packages.contracts.performance import EXCURSIONS
            self.broker.performance.track_extremes=any(isinstance(n,CallIR) and n.operation=='trade.read'
                and n.overload_id.rsplit('.',1)[-1] in EXCURSIONS for n in ir_nodes(evaluation.program.statements))
            self.broker.performance.history=factory()
            self.evaluation.trade_reader=self.broker.performance.read
            if self.sink is not None:self.sink.cleanups.append(self.broker.performance.history.close)

    def cash_rate(self, time):
        rates = self.evaluation.strategy_fx
        return rates[1](time) if rates else 1.0

    def strategy_query(self, operation, value, time):
        from decimal import Decimal
        from math import isfinite
        from packages.contracts.strategy_queries import QUANTITY, TO_ACCOUNT
        if value is None:
            return None
        broker = self.broker
        if operation != QUANTITY:
            rates = self.evaluation.strategy_fx
            rate = rates[0 if operation == TO_ACCOUNT else 1](time) if rates else 1.0
            result = value*rate if rate is not None else None
            if result is not None and not isfinite(result):
                raise ValueError('Converted value exceeds the numeric profile.')
            return result
        if value <= 0:
            return None
        economics = getattr(broker,'economics',None)
        if economics is None:
            return float(broker.policy.default_quantity)
        mark = broker.mark
        position = broker.position
        held = Decimal(position['quantity'])*position['direction'] if position else Decimal(0)
        equity = broker.cash + held*mark*broker.pointvalue if mark is not None else broker.cash
        cash_rate = self.cash_rate(time) if broker.policy.quantity_mode == 'cash' else 1.0
        if cash_rate is None:
            return None
        instrument = getattr(self.evaluation.environment, 'instrument', None)
        if instrument and instrument.pointvalue != '1':
            value = Decimal(str(value)) * Decimal(instrument.pointvalue)
        return float(economics.quantities.resolve(None,value,equity,cash_rate=cash_rate)['quantity'])

    def close(self):
        if getattr(self.broker,'performance',None):self.broker.performance.history.close()

    def begin(self,bar):
        self.evaluation.order_intents=[]
        if getattr(self.broker,'performance',None):self.broker.performance.reads=0
        if getattr(self.broker,'risk',None):self.broker.risk.enabled=self.orders_start_ms is None or bar.time>=self.orders_start_ms
        try:
            from packages.contracts.protection import PROFILE
            extra={'high':bar.high,'low':bar.low} if self.broker.policy.profile_id in (PROFILE,'openpine.partial-broker.1','openpine.pending-entry-broker.1','openpine.lot-broker.1','openpine.order-group-broker.1','openpine.trailing-broker.1','openpine.economics-broker.1','openpine.risk-broker.1','openpine.performance-broker.1') else {}
            self.evaluation.strategy_values=self.broker.begin(self.evaluation.count,bar.time,bar.open,bar.close,**extra)
            if self.broker.default_margin and self.broker.position:
                self.broker.settle_collateral(bar,self.evaluation.count,self.evaluation.program.statements[0].call_site_id)
                self.evaluation.strategy_values=self.broker.views()
        except ValueError as error:raise OpenPineError(Diagnostic('INPUT_INVALID','STRATEGY_BARS',str(error),
            language_version=self.evaluation.program.identity.language_version)) from error

    def commit(self,bar):
        intents=[replace(intent,quantity=intent.quantity or self.broker.policy.default_quantity) if intent.kind in ('entry','order') and not getattr(self.broker,'economics',None) else intent
            for intent in self.evaluation.order_intents]
        if self.orders_start_ms is not None and bar.time<self.orders_start_ms:intents=[]
        try:events=self.submit_orders(self.evaluation,intents,self.evaluation.count-1,bar.time)
        except ValueError as error:raise OpenPineError(Diagnostic('RUNTIME_ERROR','ORDER_QUANTITY',str(error),
            language_version=self.evaluation.program.identity.language_version)) from error
        self.publish_events(events)
        self.evaluation.order_intents=[]

    def submit_orders(self, evaluation, intents, index, time, **options):
        if getattr(self.broker,"performance",None):
            options["comments"]=evaluation.order_comments.copy()
        evaluation.order_comments.clear()
        if intents and evaluation.immediate_closes:
            options["immediate"]=evaluation.immediate_closes.copy()
        evaluation.immediate_closes.clear()
        first_order = self.broker.order_count
        if self.fill_alerts is not None:
            self.fill_alerts.samples = evaluation.close_samples
            self.fill_alerts.submitting_disabled = evaluation.disabled_fill_alert_sites
        try:
            events = self.broker.commit(intents, index, time, **options)
        finally:
            if self.fill_alerts is not None:
                self.fill_alerts.submitting_disabled = ()
        if self.fill_alerts is not None:
            self.fill_alerts.submitted(self.broker, first_order, evaluation.disabled_fill_alert_sites)
        return events

    def publish_events(self,events):
        if self.evaluation.observer:
            for event in events:self.evaluation.observer.record(self.evaluation,'broker',broker_event=event)
        if self.sink is None:self.events.extend(events)
        else:self.sink.simulation_emit(events)

    def summary(self):
        from packages.contracts.protection import PROFILE
        value={'schema_version':'openpine.simulation.10' if self.broker.policy.profile_id=='openpine.performance-broker.1' else 'openpine.simulation.9' if self.broker.policy.profile_id=='openpine.risk-broker.1' else 'openpine.simulation.8' if self.broker.policy.profile_id in ('openpine.economics-broker.1','openpine.risk-broker.1','openpine.performance-broker.1') else 'openpine.simulation.7' if self.broker.policy.profile_id in ('openpine.trailing-broker.1','openpine.economics-broker.1','openpine.risk-broker.1','openpine.performance-broker.1') else 'openpine.simulation.6' if self.broker.policy.profile_id in ('openpine.order-group-broker.1','openpine.trailing-broker.1','openpine.economics-broker.1','openpine.risk-broker.1','openpine.performance-broker.1') else 'openpine.simulation.5' if self.broker.policy.profile_id=='openpine.lot-broker.1' else 'openpine.simulation.4' if self.broker.policy.profile_id=='openpine.pending-entry-broker.1' else 'openpine.simulation.3' if self.broker.policy.profile_id=='openpine.partial-broker.1' else 'openpine.simulation.2' if self.broker.policy.profile_id==PROFILE else 'openpine.simulation.1','policy':asdict(self.broker.policy),
            'statistics':self.broker.statistics(),'position':self.broker.position,
            'pending_orders':[asdict(order) for order in self.broker.pending]}
        if self.broker.policy.profile_id==PROFILE:
            from packages.contracts.protection import exit_policy
            value['execution_model']=exit_policy(self.evaluation.program.identity.language_version)
            value['pending_protection']=asdict(self.broker.protection) if self.broker.protection else None
        if self.broker.policy.profile_id=='openpine.partial-broker.1':
            from packages.contracts.partial_exits import partial_policy
            value['execution_model']=partial_policy(self.evaluation.program.identity.language_version)
            value['pending_protections']=[asdict(o) for o in self.broker.protections.values()]
        if self.broker.policy.profile_id=='openpine.pending-entry-broker.1':
            from packages.contracts.pending_entries import entry_policy
            value['execution_model']=entry_policy(self.evaluation.program.identity.language_version)
            value['pending_protections']=[asdict(o) for o in self.broker.protections.values()]
            value['pending_entries']=[asdict(o) for o in sorted(self.broker.entries.values(),key=lambda o:o.sequence)]
        if self.broker.policy.profile_id in ('openpine.lot-broker.1','openpine.order-group-broker.1','openpine.trailing-broker.1','openpine.economics-broker.1','openpine.risk-broker.1','openpine.performance-broker.1'):
            from packages.contracts.lots import lot_policy
            value['execution_model']=lot_policy(self.evaluation.program.identity.language_version)
            value['pending_protections']=[self.broker.order_payload(o) for o in sorted(self.broker.protections.values(),key=lambda o:o.sequence)]
            value['pending_entries']=[asdict(o) for o in sorted(self.broker.entries.values(),key=lambda o:o.sequence)]
            value['lots']=[dict(p) for p in self.broker.ledger.ordered()]
            if self.broker.groups:
                from packages.contracts.order_groups import group_policy
                value['execution_model']=group_policy(self.evaluation.program.identity.language_version)
                value['order_groups']=self.broker.groups.statistics()
                value['pending_entries']=[self.broker.describe_entry(o) for o in sorted(self.broker.entries.values(),key=lambda o:o.sequence)]
                value['pending_protections']=[self.broker.describe_protection(o) for o in sorted(self.broker.protections.values(),key=lambda o:o.sequence)]
        if self.broker.policy.profile_id in ('openpine.trailing-broker.1','openpine.economics-broker.1','openpine.risk-broker.1','openpine.performance-broker.1'):
            from packages.contracts.trailing import trailing_policy
            value['execution_model']=trailing_policy(self.evaluation.program.identity.language_version)
            if self.broker.ordered_trails:
                value['execution_model'].update(
                    intrabar='ordered_extrema_or_observed_prices',
                    intrabar_activation='ratchet_on_arrival_effective_on_next_leg',
                    ambiguous='ordered_legs_stop_before_limit_on_same_touch',
                    ordered_sites=sorted(self.broker.ordered_trails))
            value['exit_states']=self.broker.exits.statistics()
        if self.broker.policy.profile_id in ('openpine.economics-broker.1','openpine.risk-broker.1','openpine.performance-broker.1'):
            from packages.contracts.economics import economics_policy
            value['execution_model']={'economics':economics_policy(self.evaluation.program.identity.language_version),'exits':value['execution_model']}
        if getattr(self.broker,'risk',None):
            from packages.contracts.risk import risk_policy
            risk=risk_policy(self.evaluation.program.identity.language_version)
            if any(getattr(n,'overload_id','').endswith('+settings') for n in self.evaluation.program.statements):
                risk.update(declarations='global_once_per_kind_frozen_at_launch',
                            messages='bounded_frozen_journal_metadata_no_alert_transport')
            value['execution_model']={'risk':risk,'economics':value['execution_model']}
        if getattr(self.broker,'performance',None):
            from packages.contracts.performance import policy
            value['execution_model']={'performance':policy(self.evaluation.program.identity.language_version),'broker':value['execution_model']}
        if self.broker.pointvalue!=1:
            value['execution_model']['pointvalue']=self.broker.text(self.broker.pointvalue)
        if getattr(self.broker,'margin',None):
            value['execution_model']['margin']=self.broker.margin.description()
        if self.broker.limit_verification:
            value['execution_model']['limit_verification']={
                'price_distance':str(self.broker.limit_verification),
                'fill_price':'limit',
                'lot_entry_order':'nearest_extreme_first_then_distance_then_sequence'}
        if hasattr(self.broker, 'contract_model'):
            value['execution_model'] = self.broker.contract_model()
        if hasattr(self,'cycle'):value['calculation_cycle']=self.cycle.summary()
        from packages.contracts.strategy_queries import CALC_SUFFIX, calculation
        header = self.evaluation.program.statements[0]
        if CALC_SUFFIX in header.overload_id:
            from packages.simulation.broker.returns import monthly_ratios
            rate, count, ticks = calculation(header)
            if self.sink is not None and hasattr(self.sink, 'simulation_marks'):
                marks = self.sink.simulation_marks()
            else:
                events = self.events if self.sink is None else self.sink.events
                marks = (event for event in events if event['kind'] == 'mark')
            start = getattr(self.evaluation, 'calculation_start', 0)
            value['calculation'] = dict(calc_bars_count=count, first_chart_bar=start,
                                        calc_on_every_history_tick=ticks, risk_free_rate=rate)
            value['risk_adjusted_returns'] = monthly_ratios(
                marks, self.broker.policy.initial_capital, rate, start)
        return value

    def decorate(self,result):
        values={f.name:getattr(result,f.name) for f in fields(result) if f.init}
        if 'polylines' in values:
            result_type = StrategyPolylineRunResult
        elif 'linefills' in values:
            result_type = StrategyLineFillRunResult
        elif 'tables' in values:
            result_type = StrategyTableRunResult
        elif 'boxes' in values:
            result_type = StrategyBoxRunResult
        elif 'lines' in values:
            result_type = StrategyLineRunResult
        elif 'labels' in values:
            result_type = StrategyLabelRunResult
        else:
            result_type = StrategyRunResult
        return result_type(**values,simulation={**self.summary(),'events':tuple(self.events)})

    def checkpoint(self):return {'broker':self.broker.checkpoint(),'events':self.events if self.sink is None else None}

    def restore(self,value,count,last_time,*,observation=None):
        if type(value) is not dict or value.keys()!={'broker','events'}:raise ValueError('Invalid simulation checkpoint fields.')
        boundary_count=count+(bool(observation and observation['active']))
        boundary_time=observation['bar_time'] if observation else last_time
        if getattr(self.broker,'performance',None):
            from decimal import localcontext
            if self.broker.performance.history.count:raise ValueError('Trade history restore requires a fresh destination.')
            events=value['events'] if self.sink is None else self.sink.simulation_prefix_events()
            with localcontext() as precision:
                precision.prec=80
                for event in events:
                    if event['kind']=='trade':
                        if type(event['bar_index']) is not int or not 0<=event['bar_index']<boundary_count or type(event['time']) is not int or event['time']>boundary_time:raise ValueError('Trade history crosses the checkpoint boundary.')
                        self.broker.performance.closed(event['value'],event['bar_index'],event['time'])
        extra={'observation':observation} if observation is not None else {}
        self.broker.restore(value['broker'],count=count,last_time=last_time,sites=self.sites,**extra)
        if self.orders_start_ms is not None and last_time<self.orders_start_ms and (self.broker.position or self.broker.pending or self.broker.order_count):
            raise ValueError('Warmup broker must not contain orders or positions.')
        if self.sink is None:
            events=value['events']
            if type(events) is not list or len(events)!=self.broker.event_count:raise ValueError('Invalid in-memory ledger prefix.')
            for index,event in enumerate(events):
                if (type(event) is not dict or event.keys()!={'sequence','bar_index','time','kind','value'} or event['sequence']!=index
                        or type(event['bar_index']) is not int or not 0<=event['bar_index']<boundary_count):raise ValueError('Invalid in-memory ledger event.')
            if not events or events[-1]['kind']!='mark' or events[-1]['bar_index']!=boundary_count-1 or events[-1]['time']!=boundary_time or events[-1]['value']!=self.broker.statistics():
                raise ValueError('Broker state differs from the last in-memory journal mark.')
            self.events=list(events)
        elif value['events'] is not None:raise ValueError('Streaming broker state must reference the output ledger prefix.')
