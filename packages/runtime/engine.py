"""Admit typed IR once, then evaluate frames supplied by execution."""

from __future__ import annotations
from packages.contracts.optional_symbols import has_symbol_option
from packages.contracts.trading import STRATEGY_DECLARATIONS

import hashlib
import json
import math
from dataclasses import asdict

from packages.contracts import (
    BarFrame, CallIR, ConvertIR, Diagnostic, HISTORICAL_PROFILE_ID, IndicatorDeclaration,
    LITERAL_PROFILE_ID, LiteralIR, OpenPineError, PlotOutput, ProgramIR, ReferenceIR,
    RunResult, UnaryIR, ValueType, BinaryIR, ConditionalIR, IfIR, LoadIR, NAIR, StoreIR, HistoryIR,
    BlockIR, EvaluateIR, UserCallIR,
)
from packages.contracts import InputIR
from packages.contracts import TupleIR,TupleType,UnpackIR,ForIR,WhileIR,LoopControlIR,ArrayIR,ForInIR
from packages.contracts.arrays import ARRAY_BASES, array_element, uses_arrays,is_array
from packages.contracts.momentum import DEVIATIONS
from packages.contracts.window_statistics import OPERATIONS as STATISTICS_OPERATIONS
from packages.contracts.pivots import OPERATIONS as PIVOT_OPERATIONS
from packages.contracts.correlation import OPERATIONS as CORRELATION_OPERATIONS
from packages.contracts.weighted_indicators import ALMA
from packages.contracts.pivot_levels import LEVELS as PIVOT_LEVELS
from packages.runtime.arrays import ArrayHeap, ArrayRef, DrawingSnapshot, ObjectRef, RecordObject
from packages.contracts.objects import is_object,uses_objects,is_reference
from packages.contracts.footprint import SIGNATURES as FOOTPRINT_CALLS
from packages.contracts.boxes import IR_SCHEMA as BOX_IR, uses_boxes
from packages.contracts.tables import IR_SCHEMA as TABLE_IR, uses_tables
from packages.contracts.linefills import IR_SCHEMA as LINEFILL_IR, uses_linefills
from packages.contracts.drawing_xloc import IR_SCHEMA as XLOC_IR
from packages.contracts.chart_points import IR_SCHEMA as POINT_IR, LAYOUT as POINT_LAYOUT, OPERATIONS as POINT_OPERATIONS, uses_points
from packages.contracts.polylines import IR_SCHEMA as POLYLINE_IR, OPERATIONS as POLYLINE_OPERATIONS
from packages.contracts.drawings import BASES as DRAWING_BASES, EFFECTS as DRAWING_EFFECTS, JOURNALED_KINDS, PLURALS, valid_id
from packages.contracts.drawing_objects import ALL_KINDS, is_drawing_array
from packages.contracts.drawing_properties import LABEL_TEXT as LABEL_TEXT_GETTER
from packages.contracts.labels import IR_SCHEMA as LABEL_IR, uses_labels
from packages.contracts.lines import IR_SCHEMA as LINE_IR, uses_lines
from packages.contracts.box_borders import POINT_CONSTRUCTOR as STYLED_POINT_BOX
from packages.contracts.box_text import POINT_CONSTRUCTOR as TEXT_POINT_BOX
from packages.contracts.label_styles import POINT_CONSTRUCTOR as STYLED_POINT_LABEL
from packages.contracts.label_text import POINT_CONSTRUCTOR as TEXT_POINT_LABEL, TEXT_FORMAT, valid_format
from packages.contracts.label_yloc import POINT_CONSTRUCTOR as VERTICAL_POINT_LABEL
from packages.contracts.line_styles import POINT_CONSTRUCTORS as STYLED_POINT_LINES
from packages.runtime.boxes import Boxes
from packages.runtime.tables import Tables
from packages.runtime.linefills import FilledLines
from packages.runtime.lines import Lines
from packages.runtime.labels import Labels
from packages.runtime.polylines import Polylines
from packages.contracts import ObjectIR
from packages.contracts.maps import is_map,parts as map_parts,uses_maps
from packages.contracts.model import MapIR,MatrixIR
from packages.contracts.object_graphs import uses_object_graphs
from packages.contracts.matrices import is_matrix,element as matrix_element,uses_matrices
from .matrices import MatrixRef
from packages.runtime.maps import MapRef
from packages.contracts import EnumIR
from packages.contracts.enums import is_enum,valid_value as enum_value_matches
from packages.contracts.loops import uses_loops
from packages.runtime.loops import WorkBudget, LoopTransfer, evaluate_loop
from packages.contracts.inputs import admitted_settings,configured_result
from packages.runtime.admission import admit_program
from packages.runtime.operations import KERNELS, PlotEvent
from packages.contracts.bands import output_type as plot_output_type
from packages.contracts.markers import ARROW, KINDS as SIGNAL_KINDS, WINDOW, has_source_samples
from packages.contracts.visual_display import (DESTINATION_TOKENS, DESTINATION_TYPE, DISPLAY_TYPE, FIELD as DISPLAY_FIELD,
                                              VALUES as DISPLAY_VALUES, base_overload_id, combine, valid_destinations)
from packages.runtime.visual_display import resolve_program as resolve_displays
from packages.contracts.number_format import core_arguments as format_core_arguments, core_id as format_core_id
from packages.contracts.strategy_queries import OPERATIONS as STRATEGY_QUERIES
from packages.contracts.script_operations import HISTORY_RESERVE,LOG_OPERATIONS,RANDOM,RUNTIME_ERROR
from packages.contracts.fill_alerts import DISABLE, fields as fill_alert_fields
from packages.runtime.number_format import formatting as resolve_number_format
from packages.contracts import chart_scale
from packages.runtime.chart_scale import resolve as resolve_chart_scale
from packages.runtime.visual_order import declare as ordered_declaration, resolve as resolve_visual_order
from packages.runtime.drawing_limits import resolve as resolve_drawing_limits
from packages.runtime.series import KernelError
from packages.runtime.state import KernelContext
from packages.runtime.history import HistoryStore, StorageBudget


CHARGED_WINDOWS = DEVIATIONS | STATISTICS_OPERATIONS | PIVOT_OPERATIONS | CORRELATION_OPERATIONS | {ALMA}


def program_hash(program: ProgramIR) -> str:
    raw = json.dumps(asdict(program), ensure_ascii=False, sort_keys=True,
                     separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def fail(code: str, message: str, node=None, category="ARTIFACT_INCOMPATIBLE"):
    raise OpenPineError(Diagnostic(category, code, message, getattr(node, "span", None)))


def value_matches(value, value_type: ValueType, version=6, *, missing_string=False) -> bool:
    if isinstance(value_type,TupleType):
        return type(value) is tuple and len(value)==len(value_type.elements) and all(value_matches(v,t,version,missing_string=missing_string) for v,t in zip(value,value_type.elements,strict=True))
    if value_type.qualifier not in ("const", "input", "simple", "series"):
        return False
    if value_type.base in ('plot_id','hline_id'):
        from packages.contracts.bands import handle
        return handle(value,value_type.base)
    if value_type.base in DRAWING_BASES:
        return version >= 4 and value_type.qualifier == 'series' and (value is None or valid_id(value))
    if value_type.base=='hline_style':
        from packages.contracts.bands import style
        return style(value)
    if value_type.base == TEXT_FORMAT:
        return version >= 6 and valid_format(value)
    if value_type.base=='color':
        from packages.contracts.colors import valid
        return valid(value)
    if value_type.base=='plot_style':
        from packages.contracts.colors import plot_style
        return plot_style(value)
    if value_type.base=='plot_line_style':
        from packages.contracts.colors import plot_line_style
        return plot_line_style(value)
    if value_type.base == DISPLAY_TYPE:
        return value in DISPLAY_VALUES
    if value_type.base == DESTINATION_TYPE:
        return value in (*DISPLAY_VALUES, *DESTINATION_TOKENS) or valid_destinations(value)
    if value_type.base == chart_scale.TYPE:
        return type(value) is str and value in chart_scale.SCALES
    expected = {"int": int, "float": float, "bool": bool, "string": str}.get(value_type.base)
    if expected is not None:
        if value is None:return value_type.base in ("int","float") or (missing_string and value_type.base=="string") or (value_type.base=="bool" and version<6)
        return type(value) is expected and (type(value) is not float or math.isfinite(value)) and (type(value) is not int or -(2**63)<=value<2**63) and (type(value) is not str or len(value)<=65536)
    if is_enum(value_type.base):return enum_value_matches(value,value_type.base)
    if value_type.base=='sort_order':
        from packages.contracts.array_order import valid_order
        return version>=5 and (value is None or valid_order(value))
    if value is None:
        return is_reference(value_type.base) or value_type.base in ("int", "float") or (missing_string and value_type.base == 'string') or (value_type.base == "bool" and version < 6)
    if is_matrix(value_type.base):return type(value) is MatrixRef and value.element==matrix_element(value_type.base)
    if is_map(value_type.base):return type(value) is MapRef and (value.key_type,value.element)==map_parts(value_type.base)
    if is_object(value_type.base):return type(value) is ObjectRef and value.type_id==value_type.base
    if is_array(value_type.base):
        representation = DrawingSnapshot if is_drawing_array(value_type.base) else ArrayRef
        return type(value) is representation and value.element == array_element(value_type.base)
    return False


class Runtime:
    def __init__(self, identity, contracts, references=(), *, history_account=None):
        self.identity = identity
        self.contracts = {contract.overload_id: contract for contract in contracts}
        self.references = {contract.symbol_id: contract for contract in references}
        self.history_account=history_account
        self.observer=None

    def admit(self, program: ProgramIR) -> None:
        admit_program(self, program, fail, lambda v, t: value_matches(v, t, self.identity.language_version))

    def run(self, program: ProgramIR,*,settings=None) -> RunResult:
        if program.identity.implementation_profile_id != LITERAL_PROFILE_ID:
            fail("BARS_REQUIRED", "Historical execution requires confirmed bar frames.", category="INPUT_UNAVAILABLE")
        evaluation = self.prepare(program,settings=settings)
        evaluation.step()
        return configured_result(evaluation.finish(),evaluation.input_settings)

    def prepare(self, program: ProgramIR, *, output_sink=None,settings=None):
        # Validate the entire program before evaluating any effectful operation.
        self.admit(program)
        result=Evaluation(program, output_sink=output_sink,settings=admitted_settings(program,settings),history_account=self.history_account)
        result.observe(self.observer)
        return result

    def prepare_expression(self,program,sink,*,settings=None):
        admit_program(self,program,fail,lambda v,t:value_matches(v,t,self.identity.language_version),expression=True)
        result=Evaluation(program,output_sink=sink,settings=admitted_settings(program,settings),history_account=self.history_account)
        result.expression_sink=sink
        result.observe(self.observer)
        return result


class Evaluation:
    """Private state of a single run; no state survives a new prepare()."""

    def __init__(self, program, *, output_sink=None,settings=None,history_account=None):
        self.program = program
        self.observer = None
        self.observation_branch = 0
        self.is_preview = False
        self.evaluate = self._evaluate
        self.storage_owner='primary'
        self.input_settings=admitted_settings(program,settings)
        self.random_seeds={}
        if self.input_settings and 'random_seed' in self.input_settings:
            from .script_operations import launch_streams
            self.random_seeds=launch_streams(program,self.input_settings['random_seed'])
        self.visual_displays = resolve_displays(program, self.input_settings)
        self.states = {}
        self.outputs = {}
        self.frame = None
        self.corporate = None
        self.environment = None
        self.environment_phase = "historical"
        self.alert_intents = []
        self.pine_log_count = 0
        self.disabled_fill_alert_sites = set()
        self.times = []
        self.output_sink = output_sink
        self.expression_sink = None
        self.first_time = None
        self.last_time = None
        self.previous_time = None
        self.confirmed_synthetic_frames = False
        self.context_id = None
        self.count = 0
        self.calculation_start = 0
        self.closed = False
        self.at_boundary = True
        self.pending_outputs = []
        schema = program.schema_version
        self.labels = self.lines = self.boxes = self.polylines = None
        self.tables = Tables() if schema == TABLE_IR or schema in (LINEFILL_IR, XLOC_IR, POINT_IR, POLYLINE_IR) and uses_tables(program) else None
        self.request_values = {}
        self.strategy_values = {}
        self.trade_reader = None
        self.strategy_query = None
        self.strategy_fx = None
        self.order_intents = []
        self.order_comments = {}
        self.immediate_closes = set()
        self.close_samples = {}
        self.sampled_sites = set()
        if program.statements[0].operation in STRATEGY_DECLARATIONS:
            from packages.contracts.fill_alerts import CLOSE_OPERATIONS, MESSAGE, MessageBindings, argument, sampled
            from packages.contracts.context_ir import ir_nodes as message_nodes
            bindings = MessageBindings(program)
            for order in message_nodes(program.statements):
                if isinstance(order,CallIR) and order.operation in CLOSE_OPERATIONS and MESSAGE in fill_alert_fields(order):
                    if sampled(bindings.resolve(argument(order,MESSAGE),close=True)):
                        self.sampled_sites.add(order.call_site_id)
        self.persistent = {}
        self.values = {}
        from packages.contracts.array_slice import uses_slice
        object_types = getattr(program, 'object_types', ())
        from packages.contracts.footprint import layouts as footprint_layouts, uses_footprint
        footprint = uses_footprint(program)
        if footprint:
            object_types = (*object_types,*footprint_layouts())
        if schema == POINT_IR or schema == POLYLINE_IR and uses_points(program):
            object_types = (*object_types, POINT_LAYOUT)
        self.heap = ArrayHeap(program.identity.language_version,history_account,object_types,allow_views=uses_slice(program),allow_maps=uses_maps(program),allow_matrices=uses_matrices(program),allow_graphs=footprint or uses_object_graphs(program)) if uses_arrays(program) or uses_objects(program) else None
        self.cancelled = None
        self.first_only_loop = None
        self.budget = StorageBudget(account=history_account)
        from packages.contracts.history_storage import plan
        self.history_plan=plan(program,self.input_settings)
        self.history_pinned=bool(self.history_plan['calls'] or self.history_plan['histories'])
        self.history_capacities={r['call_site_id']:r['retention'] for r in self.history_plan['calls']}
        from packages.contracts.scalar_functions import ScalarBudget
        self.scalar_budget=ScalarBudget()
        from packages.contracts.context_ir import ir_nodes
        from packages.contracts.product_results import uses_product_results
        self.product_mode=uses_product_results(program)
        self.presentations={}
        operations = {getattr(n, 'operation', '') for n in ir_nodes(program.statements)}
        from packages.contracts.trading_sessions import OFFSET_OPERATIONS
        self.time_offsets = {} if operations.intersection(OFFSET_OPERATIONS.values()) else None
        self.work = (WorkBudget(program.identity.language_version)
                     if operations & CHARGED_WINDOWS or uses_loops(program) or uses_arrays(program) or uses_objects(program)
                     else None)
        self.scalar_mode = any(op.startswith('scalar.') for op in operations)
        self.request_text = 'context.request' in operations and any(
            getattr(n,'operation',None)=='context.request' and
            any(t.base=='string' for t in getattr(n.value_type,'elements',(n.value_type,)))
            for n in ir_nodes(program.statements))
        self.drawing_text = LABEL_TEXT_GETTER in operations
        from packages.contracts.numeric_functions import NEW_OPERATIONS
        self.numeric_mode=any(getattr(n,"operation",None) in NEW_OPERATIONS or getattr(n,"overload_id","").endswith(".numeric.scalar.function.primary.prepared") for n in ir_nodes(program.statements))
        self.history = HistoryStore(program, self.budget, self.heap,self.history_plan)
        self.declaration = self.evaluate(program.statements[0])
        try:
            number_format = resolve_number_format(program, self.input_settings)
        except ValueError as error:
            fail('NUMBER_FORMAT_INPUT', str(error), program.statements[0], 'INPUT_UNAVAILABLE')
        header = program.statements[0]
        scale = None
        if chart_scale.present(header.overload_id):
            scale = resolve_chart_scale(header)
            try:
                chart_scale.validate(scale, self.declaration.overlay)
            except ValueError as error:
                fail('CHART_SCALE_OVERLAY', str(error), header, 'LANGUAGE_INVALID')
        if number_format is not None or scale is not None:
            from packages.contracts.model import (FormattedIndicatorDeclaration, ScaledIndicatorDeclaration,
                                                  ScaledFormattedIndicatorDeclaration)
            from packages.contracts.trading import (FormattedStrategyDeclaration, StrategyDeclaration,
                                                    ScaledStrategyDeclaration, ScaledFormattedStrategyDeclaration)
            options = tuple(value for value in (number_format, scale) if value is not None)
            if isinstance(self.declaration, StrategyDeclaration):
                kind = (ScaledFormattedStrategyDeclaration if len(options) == 2 else
                        FormattedStrategyDeclaration if number_format is not None else ScaledStrategyDeclaration)
                self.declaration = kind(self.declaration.title, self.declaration.overlay, *options, shorttitle=self.declaration.shorttitle)
            else:
                kind = (ScaledFormattedIndicatorDeclaration if len(options) == 2 else
                        FormattedIndicatorDeclaration if number_format is not None else ScaledIndicatorDeclaration)
                self.declaration = kind(self.declaration.title, self.declaration.shorttitle, self.declaration.overlay, *options)
        if program.identity.implementation_profile_id == HISTORICAL_PROFILE_ID:
            try:
                order = resolve_visual_order(header, program.identity.language_version, self.evaluate)
            except ValueError as error:
                fail('VISUAL_ORDER_VALUE', str(error), header, 'LANGUAGE_INVALID')
            if order is not None:
                self.declaration = ordered_declaration(self.declaration, order)
        try:
            capacities = resolve_drawing_limits(header, self.evaluate)
        except ValueError as error:
            fail('DRAWING_LIMIT_VALUE', str(error), header, 'LANGUAGE_INVALID')
        if schema == POLYLINE_IR:
            self.polylines = Polylines(capacity=capacities['polylines'])
        if schema == BOX_IR or schema in (TABLE_IR, LINEFILL_IR, XLOC_IR, POINT_IR, POLYLINE_IR) and uses_boxes(program):
            self.boxes = Boxes(capacity=capacities['boxes'])
        if schema == LINEFILL_IR or schema in (XLOC_IR, POINT_IR, POLYLINE_IR) and uses_linefills(program):
            self.lines = FilledLines(capacity=capacities['lines'])
        elif schema == LINE_IR or schema in (BOX_IR, TABLE_IR, XLOC_IR, POINT_IR, POLYLINE_IR) and uses_lines(program):
            self.lines = Lines(capacity=capacities['lines'])
        if schema == LABEL_IR or schema in (LINE_IR, BOX_IR, TABLE_IR, LINEFILL_IR, XLOC_IR, POINT_IR, POLYLINE_IR) and uses_labels(program):
            self.labels = Labels(capacity=capacities['labels'])

    def observe(self,observer):
        self.observer=observer
        self.evaluate=type(self).evaluate.__get__(self) if observer is not None else self._evaluate

    def matches_request(self, value, value_type):
        from .request_results import matches
        return matches(self,value,value_type)

    def matches(self, value, value_type):
        if isinstance(value_type,TupleType):
            return type(value) is tuple and len(value)==len(value_type.elements) and all(self.matches(v,t) for v,t in zip(value,value_type.elements,strict=True))
        valid = value_matches(value, value_type, self.program.identity.language_version,
                              missing_string=self.heap is not None or self.scalar_mode or self.product_mode or self.drawing_text or self.request_text)
        if valid and type(value) is ArrayRef:
            from .arrays import ArrayObject
            from .array_slice import SliceObject
            obj=self.heap.objects.get(value.object_id) if self.heap is not None else None
            return (type(obj) is ArrayObject or type(obj) is SliceObject and self.heap.allow_views) and obj.element==value.element
        if valid and type(value) is MatrixRef:
            from .matrices import MatrixObject
            obj=self.heap.objects.get(value.object_id) if self.heap is not None else None
            return type(obj) is MatrixObject and obj.element==value.element
        if valid and type(value) is MapRef:
            from .maps import MapObject
            obj=self.heap.objects.get(value.object_id) if self.heap is not None else None
            return type(obj) is MapObject and (obj.key_type,obj.element)==(value.key_type,value.element)
        if valid and type(value) is ObjectRef:
            return self.heap is not None and type(self.heap.objects.get(value.object_id)) is RecordObject and self.heap.objects[value.object_id].element==value.type_id
        return valid

    def execute(self, node):
        if self.work:self.work.charge(node, self.cancelled)
        if isinstance(node, LoopControlIR):
            raise LoopTransfer(node.action, node.loop_id)
        elif isinstance(node, EvaluateIR):
            value=self.evaluate(node.expression)
            if self.expression_sink is not None and node is self.program.statements[-1]:
                from .request_results import freeze
                self.expression_sink.last=freeze(self,node.expression,value)
        elif isinstance(node,UnpackIR):
            values=self.evaluate(node.expression)
            if not self.matches(values,node.expression.value_type):fail('UNPACK_VALUE','Tuple result differs from its type.',node)
            for binding,value in zip(node.bindings,values,strict=True):
                if binding is not None:self.values[binding.binding_id]=value
        elif isinstance(node, StoreIR):
            key = node.binding.binding_id
            if node.declaration and node.binding.mode in ('var','varip') and key in self.persistent:
                self.values[key] = self.persistent[key]
                if self.observer:self.observer.record(self,'store_reuse',node,value=self.values[key],binding_id=key)
                return
            previous_loop = self.first_only_loop
            direct = node.expression
            while isinstance(direct, ConvertIR):direct = direct.operand
            self.first_only_loop = direct.loop_id if node.declaration and node.binding.mode in ('var','varip') and isinstance(direct, (ForIR, WhileIR, ForInIR)) else previous_loop
            try:value = self.evaluate(node.expression)
            finally:self.first_only_loop = previous_loop
            if not self.matches(value, node.binding.value_type):
                fail("STORE_VALUE", "Stored value does not match its variable type.", node)
            self.values[key] = value
            if node.binding.mode in ('var','varip'):
                self.persistent[key] = value
            if self.observer:self.observer.record(self,'store',node,value=value,binding_id=key)
        elif isinstance(node, IfIR):
            condition = self.evaluate(node.condition)
            if self.observer:self.observer.record(self,'branch',node,value=bool(condition))
            chosen = node.body if condition else node.otherwise
            for statement in chosen:
                self.execute(statement)
        else:
            self.evaluate(node)

    def binary(self, node):
        left = self.evaluate(node.left)
        operator = node.operator
        if self.program.language_policy.logical_evaluation == "lazy":
            if operator == "and" and left is False:
                return False
            if operator == "or" and left is True:
                return True
        right = self.evaluate(node.right)
        if node.value_type.base == DESTINATION_TYPE:
            return combine(operator,left,right)
        if self.scalar_mode and operator=='+' and type(left) is str and type(right) is str:
            from packages.contracts.scalar_functions import concat,ScalarError
            from packages.contracts.script_strings import length_limit
            try:return concat(left,right,self.scalar_budget,limit=length_limit(self.program.identity.language_version))
            except ScalarError as error:raise KernelError('SCALAR_LIMIT',str(error),'rule.scalar') from error
        from packages.contracts.scalar_ops import binary
        return binary(operator,left,right,node.value_type.base,self.program.language_policy)

    def evaluate(self, node):
        if self.observer:
            from packages.runtime.observation import evaluated
            return evaluated(self,node)
        return self._evaluate(node)

    def _evaluate(self, node):
        if self.work:self.work.charge(node, self.cancelled)
        if isinstance(node,EnumIR):
            from .enums import evaluate
            return evaluate(self,node)
        if isinstance(node,ObjectIR):
            from .objects import evaluate
            value=evaluate(self,node)
            if node.value_type.base!='void' and not self.matches(value,node.value_type):fail('UDT_VALUE','Object operation result differs from its declared type/range.',node,'RUNTIME_ERROR')
            return value
        if isinstance(node,MatrixIR):
            from .matrices import evaluate
            try:value=evaluate(self,node)
            except KernelError as error:
                raise OpenPineError(Diagnostic('RUNTIME_ERROR',error.code,str(error),node.span,error.rule_id,self.program.identity.language_version)) from error
            if node.value_type.base!='void' and not self.matches(value,node.value_type):fail('MATRIX_VALUE','Matrix result differs from its type.',node,'RUNTIME_ERROR')
            return value
        if isinstance(node,MapIR):
            from .maps import evaluate
            try:value=evaluate(self,node)
            except KernelError as error:
                raise OpenPineError(Diagnostic('RUNTIME_ERROR',error.code,str(error),node.span,error.rule_id,self.program.identity.language_version)) from error
            if node.value_type.base!='void' and not self.matches(value,node.value_type):fail('MAP_VALUE','Map operation result differs from its type.',node,'RUNTIME_ERROR')
            return value
        if isinstance(node, ArrayIR):
            try:value = self.heap.evaluate(self, node)
            except KernelError as error:
                raise OpenPineError(Diagnostic('RUNTIME_ERROR',error.code,str(error),node.span,error.rule_id,self.program.identity.language_version)) from error
            if node.value_type.base != 'void' and not self.matches(value, node.value_type):
                fail('ARRAY_VALUE', 'Array operation result exceeds its declared type/range.', node, 'RUNTIME_ERROR')
            return value
        if isinstance(node, (ForIR, WhileIR, ForInIR)):
            return evaluate_loop(self, node)
        if isinstance(node,InputIR):
            selected=self.input_settings['values'][node.definition.input_id]
            if node.definition.input_type == 'source':
                from packages.contracts.inputs import source_value
                if selected.startswith('@plot:'):
                    observations = getattr(self,'linked_plots',{}).get(selected)
                    if observations is None:
                        fail('INPUT_PLOT','A linked plot requires its pinned chart output.',node,'INPUT_UNAVAILABLE')
                    value = observations[self.frame.bar_index + self.calculation_start]
                    return float(value) if value is not None else None
                return source_value(self.frame, selected)
            return selected
        if isinstance(node, CallIR) and node.operation.startswith('alerts.'):
            from .alerts import evaluate
            evaluate(self, node)
            return None
        if isinstance(node,CallIR) and node.operation in STRATEGY_QUERIES:
            if self.strategy_query is None:fail('BROKER_REQUIRED','Strategy query requires the primary strategy.',node,'INPUT_UNAVAILABLE')
            value=self.evaluate(node.arguments[0].expression)
            try:return self.strategy_query(node.operation,value,self.frame.time)
            except ValueError as error:fail('STRATEGY_QUERY',str(error),node,'RUNTIME_ERROR')
        if isinstance(node,CallIR) and node.operation=='trade.read':
            if self.trade_reader is None:fail('BROKER_REQUIRED','Trade reader requires the primary historical strategy.',node,'INPUT_UNAVAILABLE')
            try:
                group,field=node.overload_id.split('.')[-2:]
                value = self.trade_reader(group,field,self.evaluate(node.arguments[0].expression))
                if self.calculation_start and value is not None and field in ('entry_bar_index', 'exit_bar_index'):
                    value -= self.calculation_start
                return value
            except ValueError as error:fail('TRADE_READ_BUDGET',str(error),node,'RUNTIME_ERROR')
        if isinstance(node,CallIR) and node.operation.startswith('simulation.'):
            from packages.contracts.risk import OPERATIONS as RISK_OPERATIONS
            if node.operation in RISK_OPERATIONS:
                return None  # resolved once against launch settings by TradingExecution
            from packages.contracts.trading import OrderIntent,StrategyDeclaration,decimal_text
            alert_fields = fill_alert_fields(node)
            from packages.contracts.trade_identity import comment_fields
            names = comment_fields(node)
            comments = {}
            arguments=[None]*(len(format_core_arguments(node))-len(alert_fields)-len(names))
            disabled_position = len(node.arguments)-len(alert_fields)+alert_fields.index(DISABLE) if DISABLE in alert_fields else None
            for position in node.evaluation_order:
                if position < len(arguments):arguments[position]=self.evaluate(node.arguments[position].expression)
                elif position < len(arguments)+len(names):
                    arg=node.arguments[position]
                    if arg.origin=='source':
                        value=self.evaluate(arg.expression)
                        if value is not None:comments[names[position-len(arguments)]]=value
                elif position == len(node.arguments)-len(alert_fields) and node.call_site_id in self.sampled_sites:
                    # Run inline series kernels exactly once on this calculation pass.
                    self.close_samples[node.call_site_id] = self.evaluate(node.arguments[position].expression)
                elif position == disabled_position and self.evaluate(node.arguments[position].expression):
                    self.disabled_fill_alert_sites.add(node.call_site_id)
            if node.operation in STRATEGY_DECLARATIONS:
                caption = next((self.evaluate(a.expression) for a in node.arguments
                                if a.parameter_id.endswith('.shorttitle')), '') if '+caption' in node.overload_id else ''
                return StrategyDeclaration(arguments[0],arguments[1],shorttitle=caption)
            def order_fail(code,message,category='RUNTIME_ERROR'):
                raise OpenPineError(Diagnostic(category,code,str(message),node.span,language_version=self.program.identity.language_version))
            if not self.strategy_values:order_fail('BROKER_REQUIRED','Strategy broker was not scheduled.','INPUT_UNAVAILABLE')
            immediate=arguments.pop() if '+immediate' in node.overload_id else False
            if self.program.identity.language_version<6 and not arguments[-1]:return None
            if immediate:self.immediate_closes.add(len(self.order_intents))
            if comments:self.order_comments[len(self.order_intents)] = comments
            if len(self.order_intents)>=16:order_fail('ORDER_LIMIT','At most 16 reached commands per calculation are admitted.','PROFILE_UNCOVERED')
            from packages.contracts.order_groups import GroupEntryIntent,GroupExitIntent,CloseAllIntent
            if node.operation=='simulation.exit_extended':
                from packages.contracts.trailing import TrailingExitIntent,validate_distances
                try:
                    qty=decimal_text(arguments[4]) if arguments[4] is not None else None
                    percent=decimal_text(arguments[5]) if qty is None and arguments[5] is not None else None
                    levels=[decimal_text(arguments[i],positive=i in (2,3,9)) if arguments[i] is not None else None for i in (2,3,7,8,9,10,11)]
                    intent=TrailingExitIntent(node.call_site_id,'exit',arguments[1],arguments[0],levels[0],levels[1],qty,percent,arguments[6],*levels[2:])
                    validate_distances(intent);self.order_intents.append(intent)
                except ValueError as error:order_fail('EXIT_LEVEL',error)
                return None
            if node.operation=='simulation.close_all':
                self.order_intents.append(CloseAllIntent(node.call_site_id));return None
            if node.operation in ('simulation.order','simulation.entry_group','simulation.exit_group'):
                try:
                    if node.operation=='simulation.exit_group':
                        qty=decimal_text(arguments[4]) if arguments[4] is not None else None
                        percent=decimal_text(arguments[5]) if qty is None and arguments[5] is not None else None
                        intent=GroupExitIntent(node.call_site_id,'exit',arguments[1],arguments[0],
                            decimal_text(arguments[2],positive=True) if arguments[2] is not None else None,
                            decimal_text(arguments[3],positive=True) if arguments[3] is not None else None,qty,percent,arguments[6])
                    else:
                        direction=(1 if arguments[1] else -1) if self.program.identity.language_version<5 else (1 if arguments[1]=='long' else -1)
                        intent=GroupEntryIntent(node.call_site_id,'order' if node.operation=='simulation.order' else 'entry',arguments[0],direction,
                            decimal_text(arguments[2],positive=True) if arguments[2] is not None else None,
                            decimal_text(arguments[3],positive=True) if arguments[3] is not None else None,
                            decimal_text(arguments[4],positive=True) if arguments[4] is not None else None,arguments[5],arguments[6])
                    self.order_intents.append(intent)
                except ValueError as error:order_fail('ORDER_LEVEL',error)
                return None
            from packages.contracts.pending_entries import OPERATION as PENDING_OPERATION,EntryIntent
            if node.operation==PENDING_OPERATION:
                try:
                    direction=(1 if arguments[1] else -1) if self.program.identity.language_version<5 else (1 if arguments[1]=='long' else -1)
                    self.order_intents.append(EntryIntent(node.call_site_id,'entry',arguments[0],direction,
                        decimal_text(arguments[2],positive=True) if arguments[2] is not None else None,
                        decimal_text(arguments[3],positive=True) if arguments[3] is not None else None,
                        decimal_text(arguments[4],positive=True) if arguments[4] is not None else None))
                except ValueError as error:
                    raise OpenPineError(Diagnostic('RUNTIME_ERROR','ORDER_LEVEL',str(error),node.span,
                        language_version=self.program.identity.language_version)) from error
                return None
            from packages.contracts.partial_exits import OPERATIONS as PARTIAL_OPERATIONS,PartialCloseIntent,PartialProtectionIntent
            if node.operation in PARTIAL_OPERATIONS:
                try:
                    closing=node.operation=='simulation.close_partial';q=1 if closing else 4
                    quantity=decimal_text(arguments[q]) if arguments[q] is not None else None
                    percent=decimal_text(arguments[q+1]) if quantity is None and arguments[q+1] is not None else None
                    if closing:intent=PartialCloseIntent(node.call_site_id,'close',arguments[0],0,quantity,percent)
                    else:intent=PartialProtectionIntent(node.call_site_id,'exit',arguments[1],arguments[0],
                        decimal_text(arguments[2],positive=True) if arguments[2] is not None else None,
                        decimal_text(arguments[3],positive=True) if arguments[3] is not None else None,quantity,percent)
                    self.order_intents.append(intent)
                except ValueError as error:order_fail('ORDER_QUANTITY',error)
                return None
            from packages.contracts.protection import OPERATIONS,ProtectionIntent
            if node.operation in OPERATIONS:
                try:
                    if node.operation=='simulation.exit':
                        intent=ProtectionIntent(node.call_site_id,'exit',arguments[1],arguments[0],
                            decimal_text(arguments[2],positive=True) if arguments[2] is not None else None,
                            decimal_text(arguments[3],positive=True) if arguments[3] is not None else None)
                    else:intent=ProtectionIntent(node.call_site_id,node.operation.removeprefix('simulation.'),'',arguments[0] if node.operation=='simulation.cancel' else '')
                    self.order_intents.append(intent)
                except ValueError as error:order_fail('ORDER_LEVEL',error)
                return None
            entry=node.operation=='simulation.entry'
            try:
                direction=((1 if arguments[1] else -1) if self.program.identity.language_version<5 else (1 if arguments[1]=='long' else -1)) if entry else 0
                quantity=decimal_text(arguments[2],positive=True) if entry and arguments[2] is not None else None
                self.order_intents.append(OrderIntent(node.call_site_id,'entry' if entry else 'close',arguments[0],direction if entry else 0,quantity))
            except ValueError as error:order_fail('ORDER_QUANTITY',error)
            return None
        if isinstance(node,CallIR) and node.operation in ("context.request","context.lower_tf"):
            site = node.call_site_id
            if node.overload_id.endswith('.dynamic'):
                from packages.contracts.dynamic_requests import route_site
                from packages.contracts.calendar import PINE_CALENDAR_ALIASES
                symbol, timeframe = (self.evaluate(a.expression) for a in node.arguments[:2])
                if self.environment is not None:
                    symbol = symbol or self.environment.symbol
                    timeframe = timeframe or self.environment.timeframe
                timeframe = PINE_CALENDAR_ALIASES.get(timeframe, timeframe)
                site = route_site(site, symbol, timeframe)
            if site not in self.request_values:
                fail("CONTEXT_INPUT_REQUIRED","Request context was not scheduled.",node,"INPUT_UNAVAILABLE")
            value=self.request_values[site]
            if node.operation=='context.lower_tf':
                if site in self.lower_arrays:return self.lower_arrays[site]
                from packages.contracts.lower_tf import ClosedWindow
                if type(value) is not ClosedWindow:
                    from packages.contracts.context_ir import missing_request
                    if (has_symbol_option(node) and node.arguments[3].expression.value is True
                            and value == missing_request(node.value_type,self.program.identity.language_version)):
                        return value
                    fail('REQUEST_VALUE','Missing closed lower window.',node)
                from packages.contracts.request_results import graph
                result_type = node.arguments[2].expression.value_type
                if graph(result_type):
                    from .request_results import transfer
                    rows = [transfer(self,item,result_type,node) for item in value.snapshot()]
                    value=ClosedWindow(rows,len(rows))
                value=value.arrays(node.value_type)
                def materialize(items,typ):
                    if isinstance(typ,TupleType):
                        if type(items) not in (tuple,list) or len(items)!=len(typ.elements):fail('REQUEST_VALUE','Invalid lower tuple.',node)
                        return tuple(materialize(v,t) for v,t in zip(items,typ.elements,strict=True))
                    element=typ.base.removeprefix('array.')
                    if type(items) not in (tuple,list) or not all(self.matches(v,ValueType(element,'series')) for v in items):
                        fail('REQUEST_VALUE','Invalid lower array elements.',node)
                    self.heap.capacity(len(self.heap.objects)+1,self.heap.cells+len(items),len(items),self.heap.bytes,node)
                    self.heap.charge(len(items),self,node)
                    from .arrays import string_bytes
                    return self.heap.create(element,list(items),sum(map(string_bytes,items)),self,node)
                value=materialize(value,node.value_type);self.lower_arrays[site]=value
            elif type(value) is dict:
                if site in self.lower_arrays:return self.lower_arrays[site]
                from .request_results import transfer
                value=transfer(self,value,node.value_type,node)
                self.lower_arrays[site]=value
            if not self.matches(value,node.value_type):fail("REQUEST_VALUE","Invalid requested value.",node)
            return value
        if isinstance(node, (BlockIR, UserCallIR)):
            if isinstance(node, UserCallIR):
                arguments = [None] * len(node.arguments)
                for index in node.evaluation_order:
                    arguments[index] = self.evaluate(node.arguments[index].expression)
                for parameter, value in zip(node.parameters, arguments, strict=True):
                    if not self.matches(value, parameter.value_type):
                        fail("FUNCTION_PARAMETER_VALUE", "Function argument has an incompatible value.", node)
                    self.values[parameter.binding_id] = value
            for statement in node.statements:
                self.execute(statement)
            return self.evaluate(node.result)
        if isinstance(node, LiteralIR):
            return node.value
        if isinstance(node,TupleIR):
            return tuple(self.evaluate(child) for child in node.elements)
        if isinstance(node, NAIR):
            return None
        if isinstance(node, LoadIR):
            if node.binding_id not in self.values:
                fail("VARIABLE_UNINITIALIZED", "Variable was not initialized on this execution path.", node)
            return self.values[node.binding_id]
        if isinstance(node, ReferenceIR):
            if node.contract.slot.startswith('environment.'):
                from packages.runtime.environment import reference
                try:return reference(self,node)
                except KernelError as error:
                    raise OpenPineError(Diagnostic('RUNTIME_ERROR',error.code,str(error),node.span,error.rule_id,self.program.identity.language_version)) from error
            if node.contract.slot.startswith('strategy.'):
                key=node.contract.slot.removeprefix('strategy.')
                if key not in self.strategy_values:fail('BROKER_REQUIRED','Strategy broker was not scheduled.',node,'INPUT_UNAVAILABLE')
                return self.strategy_values[key]
            if self.frame is None:
                fail("BARS_REQUIRED", "A context reference requires a current bar.", node, "INPUT_UNAVAILABLE")
            kind = ALL_KINDS.get(node.contract.slot)
            if kind is not None:
                live = self.lines.fills if kind == 'linefill' else getattr(self, PLURALS[kind]).live
                self.heap.charge(len(live), self, node)
                return DrawingSnapshot(kind, tuple(live))
            return getattr(self.frame, node.contract.slot)
        if isinstance(node,CallIR) and node.operation==HISTORY_RESERVE:
            return None
        if isinstance(node,CallIR) and node.operation in FOOTPRINT_CALLS:
            from .footprint import evaluate
            return evaluate(self,node)
        if isinstance(node,CallIR) and node.operation == 'strings.collection':
            from .collection_text import snapshot
            args = [None] * len(node.arguments)
            for i in node.evaluation_order:
                args[i] = self.evaluate(node.arguments[i].expression)
            return snapshot(self, node, *args)
        if isinstance(node,CallIR) and node.operation in (*LOG_OPERATIONS,RUNTIME_ERROR):
            from .script_operations import diagnostic
            arguments = [None]*len(node.arguments)
            for i in node.evaluation_order:
                arguments[i]=self.evaluate(node.arguments[i].expression)
            if '.array.' in node.overload_id:
                from .string_format import prepare_arrays
                prepare_arrays(self, node, arguments)
            diagnostic(self,node,arguments)
            return None
        if isinstance(node, HistoryIR):
            current, offset = self.evaluate(node.operand), self.evaluate(node.offset)
            try:
                return self.history.read(node, offset, current, self.program.identity.language_version)
            except KernelError as error:
                raise OpenPineError(Diagnostic("RUNTIME_ERROR", error.code, str(error), node.span,
                    error.rule_id, self.program.identity.language_version)) from error
        if isinstance(node, BinaryIR):
            value = self.binary(node)
        elif isinstance(node, ConditionalIR):
            condition=self.evaluate(node.condition)
            if self.observer:self.observer.record(self,'branch',node,value=bool(condition))
            chosen = node.when_true if condition else node.when_false
            value = self.evaluate(chosen)
        elif isinstance(node, (UnaryIR, ConvertIR)):
            operand = self.evaluate(node.operand)
            if isinstance(node,ConvertIR) and isinstance(node.value_type,TupleType):
                value=tuple(None if v is None else float(v) if t.base=='float' else v for v,t in zip(operand,node.value_type.elements,strict=True))
            elif isinstance(node, ConvertIR) and node.value_type.base == "bool":
                value = False if operand is None else bool(operand)
            elif operand is None:
                value = None
            elif isinstance(node, ConvertIR):
                value = float(operand)
            else:
                value = not operand if node.operator == "not" else -operand if node.operator == "-" else operand
        else:
            arguments = [None] * len(format_core_arguments(node))
            for position in node.evaluation_order:
                if position < len(arguments):
                    arguments[position] = self.evaluate(node.arguments[position].expression)
            if node.operation == RANDOM and node.arguments[2].origin=='default':
                arguments[2]=self.random_seeds[node.call_site_id]
            if node.operation == 'strings.format' and '.array.' in node.overload_id:
                from .string_format import prepare_arrays
                prepare_arrays(self, node, arguments)
            display = self.visual_displays.get(node.call_site_id)
            overload_id = format_core_id(node.overload_id)
            if display is not None:
                arguments.pop()
                overload_id = base_overload_id(node)
            try:
                if node.operation in POINT_OPERATIONS or node.operation in (
                        *STYLED_POINT_LINES, STYLED_POINT_BOX, TEXT_POINT_BOX, STYLED_POINT_LABEL, VERTICAL_POINT_LABEL, TEXT_POINT_LABEL):
                    from .chart_points import evaluate
                    value = evaluate(self, node, tuple(arguments))
                elif node.operation in POLYLINE_OPERATIONS:
                    from .polylines import evaluate
                    value = evaluate(self, node, tuple(arguments))
                else:
                    context = KernelContext(node.call_site_id, self.frame.context_id if self.frame else "literal", self.states,
                                            self.budget, self.program.identity.language_version, node.value_type.base, self.scalar_budget, self.scalar_budget if self.numeric_mode else None,self.history_capacities.get(node.call_site_id,100000),self.labels,self.lines,self.boxes,self.tables,overload_id,
                                            (lambda count: self.work.charge(node, self.cancelled, count))
                                            if node.operation in CHARGED_WINDOWS else None,
                                            (lambda items: self.publish_float_array(node, items))
                                            if node.operation == PIVOT_LEVELS else None,
                                            instrument=self.environment.instrument if self.environment is not None else None,
                                            time_offsets=self.time_offsets, corporate=self.corporate, frame=self.frame,
                                            previous_time=self.previous_time,
                                            market_schedule=getattr(self.environment,'market_schedule',None))
                    self.budget.label=f'{self.storage_owner} / {context.call_site_id} / {context.context_id}'
                    value = KERNELS[node.operation].function(tuple(arguments), context)
            except KernelError as error:
                raise OpenPineError(Diagnostic(error.category, error.code, str(error), node.span,
                                               error.rule_id, self.program.identity.language_version)) from error
            if isinstance(value, IndicatorDeclaration):
                return value
            if node.effects in DRAWING_EFFECTS and node.value_type.base == 'void':
                return None
            if isinstance(value, PlotEvent):
                sample, value_type = value.value, value.output_type or node.arguments[0].expression.value_type
                presentation = value.presentation
                if display is not None:
                    presentation = {**presentation, DISPLAY_FIELD: display}
                    if has_source_samples(node):
                        sample, value_type = arguments[0], plot_output_type(node)
                if self.observer:self.observer.record(self,'output',node,value=sample,title=value.title)
                self.pending_outputs.append((node.call_site_id,value.title,value_type,sample,presentation))
                return value.result_handle
        if not self.matches(value, node.value_type):
            raise OpenPineError(Diagnostic("PROFILE_UNCOVERED", "VALUE_RANGE", "Result exceeds the numeric or string range.", node.span,
                                           language_version=self.program.identity.language_version))
        return value

    def publish_float_array(self, node, items):
        self.heap.charge(len(items), self, node)
        return self.heap.create('float', list(items), 0, self, node)

    def step(self, frame: BarFrame | None = None, *, render_alerts=None):
        self._validate_frame(frame)
        self.at_boundary = False
        try:
            self._step(frame, render_alerts)
            self.at_boundary = True
        except BaseException:
            self.closed = True
            self.pending_outputs.clear()
            raise

    def _validate_frame(self, frame):
        if self.closed:
            fail("EXECUTION_CLOSED", "This evaluation has already finished.")
        if self.program.identity.implementation_profile_id == HISTORICAL_PROFILE_ID:
            if type(frame) is not BarFrame or frame.bar_index != self.count or type(frame.bar_index) is not int or type(frame.time) is not int or not 0 <= frame.time < 2**63 or (
                    self.last_time is not None and (frame.time < self.last_time
                    or frame.time == self.last_time and not self.confirmed_synthetic_frames)):
                fail("BAR_ORDER", "Historical frames must be supplied once in chronological order.")
            if frame.observation_time_ms is not None and (type(frame.observation_time_ms) is not int
                    or not frame.time <= frame.observation_time_ms < 2**63):
                fail('OBSERVATION_TIME', 'An observation must identify a time at or after the candle opening.', category='INPUT_INVALID')
            if self.environment is not None:
                from packages.contracts.calendar import MAX_TIME,aligned
                if (frame.context_id!=self.environment.context_id or frame.time>=MAX_TIME or not aligned(frame.time,self.environment.timeframe)
                        or self.environment.mode=='historical' and frame.bar_index>=self.environment.count
                        and not self.confirmed_synthetic_frames):
                    fail('ENVIRONMENT_FRAME','Frame differs from the pinned environment/calendar.',category='INPUT_INVALID')
                if self.environment.market_schedule is not None:
                    try:
                        self.environment.market_schedule.require_open(frame.time)
                    except ValueError as cause:
                        fail('ENVIRONMENT_FRAME',str(cause),category='INPUT_INVALID')
            if not value_matches(frame.close, ValueType("float", "series")) or type(frame.context_id) is not str or not frame.context_id or (self.context_id is not None and frame.context_id != self.context_id):
                fail("BAR_CONTEXT", "A run requires finite close values and one fixed context.")
            if any(not value_matches(getattr(frame, slot), ValueType("float", "series")) for slot in ("open", "high", "low", "volume")) or (frame.volume is not None and frame.volume < 0):
                fail("BAR_CONTEXT", "OHLCV values must be finite numbers or na; volume cannot be negative.")
            prices = [v for v in (frame.open, frame.close) if v is not None]
            if (frame.high is not None and any(frame.high < v for v in [*prices, *([frame.low] if frame.low is not None else [])])) or (frame.low is not None and any(frame.low > v for v in prices)):
                fail("BAR_CONTEXT", "OHLC values are inconsistent.")
        elif frame is not None or self.count:
            fail("BAR_PROFILE", "The literal profile accepts one synthetic observation.")

    def _step(self, frame, render_alerts):
        self.alert_intents = []
        self.pine_log_count = 0
        self.disabled_fill_alert_sites = set()
        self.immediate_closes = set()
        self.close_samples = {}
        self.lower_arrays={}
        if self.work:self.work.reset()
        from packages.contracts.scalar_functions import ScalarBudget
        self.scalar_budget=ScalarBudget()
        if self.program.identity.implementation_profile_id == HISTORICAL_PROFILE_ID:
            self.context_id = frame.context_id
            if self.first_time is None:
                self.first_time = frame.time
            self.previous_time = self.last_time
            self.last_time = frame.time
            if self.output_sink is None:
                self.times.append(frame.time)
        if self.calculation_start and self.count >= self.calculation_start:
            from dataclasses import replace
            frame = replace(frame, bar_index=self.count - self.calculation_start)
            if frame.bar_index == 0:
                self.previous_time = None
        self.frame = frame
        self.pending_outputs.clear()
        self.values = dict(self.persistent)
        try:
            if self.time_offsets == {}:
                from .time_offsets import new_history
                self.time_offsets = new_history(self.program, self.input_settings, self.environment,
                                                self.budget, self.storage_owner)
            if self.count < self.calculation_start:
                from .strategy_window import padding
                padding(self)
            else:
                for statement in self.program.statements[1:]:
                    self.execute(statement)
            if render_alerts is not None and self.alert_intents:
                self.alert_intents = render_alerts(self.alert_intents, self.pending_outputs)
            if getattr(self,'deferred_commit',False):return
            self._finish_step(frame)
        except KernelError as error:
            self.closed = True
            raise OpenPineError(Diagnostic("RUNTIME_ERROR", error.code, str(error), rule_id=error.rule_id,
                language_version=self.program.identity.language_version)) from error
        except OpenPineError:
            self.closed = True  # An incomplete bar cannot be resumed or published as a result.
            raise

    def _finish_step(self,frame):
        self.history.owner=self.storage_owner
        if self.count < self.calculation_start:
            for ring in self.history.buffers.values():
                ring.append(None)
        else:
            self.history.commit(frame, self.values,self.strategy_values,self.evaluate)
        if self.time_offsets is not None and self.count >= self.calculation_start:
            from .time_offsets import commit
            commit(self.time_offsets, frame.time, self.environment.market_schedule)
        if self.heap:
            if self.heap.allow_graphs and not self.is_preview:self.heap.confirm_records()
            self.heap.collect(self.persistent, self, self.program.statements[-1])
            if not self.heap.allow_graphs and not self.is_preview:self.heap.confirm_records()
        # Output becomes eligible only after every statement and history
        # update succeeded. A sink failure poisons this evaluation; its
        # incomplete tail can never become a checkpoint or final result.
        for site,title,value_type,value,presentation in self.pending_outputs:
            if site not in self.outputs:
                self.outputs[site] = (title,value_type,[])
            if presentation is not None and ('bar' in presentation or 'gradient' in presentation):
                sample = 'bar' if 'bar' in presentation else 'gradient'
                sequence = sample + 's'
                meta = {k: v for k, v in presentation.items() if k != sample}
                stored = self.presentations.setdefault(site, {**meta, sequence: []})
                if {k: v for k, v in stored.items() if k != sequence} != meta:
                    fail('PLOT_PRESENTATION', 'Visual sample metadata changed during execution.')
                if self.output_sink is None:
                    stored[sequence].append(presentation[sample])
            elif presentation is not None:
                signal=presentation.get('kind') in SIGNAL_KINDS
                meta={k:v for k,v in presentation.items() if k not in ('color','textcolor')}
                if signal:
                    p=self.presentations.setdefault(site,{**meta,'colors':[],'textcolors':[]})
                    if self.output_sink is None:p['textcolors'].append(presentation['textcolor'])
                p=self.presentations.setdefault(site,{**meta,'colors':[]})
                if self.program.identity.language_version == 5 and 'offset' in meta:
                    # In Pine v5 the last computed offset moves the whole series.
                    p['offset'] = meta['offset']
                if {k:v for k,v in p.items() if k not in ('colors','textcolors')}!=meta:fail('PLOT_PRESENTATION','Plot width/style changed during execution.')
                if self.output_sink is None:p['colors'].append(presentation['color'])
            if self.output_sink is None:
                self.outputs[site][2].append(value)
            else:
                if presentation is None:self.output_sink.emit(site,title,value_type,value,self.count,frame.time)
                else:self.output_sink.emit(site,title,value_type,value,self.count,frame.time,presentation=presentation)
        self.pending_outputs.clear()
        if self.labels is not None:
            self.commit_drawing_events(self.labels, frame)
        if self.lines is not None:
            self.commit_drawing_events(self.lines, frame)
            if isinstance(self.lines, FilledLines):
                self.lines.fill_calls = 0
        if self.boxes is not None:
            self.commit_drawing_events(self.boxes, frame)
        if self.polylines is not None:
            self.commit_drawing_events(self.polylines, frame)
        if self.tables is not None:
            self.tables.calls = 0
        self.count += 1
        if self.observer:self.observer.record(self,'bar_commit' if self.observation_branch==0 else 'candidate_complete')

    def commit_drawing_events(self, drawings, frame):
        if self.output_sink is not None and drawings.pending and not self.is_preview:
            emit = getattr(self.output_sink, f'emit_{PLURALS[drawings.kind]}')
            emit(self.count, frame.time, drawings.pending)
        drawings.event_count += len(drawings.pending)
        drawings.pending.clear()

    def drawing_stores(self):
        return {kind: store for kind in JOURNALED_KINDS if (store := getattr(self, kind)) is not None}

    def visual_stores(self):
        stores = self.drawing_stores()
        if self.tables is not None:
            stores['tables'] = self.tables
        return stores

    def drawing_snapshots(self):
        snapshots = {kind: store.snapshot() for kind, store in self.visual_stores().items()}
        if isinstance(self.lines, FilledLines):
            snapshots['linefills'] = self.lines.fill_snapshot()
        return snapshots

    def checkpoint(self,*,streaming=False):
        from packages.runtime.checkpoints import export_state
        state = export_state(self,streaming=streaming)
        if self.calculation_start:
            state['calculation_start'] = self.calculation_start
        if self.corporate is not None:
            if self.corporate.sha256:
                state['corporate_snapshot_id'] = self.corporate.sha256
            if self.corporate.fx_sha256:
                state['fx_snapshot_id'] = self.corporate.fx_sha256
        return state

    def memory_status(self):
        account=self.budget.allocation.account if self.budget.allocation else None
        if self.heap is not None and self.heap.object_types:
            arrays=[o for o in self.heap.objects.values() if type(o) is not RecordObject]
            objects=[o for o in self.heap.objects.values() if type(o) is RecordObject]
            return dict(plan=self.history_plan,logical_cells=self.budget.cells,logical_cell_limit=self.budget.limit,
                arrays=dict(elements=sum(len(o.items) for o in arrays),objects=len(arrays),string_bytes=sum(o.string_bytes for o in arrays)),
                objects=dict(fields=sum(len(o.items) for o in objects),objects=len(objects),string_bytes=sum(o.string_bytes for o in objects)),
                ledger=account.snapshot() if account else None)
        return dict(plan=self.history_plan,logical_cells=self.budget.cells,logical_cell_limit=self.budget.limit,
            arrays=dict(elements=self.heap.cells,objects=len(self.heap.objects),string_bytes=self.heap.bytes) if self.heap else None,
            ledger=account.snapshot() if account else None)

    def restore(self, state):
        from packages.runtime.checkpoints import restore_state
        if self.calculation_start:
            if type(state.get('calculation_start')) is not int or state['calculation_start'] != self.calculation_start:
                raise ValueError('Checkpoint belongs to another strategy calculation window.')
            state = {k:v for k,v in state.items() if k != 'calculation_start'}
        if self.corporate is not None:
            if state.get('corporate_snapshot_id') != self.corporate.sha256:
                raise ValueError('Corporate-action checkpoint snapshot differs.')
            if state.get('fx_snapshot_id') != self.corporate.fx_sha256:
                raise ValueError('FX checkpoint snapshot differs.')
            state = {k:v for k,v in state.items() if k not in ('corporate_snapshot_id','fx_snapshot_id')}
        restore_state(self,state)

    def finish(self, data=None) -> RunResult:
        if self.closed or not self.count:
            fail("EXECUTION_COUNT", "A completed, nonempty evaluation is required.")
        if self.program.identity.implementation_profile_id == HISTORICAL_PROFILE_ID:
            if data is None or data.context_id != self.context_id or data.times != tuple(self.times):
                fail("DATA_IDENTITY", "Result data identity does not match the executed frames.")
        elif data is not None:
            fail("DATA_IDENTITY", "Literal results have no bar dataset.")
        self.closed = True
        from packages.contracts.model import (StyledPlotOutput, VisualLayerOutput, SignalLayerOutput,
                                              OverlayPlotOutput, OverlayVisualLayerOutput, OverlaySignalLayerOutput,
                                              OHLCPlotOutput, OverlayOHLCPlotOutput, OHLCPoint,
                                              WindowedSignalLayerOutput, OverlayWindowedSignalLayerOutput,
                                              ArrowLayerOutput, OverlayArrowLayerOutput,
                                              WindowedPlotOutput, OverlayWindowedPlotOutput, WindowedVisualLayerOutput,
                                              OverlayWindowedVisualLayerOutput, WindowedFillOutput, WindowedOHLCPlotOutput,
                                              OverlayWindowedOHLCPlotOutput, AppearancePlotOutput, OverlayAppearancePlotOutput,
                                              AppearanceVisualLayerOutput, OverlayAppearanceVisualLayerOutput,
                                              GradientFillOutput, GradientSample, DISPLAYED_OUTPUT_TYPES, DESTINATION_OUTPUT_TYPES)
        def presented(record, *args, **metadata):
            if DISPLAY_FIELD in metadata:
                display = metadata[DISPLAY_FIELD]
                if type(display) is list:
                    metadata[DISPLAY_FIELD] = tuple(display)
                    record = DESTINATION_OUTPUT_TYPES[record]
                else:
                    record = DISPLAYED_OUTPUT_TYPES[record]
            return record(*args, **metadata)

        def output(site, title, value_type, values):
            args = (site, title, value_type, tuple(values))
            if site not in self.presentations:
                return PlotOutput(*args)
            meta = self.presentations[site]
            forced = 'force_overlay' in meta
            if 'gradients' in meta:
                fields = {DISPLAY_FIELD: meta[DISPLAY_FIELD]} if DISPLAY_FIELD in meta else {}
                return presented(GradientFillOutput, *args, tuple(meta['references']), meta['fillgaps'],
                                 meta['mask'], tuple(GradientSample(**sample) for sample in meta['gradients']), **fields)
            if 'bars' in meta:
                if WINDOW in meta:
                    record = OverlayWindowedOHLCPlotOutput if forced else WindowedOHLCPlotOutput
                else:
                    record = OverlayOHLCPlotOutput if forced else OHLCPlotOutput
                bars = tuple(OHLCPoint(**bar) if bar is not None else None for bar in meta['bars'])
                return presented(record, *args, **{**meta, 'bars': bars})
            if 'histbase' in meta:
                if meta.get('kind')=='plot':
                    record = OverlayAppearanceVisualLayerOutput if forced else AppearanceVisualLayerOutput
                else:
                    record = OverlayAppearancePlotOutput if forced else AppearancePlotOutput
            elif meta.get('kind') == ARROW:
                record = OverlayArrowLayerOutput if forced else ArrowLayerOutput
                meta = {**meta, 'max_abs':max((abs(v) for v in values if v is not None), default=0.0)}
            elif 'textcolors' in meta:
                if WINDOW in meta:
                    record = OverlayWindowedSignalLayerOutput if forced else WindowedSignalLayerOutput
                else:
                    record = OverlaySignalLayerOutput if forced else SignalLayerOutput
            elif 'kind' in meta:
                if WINDOW not in meta:
                    record = OverlayVisualLayerOutput if forced else VisualLayerOutput
                elif meta['kind']=='fill':
                    record = WindowedFillOutput
                else:
                    record = OverlayWindowedVisualLayerOutput if forced else WindowedVisualLayerOutput
            elif WINDOW in meta:
                record = OverlayWindowedPlotOutput if forced else WindowedPlotOutput
            else:
                record = OverlayPlotOutput if forced else StyledPlotOutput
            return presented(record, *args, **{k: tuple(v) if k in ('colors','textcolors','references') else v for k,v in meta.items()})

        from packages.contracts.model import EDITABLE_OUTPUT_TYPES
        from .visual_display import editability
        editable = editability(self.program, self.input_settings)

        def project(site, row):
            if site not in editable:
                return row
            return EDITABLE_OUTPUT_TYPES[type(row)](**vars(row), editable=editable[site])

        outputs = tuple(project(site, output(site, *series)) for site, series in self.outputs.items())
        result = (self.program.identity, program_hash(self.program), self.declaration, outputs, self.count, data)
        if self.lines is not None or self.boxes is not None or self.tables is not None or self.polylines is not None:
            from packages.contracts.model import (BoxRecord, BoxRunResult, ExtendedLineRecord,
                                                  LineFillRecord, LineFillRunResult, LineRecord, LineRunResult,
                                                  LocatedBoxRecord, LocatedLineRecord, OverlayBoxRecord, OverlayLineRecord,
                                                  PolylineRunResult, StyledBoxRecord, StyledLineRecord,
                                                  TableRunResult, TextBoxRecord)
            labels = self.labels.result_records() if self.labels is not None else ()
            lines = self.lines.snapshot() if self.lines is not None else ()
            values = dict(labels=labels,
                          lines=tuple((OverlayLineRecord if 'force_overlay' in line else StyledLineRecord if 'style' in line
                                       else LocatedLineRecord if 'xloc' in line
                                       else ExtendedLineRecord if 'extend' in line
                                       else LineRecord)(**line) for line in lines))
            filled = isinstance(self.lines, FilledLines)
            if self.boxes is not None or self.tables is not None or filled or self.polylines is not None:
                boxes = self.boxes.snapshot() if self.boxes is not None else ()
                values['boxes'] = tuple(
                    (OverlayBoxRecord if 'force_overlay' in box else TextBoxRecord if 'text' in box
                     else StyledBoxRecord if 'border_style' in box else LocatedBoxRecord if 'xloc' in box
                     else BoxRecord)(**box) for box in boxes)
                if self.polylines is not None:
                    from .polylines import snapshot_record
                    return PolylineRunResult(*result, **values,
                        tables=tuple(self.tables.live.values()) if self.tables is not None else (),
                        linefills=tuple(LineFillRecord(**fill) for fill in self.lines.fill_snapshot()) if filled else (),
                        polylines=tuple(snapshot_record(row) for row in self.polylines.snapshot()))
                if filled:
                    tables = tuple(self.tables.live.values()) if self.tables is not None else ()
                    return LineFillRunResult(*result, **values, tables=tables,
                                             linefills=tuple(LineFillRecord(**fill) for fill in self.lines.fill_snapshot()))
                if self.tables is not None:
                    return TableRunResult(*result, **values, tables=tuple(self.tables.live.values()))
                return BoxRunResult(*result, **values)
            return LineRunResult(*result, **values)
        if self.labels is not None:
            from packages.contracts.model import LabelRunResult
            return LabelRunResult(*result, labels=self.labels.result_records())
        return RunResult(*result)

    def finish_stream(self, data):
        """Finalize a sink-backed run without retaining timestamps or plot arrays."""
        if (self.closed or self.output_sink is None or not self.count or
                (data.context_id, data.count, data.first_ms, data.last_ms) !=
                (self.context_id, self.count, self.first_time, self.last_time)):
            fail("DATA_IDENTITY", "Stream identity does not match the executed frames.")
        self.closed = True
        from .visual_display import editability
        from packages.contracts.inputs import input_display
        editable = editability(self.program, self.input_settings)
        displayed = input_display(self.program, self.input_settings)
        return {"schema_version": "openpine.run-summary.3", "observation_count": self.count,
            **({'editable': editable} if editable else {}),
            **({'input_display': displayed} if displayed else {}),
            "declaration": asdict(self.declaration), "identity": asdict(self.program.identity),
            "program_sha256": program_hash(self.program), "data": asdict(data),
            **self.drawing_snapshots()}
