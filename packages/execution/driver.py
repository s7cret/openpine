"""One historical event loop for memory and streaming execution."""

import itertools
from bisect import bisect_left
from operator import attrgetter
from types import SimpleNamespace

from packages.contracts import BarFrame,Diagnostic,OpenPineError


class MemorySource:
    def __init__(self,data):
        self.data=data
        self.identity=SimpleNamespace(context_id=data.context_id,count=len(data.bars),symbol=data.symbol,timeframe=data.timeframe,
                                      first_ms=data.bars[0].time if data.bars else None,
                                      last_ms=data.bars[-1].time if data.bars else None)

    def contains_open_time(self, timestamp):
        index = bisect_left(self.data.bars, timestamp, key=attrgetter('time'))
        return index < len(self.data.bars) and self.data.bars[index].time == timestamp

    def bind_identity(self):
        from packages.marketdata import data_identity
        from packages.contracts.storage import DatasetIdentity
        identity=data_identity(self.data)
        self.identity=DatasetIdentity(identity.sha256,identity.context_id,identity.symbol,identity.timeframe,
            len(identity.times),identity.times[0],identity.times[-1],"openpine.historical-json.1")

    def read_from(self,index):
        return itertools.islice(self.data.bars,index,None)

    def verify_cursor(self,index,last_time):
        if type(index) is not int or not 0<index<=len(self.data.bars) or self.data.bars[index-1].time!=last_time:
            raise ValueError("Checkpoint timestamp differs from its memory input cursor.")


def pin_visible_range(source, value=None, *, language_version=None):
    from packages.contracts.visible_range import validate_visible_range

    identity = source.identity
    if value is None:
        value = {'left_ms': identity.first_ms, 'right_ms': identity.last_ms}
    try:
        validate_visible_range(value)
    except ValueError as error:
        raise OpenPineError(Diagnostic('INPUT_INVALID', 'VISIBLE_RANGE_INVALID', str(error),
            language_version=language_version)) from error
    for name, timestamp in value.items():
        if (not identity.first_ms <= timestamp <= identity.last_ms
                or timestamp not in (identity.first_ms, identity.last_ms) and not source.contains_open_time(timestamp)):
            raise OpenPineError(Diagnostic('INPUT_INVALID', 'VISIBLE_RANGE_CANDLE',
                f'{name} must identify a candle opening in the primary snapshot.', language_version=language_version))
    return dict(value)


class HistoricalDriver:
    def __init__(self,evaluation,source,contexts=None,simulation_policy=None,evaluation_window=None,*,trade_history_factory=None,magnifier=None,lower_source=None,execution_time_ms=None,visible_range=None,corporate_actions=None,fx_rates=None):
        self.evaluation,self.source=evaluation,source
        from packages.contracts.strategy_queries import CALC_SUFFIX, calculation
        self.history_ticks = False
        header = evaluation.program.statements[0]
        if CALC_SUFFIX in getattr(header, 'overload_id', ''):
            _, depth, self.history_ticks = calculation(header)
            if depth:
                evaluation.calculation_start = max(0, source.identity.count - depth)
                if evaluation.calculation_start:
                    from packages.runtime.strategy_window import padding_statements
                    evaluation.padding_statements = padding_statements(evaluation.program)
                    if evaluation.time_offsets is not None:
                        rows = iter(source.read_from(evaluation.calculation_start))
                        try:
                            evaluation.calculation_first_ms = next(rows).time
                        finally:
                            if hasattr(rows, 'close'):
                                rows.close()
            if self.history_ticks and contexts and any(g.mode == 'on' for g in contexts.groups.values()):
                raise ValueError('Historical ticks cannot expose lookahead_on prices before close.')
        if magnifier or self.history_ticks:
            from packages.contracts.footprint import requests as footprint_requests
            if footprint_requests(evaluation.program):
                raise ValueError('Footprint requires a complete chart bar without Bar Magnifier or historical ticks.')
        from .corporate import attach, requests as action_requests
        from packages.contracts.strategy_queries import account_currency
        rates = None
        if account_currency(evaluation.program) or corporate_actions is not None or fx_rates is not None or action_requests(evaluation.program) or action_requests(evaluation.program,rates=True):
            metadata = getattr(source,'manifest',{}).get('provenance',{}).get('environment',{})
            rates = attach(evaluation,corporate_actions,source.identity.symbol,source.identity.timeframe,
                   metadata.get('instrument',{}).get('currency'),fx_rates)
        if contexts is not None:
            try:
                contexts.bind_currencies(rates)
            except OpenPineError as error:
                from dataclasses import replace
                raise OpenPineError(replace(error.diagnostic,language_version=evaluation.program.identity.language_version)) from error
        self.evaluation_window=evaluation_window
        if evaluation_window is not None:
            from packages.contracts.optimization import evaluation_window as validate_window
            validate_window(evaluation_window)
            identity=source.identity
            if not evaluation_window['warmup_start_ms']<=identity.first_ms<=evaluation_window['score_start_ms']<=identity.last_ms<evaluation_window['end_ms']:
                raise ValueError('Research input lies outside its frozen evaluation window.')
        self.contexts=contexts
        from packages.contracts.environment import uses_environment,source_environment
        from packages.contracts.visible_range import uses_visible_range
        from packages.contracts.dynamic_requests import has_dynamic_targets
        from packages.contracts.economics import EconomicsPolicy
        from packages.contracts.risk import RiskPolicy
        from packages.contracts.performance import PerformancePolicy
        has_environment = uses_environment(evaluation.program) or (
            isinstance(simulation_policy, (EconomicsPolicy,RiskPolicy,PerformancePolicy)) and bool(getattr(source,'manifest',{}).get('provenance',{}).get('environment')))
        if visible_range is not None or has_environment and uses_visible_range(evaluation.program):
            visible_range = pin_visible_range(source, visible_range,
                                              language_version=evaluation.program.identity.language_version)
        if has_environment or has_dynamic_targets(evaluation.program) or execution_time_ms is not None or visible_range is not None:
            from packages.contracts.chart_clock import uses_chart_end
            evaluation.environment=source_environment(source, include_dataset_end=uses_chart_end(evaluation.program),
                                                      execution_time_ms=execution_time_ms, visible_range=visible_range)
        if has_environment:
            from packages.execution.environment import broker_environment
            simulation_policy=broker_environment(evaluation.environment,simulation_policy,evaluation.program)
        self.phase="ready"
        from packages.contracts.magnifier import admit
        admit(evaluation.program,magnifier)
        if (magnifier is None)!=(lower_source is None):raise ValueError('Magnifier needs exactly one pinned lower source.')
        if magnifier:
            from .magnifier_feed import identities
            identities(source,lower_source)
            if contexts and any(g.mode=='on' for g in contexts.groups.values()):raise ValueError('Magnifier cannot expose requested candles with lookahead_on before close.')
        self.simulation=None;self.cycle=None;self.magnifier=None
        if simulation_policy is not None:
            from packages.execution.trading import TradingExecution
            if magnifier:
                from .magnifier import MagnifierTrading
                from packages.contracts.observed_broker import promote
                simulation_policy=promote(simulation_policy,evaluation.program.identity.language_version,source.identity.timeframe)
                self.simulation=MagnifierTrading(evaluation,simulation_policy,trade_history_factory=trade_history_factory)
                self.simulation.orders_start_ms=evaluation_window['score_start_ms'] if evaluation_window else None
            else:self.simulation=TradingExecution(evaluation,simulation_policy,orders_start_ms=evaluation_window['score_start_ms'] if evaluation_window else None,trade_history_factory=trade_history_factory)
            from packages.contracts.strategy_cycle import selected
            provenance = getattr(source, 'manifest', {}).get('provenance', {})
            if 'derivative_contract' in provenance:
                from packages.contracts.strategy_queries import margins
                from packages.simulation.broker.contract import ContractBroker
                if (magnifier or selected(evaluation.program) or self.history_ticks or margins(header) is not None
                        or account_currency(evaluation.program) or fx_rates or evaluation_window):
                    raise ValueError('Contract execution requires a basic fixed-size market strategy.')
                self.simulation.broker = ContractBroker(simulation_policy, self.simulation.broker.identity,
                                                         provenance['derivative_contract'], source.identity)
            if magnifier or selected(evaluation.program):
                from .strategy_cycle import StrategyCycle
                self.cycle=StrategyCycle(evaluation,self.simulation,magnifier['cycle_settings'] if magnifier else None,historical=bool(magnifier) or self.history_ticks)
        if magnifier:
            from .magnifier import Magnifier
            self.magnifier=Magnifier(self,lower_source,magnifier)

    def __getattr__(self,name):return getattr(self.evaluation,name)

    def checkpoint(self,*,streaming=False):
        if self.magnifier:return self.magnifier.checkpoint(streaming=streaming)
        primary=self.evaluation.checkpoint(streaming=streaming)
        if self.contexts is not None:
            from packages.execution.contexts import SCHEMA
            primary={"schema_version":SCHEMA,"count":self.count,"context_id":self.context_id,"last_time":self.last_time,
                "inputs_sha256":self.contexts.inputs_sha,"primary":primary,"groups":self.contexts.checkpoint(streaming=streaming)}
        if self.simulation is not None:
            return {'schema_version':'openpine.trading-state.2' if self.cycle else 'openpine.trading-state.1','count':self.count,'context_id':self.context_id,
                'last_time':self.last_time,'runtime':primary,'simulation':self.simulation.checkpoint(),**({'cycle':self.cycle.checkpoint(streaming=streaming)} if self.cycle else {})}
        return primary

    def output_checkpoint(self,sink):
        if self.magnifier:
            return sink.checkpoint(self.count,simulation_completed=self.simulation.ledger_bars,observations=self.simulation.observations)
        return sink.checkpoint(self.count)

    def finish(self,data):
        result=self.evaluation.finish(data)
        result=self.contexts.decorate(result) if self.contexts is not None else result
        result=self.simulation.decorate(result) if self.simulation is not None else result
        from packages.contracts.inputs import configured_result
        return configured_result(result,self.evaluation.input_settings)

    def finish_stream(self,data):
        result=self.evaluation.finish_stream(data)
        result=self.contexts.decorate_summary(result) if self.contexts is not None else result
        if self.simulation is not None:result.update(schema_version='openpine.run-summary.5',simulation=self.simulation.summary())
        if self.evaluation.input_settings:result.update(schema_version='openpine.run-summary.6',settings=self.evaluation.input_settings)
        if self.evaluation_window is not None:result.update(schema_version='openpine.run-summary.7',evaluation_window=self.evaluation_window)
        return result

    def restore(self,state):
        if self.magnifier:
            try:return self.magnifier.restore(state)
            except BaseException:
                self.evaluation.closed=True
                if self.contexts:self.contexts.close()
                raise
        if type(state) is not dict or type(state.get("count")) is not int or type(state.get("last_time")) is not int:
            raise ValueError("Invalid checkpoint cursor field types.")
        if state["context_id"]!=self.source.identity.context_id or not 0<state["count"]<=self.source.identity.count:
            raise ValueError("Runtime checkpoint belongs to another input cursor.")
        if hasattr(self.source,"verify_cursor"):
            self.source.verify_cursor(state["count"],state["last_time"])
        try:
            simulation=None
            if self.simulation is not None:
                if (state.keys()!=({'schema_version','count','context_id','last_time','runtime','simulation'}|({'cycle'} if self.cycle else set()))
                        or state['schema_version']!=('openpine.trading-state.2' if self.cycle else 'openpine.trading-state.1')
                        or any(state[k]!=state['runtime'][k] for k in ('count','context_id','last_time'))):raise ValueError('Invalid trading checkpoint boundary.')
                simulation=state['simulation'];cycle_state=state.get('cycle');state=state['runtime']
            if self.contexts is not None:
                from packages.execution.contexts import SCHEMA
                if (type(state) is not dict or state.keys()!={"schema_version","count","context_id","last_time","inputs_sha256","primary","groups"}
                        or state["schema_version"]!=SCHEMA or state["inputs_sha256"]!=self.contexts.inputs_sha
                        or any(state[k]!=state["primary"][k] for k in ("count","context_id","last_time"))):
                    raise ValueError("Checkpoint belongs to another context graph/input set.")
                self.contexts.restore(state["groups"])
                self.contexts.validate_boundary(state["last_time"])
                self.evaluation.restore(state["primary"])
            else:self.evaluation.restore(state)
            if self.simulation is not None:
                observation = dict(active=False, bar_time=self.last_time, observations=4*self.count) if self.history_ticks else None
                self.simulation.restore(simulation, self.count, self.last_time, observation=observation)
            if self.cycle:
                observations = self.count * (4 if self.history_ticks else 1)
                self.cycle.restore(cycle_state, count=self.count, sequence=observations-1, active=None,
                                   observations=observations, fill_count=self.simulation.broker.fill_count)
        except BaseException:
            self.evaluation.closed=True
            if self.contexts:self.contexts.close()
            raise
        self.phase="committed"

    def _tick_bar(self, bar, cancelled):
        """Four historical observations, one committed frame and checkpoint cursor."""
        from .magnifier import events
        evaluation, simulation = self.evaluation, self.simulation
        broker = simulation.broker
        index = evaluation.count
        identity = self.source.identity
        from .magnifier_feed import valid
        try:
            valid(bar, identity.timeframe)
        except ValueError as error:
            raise OpenPineError(Diagnostic('INPUT_INVALID','HISTORICAL_TICKS',
                'Historical ticks require aligned positive OHLC and nonnegative volume.')) from error
        anchors = {key:g.observation_count for key, g in self.contexts.groups.items()} if self.contexts else None
        if broker.risk:
            broker.risk.enabled = simulation.orders_start_ms is None or bar.time >= simulation.orders_start_ms
        self.phase = 'executing'
        for event, _ in events(bar, [bar], True, identity.context_id, 4*index,
                               identity.timeframe, identity.timeframe, progressive_volume=True):
            before = broker.fill_count
            price = event.close
            broker.begin(index, event.time, price, price, high=price, low=price, continuing=event.revision != 0)
            requests = self.contexts.advance_available(bar.time, event.event_time, cancelled, before=anchors) if self.contexts else {}
            frame = BarFrame(identity.context_id, index, bar.time, price, event.open, event.high, event.low, event.volume)
            self.cycle.run(frame, event.payload(), confirmed=event.kind=='close', filled=broker.fill_count>before,
                           environment_phase='historical', requests=requests)

    def run(self,*,progress=None,cancelled=None,checkpoint=None,interval=0,pause=None,pause_after=None):
        if self.magnifier:return self.magnifier.run(progress=progress,cancelled=cancelled,checkpoint=checkpoint,interval=interval,pause=pause,pause_after=pause_after)
        evaluation=self.evaluation
        evaluation.cancelled=cancelled
        iterator=iter(self.source.read_from(evaluation.count))
        try:
            for bar in iterator:
                if evaluation.observer:evaluation.observer.cursor(primary_bar=evaluation.count,mode='history',time=bar.time)
                if cancelled and cancelled():
                    raise OpenPineError(Diagnostic("EXECUTION_CANCELLED","CANCELLED","Execution cancelled."))
                if self.history_ticks:
                    self._tick_bar(bar, cancelled)
                else:
                    fills_before=self.simulation.broker.fill_count if self.simulation else 0
                    if self.simulation is not None:
                        self.phase='opening';self.simulation.begin(bar)
                    self.phase='contexts'
                    if self.contexts is not None:self.evaluation.request_values=self.contexts.advance(bar,cancelled)
                    self.phase="executing"
                    frame=BarFrame(self.source.identity.context_id,evaluation.count,bar.time,bar.close,bar.open,bar.high,bar.low,bar.volume)
                    if self.cycle:
                        from packages.contracts.realtime import MarketEvent
                        from packages.contracts.calendar import next_open
                        event=MarketEvent(evaluation.count,frame.context_id,'close',bar.time,next_open(bar.time,self.source.identity.timeframe),0,bar.open,bar.high,bar.low,bar.close,bar.volume)
                        self.cycle.run(frame,event.payload(),confirmed=True,filled=self.simulation.broker.fill_count>fills_before,environment_phase='historical',requests=evaluation.request_values)
                    else:
                        evaluation.step(frame)
                        if self.simulation is not None:
                            self.phase='settling';self.simulation.commit(bar)
                self.phase="committed"
                stopping=(pause and pause()) or (pause_after is not None and evaluation.count>=pause_after)
                if checkpoint and (stopping or interval and evaluation.count%interval==0):
                    self.phase="checkpointing"
                    checkpoint(self)
                    self.phase="committed"
                if progress and (evaluation.count%1000==1 or evaluation.count==self.source.identity.count):
                    progress(evaluation.count,self.source.identity.count)
                if stopping:
                    if checkpoint is None:raise ValueError("Pause requires durable checkpoint support.")
                    self.phase="paused"
                    return False
            if evaluation.count!=self.source.identity.count:
                raise ValueError("Historical input ended at another cursor.")
            self.phase="completed"
            return True
        except BaseException:
            self.phase="failed";evaluation.closed=True
            raise
        finally:
            evaluation.cancelled=None
            if hasattr(iterator,"close"):iterator.close()
            if self.contexts is not None:self.contexts.close()
