"""Closed runtime-state codec. No pickle, imports or constructors chosen by JSON."""

import math
from dataclasses import asdict,fields,is_dataclass

from packages.contracts import CallIR,StoreIR,UserCallIR,HISTORICAL_PROFILE_ID
from packages.runtime.history import Ring,ArrayRing,StorageBudget,LIMIT,CELL_LIMIT
from packages.contracts.dynamic_signals import INTEGER_SOURCE_SUFFIX
from packages.contracts.arrays import ARRAY_BASES, MAX_OBJECTS
from packages.contracts.objects import is_reference
from packages.runtime.array_checkpoints import encode_reference, export_heap, restore_heap, decode_reference, root_heap
from packages.runtime.series import EMAState,SMASeedEMAState
from packages.runtime.series.basic import SMAState,ChangeState,CrossState
from packages.runtime.series.vwma import KIND as VWMA_KIND, OPERATIONS as VWMA_OPERATIONS, VWMAState, export_vwma, restore_vwma
from packages.runtime.sma_checkpoint import export_prefixes,restore_prefixes
from packages.runtime.series.technical import TECHNICAL_KINDS,TECHNICAL_TYPES,export_technical,restore_technical
from packages.runtime.series.composite import COMPOSITE_KINDS,COMPOSITE_TYPES,export_composite,restore_composite,KIND_OPERATIONS
from packages.contracts.loops import repeated_call_sites, ITERATIONS_PER_BAR

from packages.runtime.series.signals import SIGNAL_KINDS,SIGNAL_TYPES,export_signal,restore_signal
from packages.runtime.series.dynamic_windows import KINDS as WINDOW_KINDS,TYPES as WINDOW_TYPES,KIND_OPERATIONS as WINDOW_OPERATIONS,export_window,restore_window
from packages.runtime.series.window_indicators import BY_KIND as INDICATOR_KINDS, TYPES as INDICATOR_TYPES, export_indicator, restore_indicator
from packages.contracts.channel_indicators import OPERATIONS as CHANNEL_OPERATIONS
from packages.runtime.series.channel_indicators import export_channel, restore_channel
from packages.contracts.trend_indicators import OPERATIONS as TREND_OPERATIONS
from packages.runtime.series.trend_indicators import export_trend, restore_trend
from packages.contracts.momentum import OPERATIONS as MOMENTUM_OPERATIONS
from packages.runtime.series.momentum import export_momentum, restore_momentum
from packages.contracts.volume_indicators import OPERATIONS as VOLUME_OPERATIONS
from packages.runtime.series.volume_indicators import export_volume, restore_volume
from packages.contracts.window_statistics import OPERATIONS as STATISTICS_OPERATIONS
from packages.runtime.series.window_statistics import export_statistics, restore_statistics
from packages.contracts.correlation import OPERATIONS as CORRELATION_OPERATIONS, PEARSON, RCI
from packages.contracts.weighted_indicators import ALMA, COG, HMA, OPERATIONS as WEIGHTED_OPERATIONS
from packages.runtime.series.weighted_indicators import WMA, export_hull, restore_hull
from packages.contracts.extrema import CUMULATIVE as CUMULATIVE_EXTREMA, OPERATIONS as EXTREMA_OPERATIONS, SPREAD
from packages.contracts.script_operations import RANDOM
from packages.runtime.script_operations import RandomState
from packages.runtime.series.extrema import CumulativeExtremum, LastDefined, export_spread, restore_spread
from packages.runtime.series.correlation import RankWindow, export_pearson, restore_pearson
from packages.contracts.pivots import OPERATIONS as PIVOT_OPERATIONS
from packages.contracts.pivot_levels import LEVELS as PIVOT_LEVELS
from packages.runtime.series.pivot_levels import export as export_pivot_levels, restore as restore_pivot_levels

from packages.contracts.checkpoint_stream import RecordMapping,RecordSequence
from packages.contracts.overloads import execution_schema
from packages.contracts.chart_points import IR_SCHEMA as POINT_IR, STATE_SCHEMA as POINT_STATE
from packages.contracts.polylines import IR_SCHEMA as POLYLINE_IR, STATE_SCHEMA as POLYLINE_STATE

SCHEMA = "openpine.runtime-state.1"
PRESENTATION_IRS = ('openpine.typed-ir.21','openpine.typed-ir.22','openpine.typed-ir.23','openpine.typed-ir.24',
                    'openpine.typed-ir.25','openpine.typed-ir.26','openpine.typed-ir.27','openpine.typed-ir.28',
                    'openpine.typed-ir.29', POINT_IR, POLYLINE_IR)
VERSIONED_INDICATORS = (CHANNEL_OPERATIONS | frozenset(TREND_OPERATIONS) | MOMENTUM_OPERATIONS |
                       VOLUME_OPERATIONS | STATISTICS_OPERATIONS | PIVOT_OPERATIONS | CORRELATION_OPERATIONS |
                       WEIGHTED_OPERATIONS | EXTREMA_OPERATIONS | {PIVOT_LEVELS})
from packages.runtime.series.dynamic_signals import KINDS as SW_KINDS,TYPES as SW_TYPES,export_window as export_sw,restore_window as restore_sw


def require(condition,message="Invalid runtime checkpoint."):
    if not condition:
        raise ValueError(message)


def integer(value,lo=0,hi=10_000_000):
    require(type(value) is int and lo<=value<=hi)
    return value


def scalar(value,kind=None,*,wide=False):
    if kind=='text_format':
        from packages.contracts.label_text import valid_format
        require(valid_format(value),'Invalid text format checkpoint token.')
        return value
    if kind=='color':
        from packages.contracts.colors import valid
        require(valid(value),'Invalid color checkpoint token.')
        return value
    if kind=='plot_style':
        from packages.contracts.colors import plot_style
        require(plot_style(value),'Invalid plot style checkpoint token.')
        return value
    if kind=='plot_line_style':
        from packages.contracts.colors import plot_line_style
        require(plot_line_style(value),'Invalid plot line style checkpoint token.')
        return value
    if kind=='sort_order':
        from packages.contracts.array_order import valid_order
        require(value is None or valid_order(value),'Invalid sort_order checkpoint value.')
        return value
    from packages.contracts.enums import is_enum,valid_value
    if is_enum(kind):
        require(valid_value(value,kind),'Invalid nominal enum checkpoint value.')
        return value
    require(value is None or type(value) in (int,float,bool,str))
    if type(value) is float:require(math.isfinite(value))
    if type(value) is int:require(value.bit_length()<=4096 if wide else -(2**63)<=value<=2**63-1)
    if type(value) is str:require(len(value)<=65536)
    if kind is not None and value is not None:
        require(type(value) is {"float":float,"int":int,"bool":bool,"string":str}[kind])
    return value


def shape(value,names):
    require(type(value) is dict and value.keys()==set(names))


def layout(program):
    calls,bindings={},{}
    def walk(value):
        if isinstance(value,CallIR):
            calls[value.call_site_id]=value
            if value.operation in ('context.request','context.lower_tf'):
                from packages.contracts.dynamic_requests import caller_arguments
                walk(caller_arguments(value))
                return
        if isinstance(value,StoreIR):bindings[value.binding.binding_id]=value.binding
        if isinstance(value,UserCallIR):
            bindings.update((p.binding_id,p) for p in value.parameters)
        if is_dataclass(value):
            for f in fields(value):walk(getattr(value,f.name))
        elif type(value) is tuple:
            for item in value:walk(item)
    walk(program.statements)
    return calls,bindings


def ring_state(ring):
    return {"items":[encode_reference(v) for v in ring.items],"count":ring.count,"capacity":ring.capacity}


def binds_environment(evaluation):
    environment = evaluation.environment
    return (execution_schema(evaluation.program) == 'openpine.typed-ir.10'
            or environment is not None and (environment.dataset_last_ms is not None
                                            or environment.history_last_index is not None
                                            or environment.execution_time_ms is not None
                                            or environment.visible_range is not None
                                            or environment.market_schedule is not None))


def export_state(evaluation,*,streaming=False):
    from packages.runtime.engine import program_hash
    require(not evaluation.closed and evaluation.at_boundary and evaluation.count>0
        and not evaluation.pending_outputs and not evaluation.history.current,
        "Checkpoint requires a completed historical bar.")
    require(evaluation.program.identity.implementation_profile_id==HISTORICAL_PROFILE_ID,
        "Literal evaluations cannot be checkpointed.")
    def kernel(key):
        state=evaluation.states[key]
        if type(state) is SMASeedEMAState:
            kind,value="ema_seed",{"previous":state.previous,"pending":state.pending}
        elif type(state) is EMAState:kind,value="ema",{"previous":state.previous}
        elif type(state) is SMAState:
            kind,value="sma",{"prefixes":export_prefixes(state),"total":state.total,"count":state.count}
        elif type(state) is VWMAState:kind,value=VWMA_KIND,export_vwma(state)
        elif type(state) is ChangeState:kind,value="change",{"values":ring_state(state.values)}
        elif type(state) is CrossState:kind,value="cross",{"previous":list(state.previous) if state.previous is not None else None}
        elif len(key) == 3 and key[2] in CHANNEL_OPERATIONS:
            kind, value = key[2], export_channel(key[2], state)
        elif len(key) == 3 and key[2] in TREND_OPERATIONS:
            kind, value = key[2], export_trend(key[2], state)
        elif len(key) == 3 and key[2] in MOMENTUM_OPERATIONS:
            kind, value = key[2], export_momentum(key[2], state)
        elif len(key) == 3 and key[2] in VOLUME_OPERATIONS:
            kind, value = key[2], export_volume(key[2], state)
        elif len(key) == 3 and key[2] == PEARSON:
            kind, value = PEARSON, export_pearson(state)
        elif len(key) == 3 and key[2] == RCI:
            kind, value = RCI, ring_state(state.values)
        elif len(key) == 3 and key[2] == ALMA:
            kind, value = ALMA, ring_state(state)
        elif len(key) == 3 and key[2] == COG:
            kind, value = COG, export_window(state)[1]
        elif len(key) == 3 and key[2] == HMA:
            kind, value = HMA, export_hull(state)
        elif len(key) == 3 and key[2] == SPREAD:
            kind, value = SPREAD, export_spread(state)
        elif len(key) == 3 and key[2] == RANDOM:
            kind, value = RANDOM,state.count
        elif len(key) == 3 and key[2] in (*CUMULATIVE_EXTREMA,'series.fixnan'):
            kind, value = key[2], state.value
        elif len(key) == 3 and key[2] in STATISTICS_OPERATIONS:
            kind, value = key[2], export_statistics(state)
        elif len(key) == 3 and key[2] in PIVOT_OPERATIONS:
            kind, value = key[2], ring_state(state)
        elif len(key) == 3 and key[2] == PIVOT_LEVELS:
            kind, value = key[2], export_pivot_levels(state)
        elif type(state) in SW_TYPES:kind,value=export_sw(state)
        elif type(state) in WINDOW_TYPES:kind,value=export_window(state)
        elif type(state) in INDICATOR_TYPES:kind,value=export_indicator(state)
        elif type(state) in SIGNAL_TYPES:kind,value=export_signal(state)
        elif type(state) in TECHNICAL_TYPES:kind,value=export_technical(state)
        elif type(state) in COMPOSITE_TYPES:kind,value=export_composite(state)
        else:raise ValueError("Unregistered runtime state.")
        return {"key":list(key),"kind":kind,"value":value}
    keys=tuple(evaluation.states)
    states=RecordSequence(len(keys),lambda i:kernel(keys[i])) if streaming else [kernel(k) for k in keys]

    return {"schema_version":state_schema(evaluation),"program_sha256":program_hash(evaluation.program),
        **({'presentations':evaluation.presentations} if evaluation.program.schema_version in PRESENTATION_IRS else {}),
        **({'history_plan_sha256':evaluation.history_plan['sha256']} if evaluation.history_pinned else {}),
        **({'environment_sha256':evaluation.environment.sha256 if evaluation.environment else None} if binds_environment(evaluation) else {}),
        **({'heap':export_heap(evaluation.heap,streaming=streaming)} if evaluation.heap is not None else {}),
        **({'settings_sha256':evaluation.input_settings['sha256']} if evaluation.input_settings else {}),
        **({'time_offsets': {key: ring_state(ring) for key, ring in evaluation.time_offsets.items()}}
           if evaluation.time_offsets is not None else {}),
        **{kind: store.checkpoint() for kind, store in evaluation.visual_stores().items()},
        "mode":"memory" if evaluation.output_sink is None else "sink",
        "count":evaluation.count,"context_id":evaluation.context_id,"first_time":evaluation.first_time,
        "last_time":evaluation.last_time,"persistent":{key:encode_reference(value) for key,value in evaluation.persistent.items()},
        "history":RecordMapping(evaluation.history.buffers,lambda key:ring_state(evaluation.history.buffers[key])) if streaming else {key:ring_state(ring) for key,ring in evaluation.history.buffers.items()},
        "states":states,"budget_cells":evaluation.budget.cells,"times":evaluation.times,
        "outputs":[{"site":site,"title":title,"type":asdict(t),"values":values}
                   for site,(title,t,values) in evaluation.outputs.items()]}


def state_schema(evaluation):
    if evaluation.program.schema_version == POLYLINE_IR:
        return POLYLINE_STATE
    if evaluation.program.schema_version == POINT_IR:
        return POINT_STATE
    if evaluation.program.schema_version=='openpine.typed-ir.23':return 'openpine.runtime-state.15'
    if evaluation.program.schema_version=='openpine.typed-ir.22':return 'openpine.runtime-state.14'
    from packages.contracts.drawing_xloc import IR_SCHEMA as XLOC_IR, STATE_SCHEMA as XLOC_STATE
    if evaluation.program.schema_version == XLOC_IR:
        return XLOC_STATE
    from packages.contracts.linefills import IR_SCHEMA as LINEFILL_IR, STATE_SCHEMA as LINEFILL_STATE
    if evaluation.program.schema_version == LINEFILL_IR:
        return LINEFILL_STATE
    if evaluation.tables is not None:
        from packages.contracts.tables import STATE_SCHEMA
        return STATE_SCHEMA
    if evaluation.boxes is not None:
        from packages.contracts.boxes import STATE_SCHEMA
        return STATE_SCHEMA
    if evaluation.lines is not None:
        from packages.contracts.lines import STATE_SCHEMA
        return STATE_SCHEMA
    if evaluation.labels is not None:
        from packages.contracts.labels import STATE_SCHEMA
        return STATE_SCHEMA
    if evaluation.program.schema_version=='openpine.typed-ir.21':return 'openpine.runtime-state.13'
    if evaluation.heap is not None and evaluation.heap.allow_graphs:return 'openpine.runtime-state.12'
    if evaluation.heap is not None and evaluation.heap.allow_matrices:return 'openpine.runtime-state.11'
    if evaluation.heap is not None and evaluation.heap.allow_maps:return 'openpine.runtime-state.10'
    if evaluation.heap is not None and evaluation.heap.allow_views:return 'openpine.runtime-state.9'
    from packages.contracts import EnumProgramIR
    from packages.contracts.object_arrays import uses_object_arrays
    if isinstance(evaluation.program,EnumProgramIR):return 'openpine.runtime-state.8'
    if uses_object_arrays(evaluation.program):return 'openpine.runtime-state.7'
    schema=execution_schema(evaluation.program)
    return ('openpine.runtime-state.6' if schema == 'openpine.typed-ir.10' else
        'openpine.runtime-state.5' if schema == 'openpine.typed-ir.9' else
        'openpine.runtime-state.4' if schema == 'openpine.typed-ir.8' else
        'openpine.runtime-state.3' if schema == 'openpine.typed-ir.7' else
        'openpine.runtime-state.2' if evaluation.input_settings else SCHEMA)


def restore_state(evaluation,state):
    budget=StorageBudget(account=evaluation.budget.allocation.account if evaluation.budget.allocation else None)
    budget.label='restore scratch'
    from packages.runtime.arrays import ArrayHeap
    heap=ArrayHeap(evaluation.program.identity.language_version,budget.allocation.account if budget.allocation else None,tuple(evaluation.heap.object_types.values()),allow_views=evaluation.heap.allow_views,allow_maps=evaluation.heap.allow_maps,allow_matrices=evaluation.heap.allow_matrices,allow_graphs=evaluation.heap.allow_graphs) if evaluation.heap is not None else None
    try:_restore_state(evaluation,state,budget,heap)
    except BaseException:
        budget.close()
        if heap:heap.close()
        raise


def _restore_state(evaluation,state,budget,heap=None):
    from packages.runtime.engine import program_hash
    require(evaluation.count==0 and not evaluation.closed,"Restore needs a fresh admitted evaluation.")
    drawing_stores = evaluation.visual_stores()
    clock_fields = ('time_offsets',) if evaluation.time_offsets is not None else ()
    has_environment = binds_environment(evaluation)
    shape(state,("schema_version","program_sha256","mode","count","context_id","first_time","last_time","persistent",
        "history","states","budget_cells","times","outputs",*drawing_stores,*clock_fields,*(['presentations'] if evaluation.program.schema_version in PRESENTATION_IRS else []),*(['history_plan_sha256'] if evaluation.history_pinned else []),*(['settings_sha256'] if evaluation.input_settings else []),*(['heap'] if evaluation.heap is not None else []),*(['environment_sha256'] if has_environment else [])))
    if evaluation.history_pinned:require(state['history_plan_sha256']==evaluation.history_plan['sha256'],'Checkpoint history plan differs from admitted IR/settings.')
    require(state['schema_version']==state_schema(evaluation) and state["mode"]==("memory" if evaluation.output_sink is None else "sink"))
    if evaluation.input_settings:require(state['settings_sha256']==evaluation.input_settings['sha256'],'Checkpoint belongs to different execution settings.')
    require(state["program_sha256"]==program_hash(evaluation.program),"Checkpoint belongs to a different program.")
    if has_environment:require(state['environment_sha256']==(evaluation.environment.sha256 if evaluation.environment else None),'Checkpoint belongs to another environment.')
    count=integer(state["count"],1,2**63-1)
    from packages.contracts.drawings import BASES as DRAWING_BASES, PLURALS
    drawing_stores = {
        kind: type(store).restore(state[kind], count, capacity=store.capacity) if kind != 'tables'
        else type(store).restore(state[kind], count)
        for kind, store in drawing_stores.items()
    }
    require(type(state["context_id"]) is str and 0<len(state["context_id"])<=256)
    first=integer(state["first_time"],0,2**63-1);last=integer(state["last_time"],first,2**63-1)
    calls,bindings=layout(evaluation.program)
    heap = restore_heap(state['heap'],evaluation.program.identity.language_version,heap=heap) if evaluation.heap is not None else None
    if heap is not None:
        from .arrays import ArrayObject, RecordObject
        from .matrices import MatrixObject
        from .maps import MapObject, MapValues
        for obj in heap.objects.values():
            if type(obj) in (ArrayObject, MatrixObject, MapObject) and obj.element in DRAWING_BASES:
                values = MapValues(obj.items) if type(obj) is MapObject else obj.items
                store = drawing_stores.get('lines' if obj.element == 'linefill' else PLURALS[obj.element])
                limit = getattr(store, 'next_fill_id' if obj.element == 'linefill' else 'next_id', None)
                require(limit is not None and all(item is None or item < limit for item in values),
                        f'Invalid persisted {obj.element} collection reference.')
        require(all(not obj.initial_items for obj in heap.objects.values() if type(obj) is RecordObject),'Confirmed heap retains transient constructor baselines.')
        require(not heap.origins,'Confirmed heap retains constructor collection buffers.')
    if heap is not None:require(heap.next_id <= count * MAX_OBJECTS + 1)
    require(type(state["persistent"]) is dict)
    persistent={}
    for key,value in state["persistent"].items():
        require(key in bindings and getattr(bindings[key],"mode",None) in ('var','varip'))
        kind = bindings[key].value_type.base
        if is_reference(kind):value = decode_reference(value,kind,heap)
        elif kind == 'linefill':
            limit = drawing_stores['lines'].next_fill_id
            require(value is None or type(value) is int and 0 < value < limit, 'Invalid persisted linefill reference.')
        elif kind in PLURALS:
            drawings = drawing_stores[PLURALS[kind]]
            require(value is None or type(value) is int and 0 < value < drawings.next_id, f'Invalid persisted {kind} reference.')
        else:
            scalar(value,kind)
            require(evaluation.matches(value,bindings[key].value_type))
        persistent[key]=value
    def ring(value,kind=None,wide=False,capacity=LIMIT+1):
        shape(value,("items","count","capacity"))
        require(type(value["items"]) is list)
        require(value["capacity"]==capacity and type(value["capacity"]) is int)
        n=integer(value["count"],0,2**63-1)
        require(len(value["items"])==min(n,capacity))
        items = []
        for item in value["items"]:
            if is_reference(kind):
                items.append(decode_reference(item,kind,heap));continue
            if kind in PLURALS:
                ceiling = drawing_stores['lines'].next_fill_id if kind == 'linefill' else drawing_stores[PLURALS[kind]].next_id
                require(item is None or type(item) is int and 0 < item < ceiling, f'Invalid historical {kind} reference.')
                items.append(item)
                continue
            if wide:require(type(item) is int)
            scalar(item,kind,wide=wide)
            items.append(item)
        from packages.contracts.memory import value_kind
        cell_kind='exact' if wide else value_kind(kind)
        result=ArrayRing(budget,heap,capacity) if is_reference(kind) else Ring(budget,capacity,cell_kind)
        result.items=items;result.count=n
        budget.reserve(len(result.items),'string_slot' if cell_kind=='string' else cell_kind)
        if cell_kind=='string':
            from packages.contracts.memory import string_payload
            result.string_bytes=sum(map(string_payload,items));result.payload_label=result.label+' string payload';result.reconcile()
        require(budget.cells<=CELL_LIMIT)
        return result
    require(isinstance(state["history"],(dict,RecordMapping)) and state["history"].keys()==evaluation.history.buffers.keys())
    histories={}
    for key,value in state["history"].items():
        budget.label=evaluation.storage_owner+' / history '+key+' / '+state['context_id']
        source=evaluation.history.sources[key]
        histories[key]=ring(value,source.value_type.base,capacity=evaluation.history.capacities.get(key,LIMIT+1))
        require(histories[key].count==count)
        del value
    time_offsets = None
    if clock_fields:
        from packages.contracts.calendar import MAX_TIME, floor_open
        from .time_offsets import CHART, plan, bucket_open
        chart = evaluation.environment.timeframe
        capacities = plan(evaluation.program, evaluation.input_settings, evaluation.environment)
        shape(state['time_offsets'], capacities)
        require(last < MAX_TIME, 'Checkpoint time offset history exceeds the UTC calendar.')
        time_offsets = {}
        for key, capacity in capacities.items():
            budget.label = f'{evaluation.storage_owner} / time offsets / {key}'
            restored = ring(state['time_offsets'][key], 'int', capacity=capacity)
            period = chart if key == CHART else key
            def opened(stamp):
                if key == CHART:
                    return floor_open(stamp, chart)
                return bucket_open(stamp, period, evaluation.environment.market_schedule)
            calculated = max(0, count - evaluation.calculation_start)
            if not calculated:
                require(restored.count == 0, 'Uncalculated strategy prefix retains time offsets.')
                time_offsets[key] = restored
                continue
            earliest, latest = opened(getattr(evaluation, 'calculation_first_ms', first)), opened(last)
            require(1 <= restored.count <= calculated and (key != CHART or restored.count == calculated),
                    'Checkpoint time offset history count differs from the confirmed prefix.')
            ordered = [restored.ago(i) for i in reversed(range(min(restored.count, capacity)))]
            require(all(type(t) is int and t < MAX_TIME for t in ordered)
                    and ordered[-1] == latest and ordered[0] >= earliest
                    and (restored.count > capacity or ordered[0] == earliest)
                    and all(a < b for a, b in zip(ordered, ordered[1:]))
                    and all(opened(max(0, t)) == t for t in ordered),
                    'Checkpoint time offset history is inconsistent with its calendar.')
            time_offsets[key] = restored
    require(isinstance(state["states"],(list,RecordSequence)) and len(state["states"])<=len(calls))
    kernels={}
    repeated = repeated_call_sites(evaluation.program)
    operations={"ema":"series.ema","ema_seed":"series.ema.sma_seed","sma":"series.sma","change":"series.change",
        **{kind:"series."+kind for kind in TECHNICAL_KINDS},**{kind:"signals."+kind for kind in SIGNAL_KINDS}}
    for row in state["states"]:
        shape(row,("key","kind","value"));key=row["key"];kind=row["kind"];value=row["value"]
        require(type(key) is list and len(key) in (2,3) and all(type(x) is str for x in key))
        key=tuple(key)
        budget.label=evaluation.storage_owner+' / '+' / '.join(key[:2]);budget.scratch(1,'state',budget.label)
        require(key not in kernels and key[0] in calls and key[1]==state["context_id"])
        op=calls[key[0]].operation
        updates = count * (ITERATIONS_PER_BAR + 1) if key[0] in repeated else count
        from packages.contracts.dynamic_signals import independent_vwma
        if op in VWMA_OPERATIONS and independent_vwma(evaluation.program.identity.language_version,calls[key[0]].overload_id):
            require(kind==VWMA_KIND)
        elif kind in (*VERSIONED_INDICATORS,'series.fixnan',RANDOM):
            require(op == kind)
        else:
            require(kind in (*operations,"cross",*COMPOSITE_KINDS,*WINDOW_KINDS,*SW_KINDS,*INDICATOR_KINDS))
            require(op==kind if kind in SW_KINDS or kind in INDICATOR_KINDS else op in WINDOW_OPERATIONS[kind] if kind in WINDOW_KINDS else op in KIND_OPERATIONS[kind] if kind in COMPOSITE_KINDS else op in ("series.cross","series.crossover","series.crossunder") if kind=="cross" else op==operations[kind])
        require(key[2:]==(() if kind in ("ema","ema_seed") else (kind,)))
        if kind == PEARSON:
            result = restore_pearson(value, budget, updates, evaluation.history_capacities[key[0]],
                                     tuple(arg.expression.value_type.base for arg in calls[key[0]].arguments[:2]))
        elif kind == RCI:
            capacity = evaluation.history_capacities[key[0]]
            result = RankWindow(budget, capacity)
            result.values = ring(value, calls[key[0]].arguments[0].expression.value_type.base, capacity=capacity)
            require(0 < result.values.count <= updates)
        elif kind == ALMA:
            result = ring(value, 'float', capacity=evaluation.history_capacities[key[0]])
            require(0 < result.count <= updates)
        elif kind == COG:
            result = restore_window(WMA, value, budget, updates, evaluation.history_capacities[key[0]])
        elif kind == HMA:
            result = restore_hull(value, budget, updates, evaluation.history_capacities[key[0]])
        elif kind == SPREAD:
            result = restore_spread(value, budget, updates, evaluation.history_capacities[key[0]],
                                    calls[key[0]].arguments[0].expression.value_type.base)
        elif kind == RANDOM:
            require(type(value) is int and 0<=value<=updates)
            result = RandomState()
            result.count = value
        elif kind == 'series.fixnan':
            result = LastDefined()
            result.value = scalar(value, calls[key[0]].arguments[0].expression.value_type.base)
        elif kind in CUMULATIVE_EXTREMA:
            result = CumulativeExtremum()
            result.value = scalar(value, calls[key[0]].arguments[0].expression.value_type.base)
        elif kind == PIVOT_LEVELS:
            result = restore_pivot_levels(value, updates)
        elif kind in PIVOT_OPERATIONS:
            result = ring(value, calls[key[0]].arguments[0].expression.value_type.base,
                          capacity=evaluation.history_capacities[key[0]])
            require(0 < result.count <= updates)
        elif kind in STATISTICS_OPERATIONS:
            result = restore_statistics(kind, value, budget, updates, evaluation.history_capacities[key[0]],
                                        calls[key[0]].arguments[0].expression.value_type.base)
        elif kind in VOLUME_OPERATIONS:
            result = restore_volume(kind, value, budget, updates, evaluation.history_capacities[key[0]],
                                    evaluation.program.identity.language_version)
        elif kind in MOMENTUM_OPERATIONS:
            result = restore_momentum(kind, value, budget, updates, evaluation.history_capacities[key[0]],
                                      evaluation.program.identity.language_version)
        elif kind in TREND_OPERATIONS:
            result = restore_trend(kind, value, updates)
        elif kind in CHANNEL_OPERATIONS:
            result = restore_channel(kind, value, budget, updates, evaluation.history_capacities[key[0]],
                                     evaluation.program.identity.language_version,
                                     integer_samples=calls[key[0]].overload_id.endswith('.integer'))
        elif kind==VWMA_KIND:
            result=restore_vwma(value,budget,updates,evaluation.history_capacities[key[0]])
        elif kind in SW_KINDS:
            result=restore_sw(kind,value,budget,updates,evaluation.program.identity.language_version,
                              evaluation.history_capacities[key[0]],integer_source=calls[key[0]].overload_id.endswith(INTEGER_SOURCE_SUFFIX))
        elif kind in WINDOW_KINDS:
            result=restore_window(kind,value,budget,updates,evaluation.history_capacities[key[0]])
        elif kind in INDICATOR_KINDS:
            result=restore_indicator(kind,value,budget,updates,evaluation.history_capacities[key[0]])
        elif kind in SIGNAL_KINDS:
            result=restore_signal(kind,value,budget,updates,calls[key[0]].value_type.base,
                                  evaluation.program.identity.language_version,integer_source=calls[key[0]].overload_id.endswith(INTEGER_SOURCE_SUFFIX))
        elif kind in COMPOSITE_KINDS:
            result=restore_composite(kind,value,budget,updates,evaluation.program.identity.language_version)
        elif kind in TECHNICAL_KINDS:
            result=restore_technical(kind, value, budget, updates,
                integer_source=calls[key[0]].overload_id.endswith(INTEGER_SOURCE_SUFFIX))
        elif kind in ("ema","ema_seed"):
            shape(value,("previous","pending") if kind=="ema_seed" else ("previous",))
            previous=scalar(value["previous"],"float")
            result=SMASeedEMAState(budget=budget) if kind=="ema_seed" else EMAState()
            result.previous=previous
            if kind=="ema_seed":
                require(type(value["pending"]) is list and len(value["pending"])<=updates)
                for item in value["pending"]:require(type(item) is float);scalar(item)
                require(previous is None or not value["pending"])
                result.pending=list(value["pending"])
                result.warmup_label=budget.label+' EMA warmup';result.reconcile()
        elif kind=="sma":
            shape(value,("prefixes","total","count"))
            result=object.__new__(SMAState)
            require(type(value["total"]) is int)
            result.count=integer(value["count"],0,updates);result.total=scalar(value["total"],"int",wide=True)
            capacity=evaluation.history_capacities[key[0]]+1
            if type(value['prefixes']) is dict and 'schema_version' in value['prefixes']:
                result.prefixes=restore_prefixes(value['prefixes'],budget,capacity,result.count,result.total)
            else:result.prefixes=ring(value['prefixes'],'int',wide=True,capacity=capacity)
            require(result.prefixes.count==result.count+1 and result.prefixes.ago(0)==result.total)
        elif kind=="change":
            shape(value,("values",));result=object.__new__(ChangeState)
            result.values=ring(value["values"],calls[key[0]].arguments[0].expression.value_type.base,capacity=evaluation.history_capacities[key[0]])
            require(result.values.count<=updates)
        else:
            shape(value,("previous",));previous=value["previous"]
            require(previous is None or type(previous) is list and len(previous)==2)
            if previous is not None:
                for index,v in enumerate(previous):scalar(v,calls[key[0]].arguments[index].expression.value_type.base)
            result=CrossState();result.previous=tuple(previous) if previous is not None else None
        kernels[key]=result
        del row,value
    require(type(state["budget_cells"]) is int and budget.cells==state["budget_cells"])
    require(type(state["times"]) is list and type(state["outputs"]) is list)
    if state["mode"]=="memory":
        require(len(state["times"])==count and state["times"][0]==first and state["times"][-1]==last)
        require(all(type(t) is int and a<t for a,t in zip([-1,*state["times"][:-1]],state["times"])))
    else:require(not state["times"])
    from packages.contracts.bands import OUTPUTS,output_type,graph,presentation as layer_presentation,validate_call_event
    from packages.contracts import gradient_fill, visual_ohlc
    layer_graph=graph(evaluation.program)
    outputs={}
    for row in state["outputs"]:
        shape(row,("site","title","type","values"));site=row["site"]
        require(site in calls and calls[site].operation in OUTPUTS and site not in outputs)
        t=output_type(calls[site])
        require(row["type"]==asdict(t) and type(row["title"]) is str and len(row["title"])<=65536)
        require(type(row["values"]) is list and len(row["values"])==(count if state["mode"]=="memory" else 0))
        for v in row["values"]:
            scalar(v,t.base)
            if calls[site].operation in (*visual_ohlc.OPERATIONS,*gradient_fill.OPERATIONS):require(v is None)
        outputs[site]=(row["title"],t,row["values"])
    require(set(outputs)=={site for site,call in calls.items() if call.operation in OUTPUTS})
    presentations={}
    if evaluation.program.schema_version in PRESENTATION_IRS:
        from packages.contracts.colors import validate_presentation,valid
        from packages.contracts.markers import OUTPUTS as SIGNAL_OUTPUTS, presentation as signal_presentation
        from packages.contracts.visual_display import FIELD as DISPLAY_FIELD, split_metadata
        raw=state['presentations']
        require(type(raw) is dict and raw.keys()=={site for site,call in calls.items() if call.operation!='visual.plot' and call.operation in OUTPUTS})
        for site,p in raw.items():
            require(type(p) is dict)
            validate_call_event(p,calls[site],display=evaluation.visual_displays.get(site))
            p, display = split_metadata(p, evaluation.program.identity.language_version)
            stored = presentations[site] = {DISPLAY_FIELD: display} if display is not None else {}
            if calls[site].operation in gradient_fill.OPERATIONS:
                require('gradients' in p and type(p['gradients']) is list)
                require(len(p['gradients']) == (count if state['mode']=='memory' else 0))
                meta=gradient_fill.descriptor({k:v for k,v in p.items() if k!='gradients'},evaluation.program.identity.language_version)
                require(tuple(meta['references'])==layer_graph[site]['references'])
                for sample in p['gradients']:gradient_fill.validate_sample(sample)
                stored.update(meta,references=tuple(meta['references']),gradients=list(p['gradients']))
                continue
            if calls[site].operation in visual_ohlc.OPERATIONS:
                require('bar' not in p and 'bars' in p and type(p['bars']) is list)
                require(len(p['bars']) == (count if state['mode']=='memory' else 0))
                meta={k:v for k,v in p.items() if k!='bars'}
                visual_ohlc.validate_event({**meta, 'bar':None},
                    calls[site].operation,evaluation.program.identity.language_version)
                for bar in p['bars']:visual_ohlc.validate_sample(bar,p['kind'])
                stored.update(meta,bars=list(p['bars']))
                continue
            if calls[site].operation in SIGNAL_OUTPUTS:
                require({'colors','textcolors'}<=p.keys())
                for key in ('colors','textcolors'):require(type(p[key]) is list and len(p[key])==(count if state['mode']=='memory' else 0) and all(valid(c) for c in p[key]))
                meta={k:v for k,v in p.items() if k not in ('colors','textcolors')}
                signal_presentation({'color':None,'textcolor':None,**meta},evaluation.program.identity.language_version)
                require(p['kind']==calls[site].operation.removeprefix('markers.'))
                stored.update(meta,colors=list(p['colors']),textcolors=list(p['textcolors']))
                continue
            layer=layer_graph.get(site)
            require('colors' in p and 'color' not in p and type(p['colors']) is list
                and len(p['colors'])==(count if state['mode']=='memory' else 0) and all(valid(c) for c in p['colors']))
            appearance={'color':None,**{k:v for k,v in p.items() if k!='colors'}}
            if layer is not None:
                layer_presentation(appearance,evaluation.program.identity.language_version)
                require(p['kind']==layer['kind'] and tuple(p['references'])==layer['references'])
            else:validate_presentation(appearance,evaluation.program.identity.language_version)
            stored.update(p,colors=list(p['colors']))
            if layer is not None:stored['references']=tuple(p['references'])
    if heap is not None:root_heap(heap,persistent,histories)
    # Assign only after the entire closed state record has been checked.
    evaluation.budget.close()
    if evaluation.heap:evaluation.heap.close()
    evaluation.count=count;evaluation.context_id=state["context_id"]
    evaluation.first_time=first;evaluation.last_time=last;evaluation.persistent=persistent
    evaluation.states=kernels;evaluation.history.buffers=histories;evaluation.budget=budget
    evaluation.time_offsets = time_offsets
    evaluation.heap=heap
    evaluation.times=state["times"];evaluation.outputs=outputs;evaluation.at_boundary=True
    evaluation.presentations=presentations
    for kind, store in drawing_stores.items():
        setattr(evaluation, kind, store)
