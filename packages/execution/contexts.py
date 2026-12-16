"""Deterministic requested-bar scheduling inside one historical worker."""
from packages.contracts.trading import STRATEGY_DECLARATIONS

from dataclasses import asdict,fields,replace
import heapq

from packages.contracts import BarFrame,CallIR,LiteralIR,ProgramIR,ValueType,Diagnostic,OpenPineError,ArgumentIR
from packages.contracts.contexts import (ContextBinding,ContextBoxRunResult,ContextIdentity,ContextLabelRunResult,ContextLineFillRunResult,ContextLineRunResult,ContextPolylineRunResult,ContextRunResult,ContextTableRunResult,MarketContext,
    RequestIdentity)
from packages.contracts.calendar import aligned,next_open,requestable
from packages.contracts.context_ir import request_nodes,request_flags,request_expression,missing_request
from packages.contracts.request_results import graph as request_graph, packet_cost
from packages.contracts.arrays import MAX_CELLS
from packages.contracts.heikin_ashi import CANDLE_TYPE, transforms
from packages.contracts.synthetic_tickers import CandleView, requires_pinned_routes, resolved_view
from packages.contracts.wire import digest
from .heikin_ashi import candle, restore_pair

SCHEMA="openpine.context-state.1"


def invalid(message):raise OpenPineError(Diagnostic("INPUT_INVALID","CONTEXT_INPUT",message))


def validate_source(context,source):
    if (context.context_id,context.symbol,context.timeframe)!=(source.identity.context_id,source.identity.symbol,source.identity.timeframe):
        invalid("Context metadata differs from its pinned dataset.")


class ValueSink:
    def __init__(self):self.last=None
    @property
    def last(self):return self._last
    @last.setter
    def last(self,value):
        self._last=value
        self.cells=packet_cost(value)
    def emit(self,site,title,value_type,value,index,timestamp):self.last=value


def expression_program(program,expression,runtime,request_span=None,*,raw=False):
    from packages.contracts import TupleType,EvaluateIR
    from packages.contracts.scopes import site_id
    def call(operation,arguments,span):
        contract=next(c for c in runtime.contracts.values() if c.operation==operation
            and len(c.parameter_ids)==len(arguments)
            and all(arg.value_type.base in allowed for arg,allowed in zip(arguments,c.parameter_types,strict=True)))
        return CallIR(contract.symbol_id,contract.overload_id,contract.assertion_id,contract.signature_sha256,operation,
            tuple(ArgumentIR(pid,arg,'source',i) for i,(pid,arg) in enumerate(zip(contract.parameter_ids,arguments,strict=True))),
            tuple(range(len(arguments))),contract.effects,contract.result_type,site_id('call',span),span)
    def environment_program(result):
        from packages.contracts.model import ObjectIR,ObjectProgramIR
        from packages.contracts.context_ir import ir_nodes
        used={n.type_id for n in ir_nodes(result.statements) if isinstance(n,ObjectIR)}
        if used:
            from packages.contracts.objects import is_object
            for _ in range(len(program.object_types)):
                previous=len(used)
                used.update(f.base for t in program.object_types if t.type_id in used
                            for f in t.fields if is_object(f.base))
                if previous==len(used):break
            result=ObjectProgramIR(result.identity,result.statements,result.bindings,result.language_policy,result.functions,
                                   object_types=tuple(t for t in program.object_types if t.type_id in used))
        from packages.contracts.environment import uses_environment
        from packages.contracts.overloads import seal_schema
        from packages.contracts.prepared_requests import uses_prepared,base_schema
        if uses_prepared(result):
            return seal_schema(replace(result,schema_version='openpine.typed-ir.11'))
        from packages.contracts.arrays import uses_arrays
        from packages.contracts.loops import uses_loops
        if uses_arrays(result) or uses_loops(result) or used:
            return seal_schema(replace(result,schema_version=base_schema(result)))
        return seal_schema(replace(result,schema_version='openpine.typed-ir.10') if uses_environment(result) else result)
    declaration=program.statements[0]
    from packages.contracts.script_operations import header_history
    if (declaration.operation in STRATEGY_DECLARATIONS or header_history(declaration) is not None
            or len(declaration.arguments)>3):
        declaration=call('harness.indicator',(LiteralIR('',ValueType('string'),declaration.span),
            LiteralIR('',ValueType('string'),declaration.span),LiteralIR(False,ValueType('bool'),declaration.span)),declaration.span)
    else:
        # Private metadata has no chart declaration dependencies. The original
        # declaration (including helper calls) runs only in the primary context.
        defaults={"string":"","bool":False,"int":0,"float":0.0}
        declaration=replace(declaration,arguments=tuple(replace(a,expression=LiteralIR(
            defaults[a.expression.value_type.base],ValueType(a.expression.value_type.base),a.expression.span)) for a in declaration.arguments))
    inputs,bindings,functions=request_expression(program,expression)
    if raw or isinstance(expression.value_type,TupleType) or expression.value_type.base in ('int','bool','string','color') or request_graph(expression.value_type):
        result=ProgramIR(program.identity,(declaration,*inputs,EvaluateIR(expression,expression.span)),
            bindings=bindings,functions=functions,language_policy=program.language_policy,
            schema_version='openpine.typed-ir.7' if isinstance(expression.value_type,TupleType) else 'openpine.typed-ir.5')
        from packages.contracts.composite import uses_composite
        from packages.contracts.inputs import definitions
        if uses_composite(result):result=replace(result,schema_version='openpine.typed-ir.7')
        elif definitions(result):result=replace(result,schema_version='openpine.typed-ir.6')
        return environment_program(result)
    plot=call('visual.plot',(expression,LiteralIR('',ValueType('string'),expression.span)),request_span or expression.span)
    from packages.contracts.inputs import definitions
    result=ProgramIR(program.identity,(declaration,*inputs,plot),bindings=bindings,functions=functions,
        language_policy=program.language_policy)
    if definitions(result):result=replace(result,schema_version='openpine.typed-ir.6')
    from packages.contracts.composite import uses_composite
    return environment_program(replace(result,schema_version='openpine.typed-ir.7') if uses_composite(result) else result)


def prepare_expression(program,node,runtime,sink,settings=None,*,raw=False):
    from packages.contracts import TupleType
    from packages.contracts.nested_requests import private_expression
    private=expression_program(program,private_expression(node.arguments[2].expression),runtime,node.span,raw=raw)
    if settings and 'random_seed' in settings:
        # A private expression can exclude all random sites in its owning chart.
        from packages.contracts.inputs import definitions, settings_for
        sites=[]
        definitions(private,random_sites=sites)
        if not sites:
            settings=settings_for(private,settings['values'])
    evaluation=(runtime.prepare_expression(private,sink,settings=settings) if raw or isinstance(node.value_type,TupleType) or node.value_type.base in ('int','bool','string','color') or request_graph(node.value_type)
        else runtime.prepare(private,output_sink=sink,settings=settings))
    evaluation.storage_owner='request '+node.call_site_id
    return evaluation

class Group:
    def __init__(self,binding,source,mode,requests,runtime,program,settings=None,*,raw=False,execution_time_ms=None,heikin_ashi=False):
        self.binding,self.source,self.mode=binding,source,mode
        self.scheduled='market_schedule' in getattr(source,'manifest',{}).get('provenance',{})
        self.heikin_ashi,self.ha_pair=heikin_ashi,None
        self.cursor=0;self.iterator=None;self.next=None;self.exhausted=False;self.last_time=None
        self.records={}
        self.nesting_depth = 0
        self.inner_lookahead = False
        self.inner_sources = {}
        self.windows={}
        self.conversions={}
        self.read_start=0
        self.read_end=source.identity.count
        for node in requests:
            from packages.contracts import TupleType
            sink=ValueSink();evaluation=prepare_expression(program,node,runtime,sink,settings,raw=raw)
            from packages.contracts.environment import uses_environment,source_environment
            from packages.contracts.dynamic_requests import has_dynamic_targets
            if uses_environment(evaluation.program) or has_dynamic_targets(evaluation.program):
                from packages.contracts.chart_clock import uses_chart_end
                evaluation.environment=source_environment(source, include_dataset_end=uses_chart_end(evaluation.program),
                                                          execution_time_ms=execution_time_ms)
            self.records[node.call_site_id]=(node,evaluation,sink)

    def configure_windows(self, limits, end):
        self.windows = {site:(max(0,end-count),end) for site,count in limits.items()}
        if len(self.windows)==len(self.records):
            self.read_start=min(start for start,_ in self.windows.values())
            self.read_end=end
            self.cursor=self.read_start

    @property
    def key(self):
        key = self.binding.context.context_id+":"+self.mode+(':'+CANDLE_TYPE if self.heikin_ashi else '')
        if self.inner_lookahead:
            key += ':inner-open'
        return f'{key}:nested:{self.nesting_depth}' if self.nesting_depth else key

    def visibility_time(self, stamp):
        return stamp if self.mode == 'on' else next_open(stamp,self.binding.context.timeframe)

    @property
    def observation_count(self):
        return self.cursor

    def available(self, stamp, primary_time, available_at):
        if self.inner_lookahead:
            # The open at exactly the enclosing close belongs to the next candle.
            return stamp < available_at
        return self.visibility_time(stamp) <= (primary_time if self.mode == 'on' else available_at)

    def peek(self):
        if self.windows and self.cursor>=self.read_end:return None
        if self.iterator is None and not self.exhausted:self.iterator=iter(self.source.read_from(self.cursor))
        if self.next is None and not self.exhausted:
            try:self.next=next(self.iterator)
            except StopIteration:self.exhausted=True;self.close()
        return self.next

    def close(self):
        if self.iterator is not None and hasattr(self.iterator,"close"):self.iterator.close()
        self.iterator=None;self.next=None

    def step(self,cancelled):
        bar=self.peek();tf=self.binding.context.timeframe
        if not aligned(bar.time,tf) or self.last_time is not None and bar.time<next_open(self.last_time,tf):
            invalid("Requested bars violate the aligned UTC candle time rule.")
        if cancelled and cancelled():raise OpenPineError(Diagnostic("EXECUTION_CANCELLED","CANCELLED","Execution cancelled."))
        frame=BarFrame(self.source.identity.context_id,self.cursor-getattr(self,'start',0),bar.time,bar.close,bar.open,bar.high,bar.low,bar.volume)
        pair = self.ha_pair
        if self.heikin_ashi:
            frame, pair = candle(frame, pair)
        for site,(_,evaluation,sink) in self.records.items():
            if site in self.inner_sources:
                evaluation.request_values = {}
            for child,child_evaluation,child_sink,gaps,mode,key in self.inner_sources.get(site,()):
                observed = child_sink.last
                if gaps == 'on' and evaluation.count and child_evaluation and child_evaluation.count:
                    if mode == 'on':
                        unchanged = child_evaluation.last_time <= evaluation.last_time
                    else:
                        unchanged = (next_open(child_evaluation.last_time,child.arguments[1].expression.value)
                                     <= next_open(evaluation.last_time,tf))
                    if unchanged:
                        observed = None
                if observed is None:
                    observed = missing_request(child.value_type,evaluation.program.identity.language_version)
                evaluation.request_values[key] = observed
            if site in self.windows:
                start,end=self.windows[site]
                if not start<=self.cursor<end:
                    continue
                evaluation.step(replace(frame,bar_index=self.cursor-start))
            else:
                evaluation.step(frame)
            convert = self.conversions.get(site)
            if convert is not None:
                at = bar.time if self.mode == "on" else next_open(bar.time,tf)-1
                sink.last = convert(sink.last,at)
        self.ha_pair = pair
        self.cursor+=1;self.last_time=bar.time;self.next=None

    def values(self,before,primary_time):
        from packages.contracts import TupleType
        if self.scheduled and before==self.read_start and self.last_time is not None:
            # Candles already visible before the first chart bar seed gaps_off.
            # A gaps_on observation belongs to its original availability window.
            visible=self.visibility_time(self.last_time)
            if visible < primary_time or (visible == primary_time and self.mode == 'off'):
                before=self.cursor
        result={}
        for site,(node,evaluation,sink) in self.records.items():
            value=sink.last if request_flags(node,evaluation.program.identity.language_version)[0]=='off' or self.observation_count!=before else None
            if site in self.windows and request_flags(node,evaluation.program.identity.language_version)[0]=="on":
                start,end=self.windows[site]
                if min(self.cursor,end)<=max(before,start):value=None
            if value is None:value=missing_request(node.value_type,evaluation.program.identity.language_version)
            result[site]=value
        return result

    def checkpoint(self,*,streaming=False):
        return {"cursor":self.cursor,"last_time":self.last_time,"records":{
            site:{"runtime":evaluation.checkpoint(streaming=streaming) if evaluation.count else None,"last":sink.last}
            for site,(_,evaluation,sink) in self.records.items()},
            **({CANDLE_TYPE: self.ha_pair} if self.heikin_ashi else {})}

    def expected_cursor(self, site, cursor, timestamp):
        start, end = self.windows.get(site, (0, self.source.identity.count))
        return max(0,min(cursor,end)-start), timestamp if cursor<=end else None, end

    def restore(self,state):
        fields = {'cursor', 'last_time', 'records'}
        if self.heikin_ashi:
            fields.add(CANDLE_TYPE)
        if (type(state) is not dict or state.keys()!=fields
                or type(state["cursor"]) is not int or not self.read_start<=state["cursor"]<=self.read_end
                or type(state["records"]) is not dict or state["records"].keys()!=self.records.keys()):
            raise ValueError("Invalid requested context cursor/state.")
        cursor=state["cursor"]
        pair = restore_pair(state[CANDLE_TYPE], cursor) if self.heikin_ashi else None
        if cursor>self.read_start:
            if type(state["last_time"]) is not int:raise ValueError("Invalid requested timestamp.")
            if hasattr(self.source,"verify_cursor"):self.source.verify_cursor(cursor,state["last_time"])
        elif state["last_time"] is not None:raise ValueError("Empty context has a timestamp.")
        for site,(node,evaluation,sink) in self.records.items():
            row=state["records"][site]
            if type(row) is not dict or row.keys()!={"runtime","last"}:raise ValueError("Invalid requested expression state.")
            expected_count, expected_time, end = self.expected_cursor(site,cursor,state['last_time'])
            if expected_count:
                evaluation.restore(row["runtime"])
                if evaluation.count!=expected_count or evaluation.context_id!=self.source.identity.context_id or (expected_time is not None and evaluation.last_time!=expected_time):
                    raise ValueError("Requested expression cursor differs from its context.")
                if cursor > end and hasattr(self.source, "verify_cursor"):
                    self.source.verify_cursor(end, evaluation.last_time)
                from packages.contracts import TupleType
                value=row['last']
                if isinstance(node.value_type,TupleType) and not request_graph(node.value_type):
                    if type(value) not in (tuple,list):raise ValueError('Invalid requested tuple encoding.')
                    value=tuple(value)
                if not evaluation.matches_request(value,node.value_type):raise ValueError("Invalid requested last value.")
                sink.last=value
            elif row["runtime"] is not None or row["last"] is not None:raise ValueError("Empty context has runtime state.")
        self.cursor,self.last_time=cursor,state["last_time"]
        self.ha_pair = pair


class SyntheticGroup(Group):
    def __init__(self, binding, source, mode, requests, runtime, program, settings, *, view, execution_time_ms, primary_tf=None):
        from .synthetic_candles import SyntheticCandles
        super().__init__(binding, source, mode, requests, runtime, program, settings,
                         execution_time_ms=execution_time_ms)
        from packages.contracts.market_prints import index
        self.prints = (source.print_windows() if hasattr(source, 'print_windows')
                       else index(getattr(source,'manifest',{}).get('provenance',{})))
        from packages.contracts import intrabar_windows
        self.lower = intrabar_windows.index(getattr(source,'manifest',{}).get('provenance',{}))
        self.candles = SyntheticCandles(view)
        # Same-interval Renko lookahead_on merges by the first millisecond
        # of the requested bar. Compute every brick for expression history.
        self.renko_open = (view.kind == 'renko' and mode == 'on'
                           and binding.context.timeframe == primary_tf)
        self.brick_offset = 0
        self.first_brick = {}
        for _, evaluation, _ in self.records.values():
            evaluation.confirmed_synthetic_frames = True

    @property
    def key(self):
        from dataclasses import astuple
        return f'{super().key}:synthetic:{digest(astuple(self.candles.view))}'

    @property
    def observation_count(self):
        return self.candles.count

    def visibility_time(self, stamp):
        return next_open(stamp,self.binding.context.timeframe)

    def available(self, stamp, primary_time, available_at):
        return self.visibility_time(stamp) <= available_at

    def step(self, cancelled):
        bar = self.peek()
        tf = self.binding.context.timeframe
        if not aligned(bar.time, tf) or self.last_time is not None and bar.time < next_open(self.last_time, tf):
            invalid('Synthetic candle source violates its aligned UTC interval.')
        if cancelled and cancelled():
            raise OpenPineError(Diagnostic('EXECUTION_CANCELLED', 'CANCELLED', 'Execution cancelled.'))
        frame = BarFrame(self.source.identity.context_id, self.cursor, bar.time, bar.close,
                         bar.open, bar.high, bar.low, bar.volume)
        prints = self.prints.get(bar.time)
        if prints:
            from packages.contracts.market_prints import checked
            checked(bar, prints, tf)
        lower = self.lower.get(bar.time)
        if lower:
            from packages.contracts.intrabar_windows import checked as check_lower
            check_lower(bar, lower, tf)
        bricks = self.candles.advance(frame, visible_at=self.visibility_time(bar.time),
                                       prints=prints, lower=lower)
        self.first_brick.clear()
        for index, observation in enumerate(bricks):
            if self.renko_open:
                self.brick_offset = index
            if cancelled and cancelled():
                raise OpenPineError(Diagnostic('EXECUTION_CANCELLED', 'CANCELLED', 'Execution cancelled.'))
            for site, (_, evaluation, sink) in self.records.items():
                if self.renko_open:
                    # Keep the environment clock aligned for calendar validation.
                    evaluation.renko_offset_ms = index
                evaluation.step(observation)
                if site in self.conversions:
                    sink.last = self.conversions[site](sink.last, observation.observation_time_ms - 1)
                if self.renko_open and index == 0 and len(bricks) > 1:
                    self.first_brick[site] = sink.last
        self.cursor += 1
        self.last_time = bar.time
        self.next = None

    def values(self, before, primary_time):
        from packages.contracts.context_ir import request_flags, missing_request
        stamp = self.candles.last_time
        changed = (stamp is not None and self.visibility_time(stamp) > primary_time
                   and self.observation_count != before)
        # When no new brick arrived, a previous millisecond suffix may be
        # crossing the chart boundary for the first time, even with gaps_on.
        if self.renko_open and self.brick_offset and stamp is not None:
            changed |= self.visibility_time(stamp) == primary_time
        visible = {}
        for site,(node,evaluation,sink) in self.records.items():
            version = evaluation.program.identity.language_version
            value = self.first_brick.get(site, sink.last) if stamp == primary_time else sink.last
            if value is None or not changed and request_flags(node,version)[0] == 'on':
                value = missing_request(node.value_type, version)
            visible[site] = value
        return visible

    def checkpoint(self, *, streaming=False):
        state = super().checkpoint(streaming=streaming)
        if self.renko_open:
            state['brick_offset'] = self.brick_offset
        return {**state, 'synthetic': self.candles.state()}

    def expected_cursor(self, site, cursor, timestamp):
        label = self.candles.completed_start if self.candles.swings else self.candles.last_time
        return self.candles.count, label, cursor

    def restore(self, state):
        if (not isinstance(state, dict) or 'synthetic' not in state
                or type(state.get('cursor')) is not int or not 0 <= state['cursor'] <= self.read_end
                or state['cursor'] and type(state.get('last_time')) is not int):
            raise ValueError('Invalid synthetic request checkpoint cursor.')
        self.candles.restore(state['synthetic'], state['cursor'], state['last_time'])
        parent = {key: value for key, value in state.items() if key != 'synthetic'}
        if self.renko_open:
            from .synthetic_candles import MAX_BRICKS_PER_CANDLE
            offset = parent.pop('brick_offset', 0)
            if type(offset) is not int or not 0 <= offset < min(MAX_BRICKS_PER_CANDLE, max(1, self.candles.count)):
                raise ValueError('Invalid Renko millisecond offset.')
            self.brick_offset = offset
            self.first_brick.clear()
        super().restore(parent)


class ContextScheduler:
    def __init__(self,program,runtime,primary,source,context_sources,*,settings=None,execution_time_ms=None):
        if type(primary) is not MarketContext:invalid("Requests need an explicit primary market context.")
        if hasattr(source,"bind_identity"):source.bind_identity()
        validate_source(primary,source)
        self.primary,self.source=primary,source
        primary_snapshot=getattr(source,"manifest",{}).get("snapshot_id",source.identity.sha256)
        primary_binding=ContextBinding(primary,primary_snapshot)
        self.inputs=[(primary_binding,source),*context_sources]
        from packages.contracts.dynamic_requests import additional_market_limit
        if (len(self.inputs)>8 and len(self.inputs)>1+additional_market_limit(program)
                or any(type(b) is not ContextBinding for b,_ in self.inputs)):invalid("Invalid context input count/type.")
        if len({b.context.context_id for b,_ in self.inputs})!=len(self.inputs) or len({(b.context.symbol,b.context.timeframe) for b,_ in self.inputs})!=len(self.inputs):
            invalid("Ambiguous context bindings.")
        from packages.contracts.legacy_data import kind as data_service, validate_binding
        archives = {}
        for binding,selected in self.inputs:
            if hasattr(selected,"bind_identity"):selected.bind_identity()
            validate_source(binding.context,selected)
            if hasattr(selected,"manifest") and selected.manifest["snapshot_id"]!=binding.snapshot_id:invalid("Context snapshot reference differs from its source.")
            if hasattr(selected,"manifest") and selected.manifest["provenance"]["provider"]!=binding.context.source:invalid("Context source differs from snapshot provenance.")
            symbol = binding.context.symbol
            if family := data_service(symbol):
                provenance = getattr(selected,'manifest',{}).get('provenance',{})
                try:
                    validate_binding(symbol,binding.context.timeframe,provenance)
                except ValueError as error:
                    invalid(str(error))
                if binding is primary_binding:
                    invalid('The historical archive profile requires a separate primary market.')
                metadata = provenance['legacy_data']
                if family == 'quandl_archive' and archives.setdefault(metadata['ticker'],metadata['source_sha256']) != metadata['source_sha256']:
                    invalid('Quandl columns for a dataset must use the same pinned table.')
            if hasattr(selected,"verify_blocks"):selected.verify_blocks()
        self.identities=tuple(ContextIdentity(b.context,b.snapshot_id,s.identity) for b,s in context_sources)
        self.inputs_sha=digest([{"binding":asdict(b),"dataset":asdict(s.identity)} for b,s in self.inputs])
        available={(b.context.symbol,b.context.timeframe):(b,s) for b,s in self.inputs}
        from packages.contracts.lower_tf import OPERATION,options,requestable as lower_requestable
        from .lower_contexts import LowerGroup
        grouped={};lower_grouped={};descriptors=[]
        from packages.contracts.prepared_requests import resolved_requests
        from packages.contracts.security_currency import target_currency
        from packages.contracts.optional_symbols import resolve_nodes, pinned_sites
        nodes = resolved_requests(program,settings,primary=primary)
        from packages.contracts.nested_requests import enclosing_intervals
        enclosing = enclosing_intervals(nodes)
        catalog = getattr(source,"manifest",{}).get("provenance",{}).get("symbol_catalog")
        self.skipped = {}
        try:
            receipts = resolve_nodes(nodes,available,catalog,language_version=program.identity.language_version)
        except OpenPineError:
            raise
        except ValueError as error:
            raise OpenPineError(Diagnostic('INPUT_INVALID','CONTEXT_INPUT',str(error),
                language_version=program.identity.language_version)) from error
        self.currency_nodes = {n.call_site_id:n for n in nodes if target_currency(n)}
        self.resolved_nodes = nodes
        self.symbol_resolutions = pinned_sites(receipts,{key:b.snapshot_id for key,(b,_) in available.items()},
                                              catalog,required=requires_pinned_routes(program))
        for node, receipt in zip(nodes,receipts,strict=True):
            symbol,timeframe=(node.arguments[i].expression.value for i in (0,1))
            view = resolved_view(node)
            synthetic = isinstance(view, CandleView)
            from packages.contracts.synthetic_tickers import requestable as synthetic_requestable
            compatible = all((synthetic_requestable if synthetic else requestable)(t,timeframe)
                             for t in enclosing.get(node.call_site_id,(primary.timeframe,)))
            if receipt['resolution'] == 'unknown_symbol':
                if node.operation == OPERATION:
                    from packages.contracts.lower_tf import validate_skipped_timeframe
                    validate_skipped_timeframe(node,primary.timeframe,timeframe)
                elif not compatible:invalid("Invalid requested timeframe.")
                gaps, mode = request_flags(node,program.identity.language_version)
                self.skipped[node.call_site_id] = missing_request(node.value_type,program.identity.language_version)
                descriptors.append(RequestIdentity(node.call_site_id,'unknown:'+symbol,gaps,mode,mode=='on' and not synthetic))
                continue
            binding,selected=available[symbol,timeframe]
            from packages.contracts.nested_requests import independent_depth
            depth = independent_depth(node)
            if node.operation==OPERATION:
                ignore,count=options(node);valid=lower_requestable(primary.timeframe,timeframe)
                if not valid and not ignore:invalid('Lower requests require a strictly smaller divisible UTC minute interval.')
                lower_grouped.setdefault((binding.context.context_id,count,not valid,transforms(node),depth),(binding,selected,[]))[2].append(node)
                descriptors.append(RequestIdentity(node.call_site_id,binding.context.context_id,'off','off',False))
                continue
            if not compatible:
                if node.call_site_id not in enclosing:
                    invalid("Requested timeframe must be a supported same/higher multiple or calendar interval of the primary timeframe.")
                invalid("Requested timeframe must be compatible with its enclosing market.")
            gaps,mode=request_flags(node,program.identity.language_version)
            inner_open = mode == 'on' and node.call_site_id in enclosing
            from dataclasses import astuple
            view_key = digest(astuple(view)) if synthetic else ''
            grouped.setdefault((binding.context.context_id,mode,transforms(node),depth,inner_open,view_key),
                               (binding,selected,[]))[2].append(node)
            descriptors.append(RequestIdentity(node.call_site_id,binding.context.context_id,gaps,mode,mode=="on" and not synthetic))
        self.requests=tuple(descriptors);self.event_hook=None
        self.groups={}
        from packages.contracts.context_ir import security_count
        from .lower_contexts import closed_count
        ends={}
        for (_,mode,heikin_ashi,depth,inner_open,view_key),(binding,selected,nodes) in sorted(grouped.items()):
            if view_key:
                group=SyntheticGroup(binding,selected,mode,nodes,runtime,program,settings,
                                     view=resolved_view(nodes[0]),execution_time_ms=execution_time_ms,primary_tf=primary.timeframe)
            else:
                group=Group(binding,selected,mode,nodes,runtime,program,settings,execution_time_ms=execution_time_ms,
                            heikin_ashi=heikin_ashi)
            group.nesting_depth = depth
            group.inner_lookahead = inner_open
            limits={n.call_site_id:count for n in nodes if (count:=security_count(n)) is not None}
            if limits:
                key=binding.context.context_id
                if key not in ends:
                    ends[key]=closed_count(selected,next_open(source.identity.last_ms,primary.timeframe))
                group.configure_windows(limits,ends[key])
            self.groups[group.key]=group
        for (_,count,empty,heikin_ashi,depth),(binding,selected,nodes) in sorted(lower_grouped.items()):
            if binding.context.context_id not in ends:
                ends[binding.context.context_id]=0 if empty else closed_count(selected,next_open(source.identity.last_ms,primary.timeframe))
            group=LowerGroup(binding,selected,count,empty,nodes,runtime,program,settings,ends[binding.context.context_id],
                             execution_time_ms=execution_time_ms,heikin_ashi=heikin_ashi)
            group.nesting_depth = depth
            self.groups[group.key]=group
        from packages.contracts.footprint import requests as footprint_requests, requirement
        if footprint := footprint_requests(program):
            from packages.contracts.environment import source_environment
            from .footprint_feed import FootprintGroup, invalid as invalid_footprint
            try:
                pair = requirement(primary)
                environment = source_environment(source)
            except ValueError as error:
                invalid_footprint(str(error))
            if pair not in available:
                invalid_footprint('Footprint requires a pinned one-minute snapshot for the primary market.')
            if environment.instrument is None:
                invalid_footprint('Footprint requires mintick in the primary snapshot metadata.')
            binding,selected = available[pair]
            group = FootprintGroup(binding,selected,runtime,program,settings,environment.instrument.mintick,primary.timeframe)
            self.groups[group.key] = group
            self.requests = (*self.requests,RequestIdentity(footprint[0].call_site_id,binding.context.context_id,'on','off',False))
        records = {site:record for group in self.groups.values() for site,record in group.records.items()}
        from packages.contracts.nested_requests import child_routes,private_route
        children = child_routes(self.resolved_nodes)
        for group in self.groups.values():
            for site,(node,_,_) in group.records.items():
                for child in children.get(site,()):
                    if child.call_site_id in self.skipped:
                        sink = ValueSink()
                        sink.last = self.skipped[child.call_site_id]
                        inner = child
                        evaluation = None
                    else:
                        inner, evaluation, sink = records[child.call_site_id]
                    gaps,mode = request_flags(inner, program.identity.language_version)
                    group.inner_sources.setdefault(site,[]).append((inner,evaluation,sink,gaps,mode,private_route(inner)))

    def bind_currencies(self, rates):
        if not self.currency_nodes:return
        from packages.contracts.security_currency import bind_conversion, instrument_currency, pin_currency
        chart=instrument_currency(getattr(self.source,'manifest',{}))
        from packages.contracts.security_currency import conversion_inputs
        currencies={g.binding.context.context_id:instrument_currency(getattr(g.source,'manifest',{}))
                    for g in self.groups.values()}
        inputs=conversion_inputs(self.resolved_nodes,
            {r.call_site_id:currencies.get(r.context_id) for r in self.requests},chart)
        self.symbol_resolutions=tuple(pin_currency(site,self.currency_nodes[site.call_site_id],
            *inputs[site.call_site_id],rates) if site.call_site_id in self.currency_nodes else site
            for site in self.symbol_resolutions)
        for group in self.groups.values():
            for site,(node,_,_) in group.records.items():
                if site in self.currency_nodes:
                    group.conversions[site] = bind_conversion(node,*inputs[site],rates)

    def advance(self,bar,cancelled=None):
        if not aligned(bar.time,self.primary.timeframe):invalid("Primary bars violate the aligned UTC candle time rule.")
        return self.advance_available(bar.time,next_open(bar.time,self.primary.timeframe),cancelled)

    def advance_available(self,primary_time,available_at,cancelled=None,*,before=None):
        from .lower_contexts import LowerGroup
        from .footprint_feed import FootprintGroup
        if any(isinstance(g,LowerGroup) for g in self.groups.values()) and not primary_time<=available_at<=next_open(primary_time,self.primary.timeframe):invalid('Invalid primary availability boundary.')
        for group in self.groups.values():
            if isinstance(group,(LowerGroup,FootprintGroup)):group.begin(primary_time)
        before={key:g.observation_count for key,g in self.groups.items()} if before is None else before
        queue=[]
        def enqueue(group):
            candidate=group.peek()
            if candidate is None:return
            if group.available(candidate.time,primary_time,available_at):
                heapq.heappush(queue,(group.visibility_time(candidate.time),group.inner_lookahead,
                                      group.nesting_depth,group.key))
        for group in self.groups.values():enqueue(group)
        while queue:
            event_time,_,_,key=heapq.heappop(queue);group=self.groups[key]
            group.step(cancelled)
            if isinstance(group,LowerGroup):
                group.collect()
                if sum(g.pending_cells for g in self.groups.values() if isinstance(g,LowerGroup))>1000000:invalid('Lower request pending arrays exceed the shared cell budget.')
            if self.event_hook:self.event_hook((event_time,key,group.cursor))
            enqueue(group)
        values=dict(self.skipped)
        if sum(g.pending_cells for g in self.groups.values() if isinstance(g,LowerGroup))>1000000:invalid('Lower request pending arrays exceed the shared cell budget.')
        for key,group in self.groups.items():
            selected=group.values(before[key],primary_time);values.update(selected)
            for site,(node,evaluation,_) in group.records.items():
                if evaluation.observer:evaluation.observer.record(evaluation,'request_visibility',node,value=selected[site],
                    requested_context=group.binding.context.context_id,requested_cursor=group.cursor,requested_time=group.last_time,
                    available_at=primary_time if group.mode=='on' and not group.inner_lookahead
                    and not isinstance(group,SyntheticGroup) else available_at,
                    lookahead=group.mode)
        if self.graph_cells()>MAX_CELLS:invalid("Requested value graphs exceed the shared cell budget.")
        return values

    def graph_cells(self):
        return sum(getattr(sink,"cells",0) for group in self.groups.values() for _,_,sink in group.records.values())

    def checkpoint(self,*,streaming=False):return {key:group.checkpoint(streaming=streaming) for key,group in self.groups.items()}

    def restore(self,state):
        if type(state) is not dict or state.keys()!=self.groups.keys():raise ValueError("Checkpoint context graph differs.")
        for key,group in self.groups.items():group.restore(state[key])
        if self.graph_cells()>MAX_CELLS:raise ValueError("Oversized requested value graphs.")

    def validate_boundary(self,primary_time):
        self.validate_available(primary_time,next_open(primary_time,self.primary.timeframe))

    def validate_available(self,primary_time,available_at):
        for group in self.groups.values():
            if hasattr(group,'validate_window'):group.validate_window(primary_time,available_at)
            if group.last_time is not None and not group.available(group.last_time,primary_time,available_at):
                raise ValueError("Checkpoint requested cursor contains an unavailable future bar.")
            next_bar=group.peek()
            if next_bar is not None and group.available(next_bar.time,primary_time,available_at):
                raise ValueError("Checkpoint requested cursor skipped an available bar.")

    def close(self):
        for group in self.groups.values():group.close()

    def decorate(self,result):
        if hasattr(result, 'polylines'):
            result_type = ContextPolylineRunResult
        elif hasattr(result, 'linefills'):
            result_type = ContextLineFillRunResult
        elif hasattr(result, 'tables'):
            result_type = ContextTableRunResult
        elif hasattr(result, 'boxes'):
            result_type = ContextBoxRunResult
        elif hasattr(result, 'lines'):
            result_type = ContextLineRunResult
        elif hasattr(result, 'labels'):
            result_type = ContextLabelRunResult
        else:
            result_type = ContextRunResult
        return result_type(**{f.name:getattr(result,f.name) for f in fields(result) if f.init},
            primary_context=self.primary,contexts=self.identities,requests=self.requests)

    def decorate_summary(self,summary):
        return {**summary,"schema_version":"openpine.run-summary.4","primary_context":asdict(self.primary),
            "contexts":[asdict(c) for c in self.identities],"requests":[asdict(r) for r in self.requests]}
