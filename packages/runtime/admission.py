"""Validate an entire typed program and its lexical scopes before effects."""
from packages.contracts.trading import STRATEGY_DECLARATIONS
from packages.contracts.performance import VARIABLES as TRADE_VARIABLES

import re

from packages.contracts import (
    BinaryIR, CallIR, ConditionalIR, ConvertIR, IfIR, LiteralIR, LoadIR, NAIR,
    ProgramIR, ReferenceIR, StoreIR, UnaryIR, ValueType, VariableContract, HistoryIR,
    HISTORICAL_PROFILE_ID, LITERAL_PROFILE_ID, BlockIR, EvaluateIR, FunctionContract, OverloadedFunctionContract, MethodContract, ParameterContract, UserCallIR,InputIR,
    TupleIR,UnpackIR,TupleType,ForIR,WhileIR,LoopControlIR,ArrayIR,ForInIR,
)
from packages.contracts.arrays import ARRAY_BASES, array_base, array_element, uses_arrays, validate_operation,is_array
from packages.contracts.momentum import OPERATIONS as MOMENTUM_OPERATIONS, WPR, WPR_MARKET
from packages.contracts.volume_indicators import OPERATIONS as VOLUME_OPERATIONS, validate_call as validate_volume
from packages.contracts.pivots import OPERATIONS as PIVOT_OPERATIONS, validate_call as validate_pivot
from packages.contracts.pivot_levels import OPERATIONS as LEVEL_OPERATIONS, validate_call as validate_pivot_levels
from packages.contracts.objects import is_object,uses_objects,is_reference
from packages.contracts import ObjectIR
from packages.contracts import EnumIR
from packages.contracts.enums import is_enum,member_qualifier,operation_type
from packages.contracts.maps import is_map,is_drawing_map,parts as map_parts,base as map_base,uses_maps,validate as validate_map
from packages.contracts.model import MapIR,MatrixIR
from packages.contracts.matrices import is_matrix,element as matrix_element,base as matrix_base,uses_matrices,validate as validate_matrix
from packages.contracts.composite import qualified,uses_composite
from packages.contracts.scopes import branch_scope, dependency_qualifier, site_id
from packages.runtime.language import language_policy
from packages.contracts.drawings import BASES as DRAWING_BASES
from packages.contracts.drawing_objects import ALL_KINDS, ARRAY_TYPES as DRAWING_ARRAYS, COPY_KINDS, MUTABLE_TYPES, is_drawing_array
from packages.contracts.drawing_properties import OPERATIONS as DRAWING_PROPERTIES
from packages.contracts.boxes import IR_SCHEMA as BOX_IR, OPERATIONS as BOX_OPERATIONS, uses_boxes, validate_defaults as box_defaults
from packages.contracts.box_borders import (
    OPERATIONS as BOX_BORDER_OPERATIONS, POINT_CONSTRUCTOR as STYLED_POINT_BOX, validate_call as box_border_call,
)
from packages.contracts.box_text import (
    OPERATIONS as BOX_TEXT_OPERATIONS, POINT_CONSTRUCTOR as TEXT_POINT_BOX, validate_call as box_text_call,
)
from packages.contracts.tables import IR_SCHEMA as TABLE_IR, OPERATIONS as TABLE_OPERATIONS, uses_tables, validate_call as table_call
from packages.contracts.linefills import IR_SCHEMA as LINEFILL_IR, OPERATIONS as LINEFILL_OPERATIONS, uses_linefills
from packages.contracts.drawing_xloc import IR_SCHEMA as XLOC_IR, OPERATIONS as XLOC_OPERATIONS, uses_xloc, validate_call as xloc_call
from packages.contracts.drawing_xloc_mutations import OPERATIONS as XLOC_ACCESS, validate_call as xloc_access_call
from packages.contracts.chart_points import IR_SCHEMA as POINT_IR, CONSTRUCTORS as POINT_CALLS, OPERATIONS as POINT_OPERATIONS, uses_points, validate_call as point_call
from packages.contracts.polylines import IR_SCHEMA as POLYLINE_IR, OPERATIONS as POLYLINE_OPERATIONS, uses_polylines, validate_call as polyline_call
from packages.contracts.lines import IR_SCHEMA as LINE_IR, ALL_OPERATIONS as LINE_OPERATIONS, uses_lines
from packages.contracts.line_styles import (
    OPERATIONS as LINE_STYLE_OPERATIONS, POINT_CONSTRUCTORS as STYLED_POINT_LINES, validate_call as line_style_call,
)
from packages.contracts.labels import IR_SCHEMA as LABEL_IR, OPERATIONS as LABEL_OPERATIONS, uses_labels, validate_defaults as label_defaults
from packages.contracts.label_styles import (
    OPERATIONS as LABEL_STYLE_OPERATIONS, POINT_CONSTRUCTOR as STYLED_POINT_LABEL, validate_call as label_style_call,
)
from packages.contracts.label_text import (
    OPERATIONS as LABEL_TEXT_OPERATIONS, POINT_CONSTRUCTOR as TEXT_POINT_LABEL, TEXT_FORMAT,
    validate_call as label_text_call,
)
from packages.contracts.label_yloc import (
    OPERATIONS as LABEL_YLOC_OPERATIONS, POINT_CONSTRUCTOR as VERTICAL_POINT_LABEL, validate_call as label_yloc_call,
)
from packages.runtime.operations import KERNELS
from packages.runtime.types import QUALIFIERS, SCALARS, binary_type, call_type, qualifier, valid_type
from packages.contracts.visual_display import DESTINATION_TYPE, DISPLAY_TYPE, DISPLAY_TYPES, display_position, has_display, validate_call as validate_display_call
from packages.runtime.visual_display import boolean_inputs, resolve as resolve_display
from packages.contracts.number_format import core_call as unformatted_call, fields as number_format_fields
from packages.runtime.number_format import resolve as resolve_number_format, values_for as number_format_values
from packages.contracts import chart_scale
from packages.contracts.trade_identity import comment_fields
from packages.contracts.fill_alerts import EXIT_OPERATIONS, OPTIONAL_MESSAGES, fields as fill_alert_fields
from packages.contracts import drawing_limits, visual_order
from packages.runtime.chart_scale import position as chart_scale_position, resolve as resolve_chart_scale
from packages.runtime.visual_order import validate_call as validate_visual_order
from packages.runtime.drawing_limits import validate_call as validate_drawing_limits


def admit_program(runtime, program, fail, value_matches, *, expression=False):
    if not isinstance(program, ProgramIR) or program.schema_version not in ("openpine.typed-ir.5","openpine.typed-ir.6","openpine.typed-ir.7","openpine.typed-ir.8","openpine.typed-ir.9","openpine.typed-ir.10","openpine.typed-ir.11","openpine.typed-ir.12","openpine.typed-ir.13","openpine.typed-ir.14","openpine.typed-ir.15","openpine.typed-ir.16","openpine.typed-ir.17","openpine.typed-ir.18","openpine.typed-ir.19","openpine.typed-ir.20","openpine.typed-ir.21","openpine.typed-ir.22","openpine.typed-ir.23",LABEL_IR,LINE_IR,BOX_IR,TABLE_IR,LINEFILL_IR,XLOC_IR,POINT_IR,POLYLINE_IR):
        fail("IR_SCHEMA", "Unsupported IR schema.")
    from packages.contracts.object_graphs import uses_object_graphs,collection_varip
    from packages.contracts.product_results import uses_product_results,element as result_element
    from packages.contracts.colors import uses_colors
    from packages.contracts.bands import uses_bands,HANDLES,STYLE,graph
    from packages.contracts.markers import uses_visual_signals,graph as signal_graph
    labels, lines, boxes, tables = uses_labels(program), uses_lines(program), uses_boxes(program), uses_tables(program)
    linefills = uses_linefills(program)
    xloc = uses_xloc(program)
    points = uses_points(program)
    polylines = uses_polylines(program)
    drawings = labels or lines or boxes or tables or linefills or polylines
    graphics = drawings or points
    if polylines != (program.schema_version == POLYLINE_IR):
        fail('IR_POLYLINE_SCHEMA', 'Polylines require typed IR .31.')
    if polylines and runtime.identity.language_version < 5:
        fail('IR_POLYLINE_VERSION', 'Polylines require Pine v5 or later.')
    if not polylines and points != (program.schema_version == POINT_IR):
        fail('IR_POINT_SCHEMA', 'Chart points require typed IR .30.')
    if points and (runtime.identity.language_version < 5 or runtime.identity.implementation_profile_id != HISTORICAL_PROFILE_ID or expression):
        fail('IR_POINT_PROFILE', 'Chart points require a Pine v5/v6 historical program.')
    newer = points or polylines
    if not newer and xloc != (program.schema_version == XLOC_IR):
        fail('IR_XLOC_SCHEMA', 'Explicit drawing coordinates require typed IR .29.')
    if not (newer or xloc) and linefills != (program.schema_version == LINEFILL_IR):
        fail('IR_LINEFILL_SCHEMA', 'Linefills require typed IR .28.')
    if not (newer or xloc or linefills) and tables != (program.schema_version == TABLE_IR):
        fail('IR_TABLE_SCHEMA', 'Tables require typed IR .27.')
    if not (newer or xloc or linefills or tables) and boxes != (program.schema_version == BOX_IR):
        fail('IR_BOX_SCHEMA', 'Boxes require typed IR .26.')
    if not (newer or xloc or linefills or tables or boxes) and lines != (program.schema_version == LINE_IR):
        fail('IR_LINE_SCHEMA', 'Lines require typed IR .25.')
    if not (newer or xloc or linefills or tables or boxes or lines) and labels != (program.schema_version == LABEL_IR):
        fail('IR_LABEL_SCHEMA', 'Labels require typed IR .24.')
    if drawings and (runtime.identity.language_version < 4 or runtime.identity.implementation_profile_id != HISTORICAL_PROFILE_ID or expression):
        kind = 'polyline' if polylines else 'linefill' if linefills else 'table' if tables else 'box' if boxes else 'line' if lines else 'label'
        fail(f'IR_{kind.upper()}_PROFILE', f'This {kind} profile requires a Pine v4–v6 historical script.')
    if linefills and runtime.identity.language_version < 5:
        fail('IR_LINEFILL_VERSION', 'Linefills require Pine v5 or later.')
    markers=uses_visual_signals(program)
    if not graphics and markers!=(program.schema_version=='openpine.typed-ir.23'):fail('IR_SIGNAL_SCHEMA','Visual signals require typed IR .23.')
    if markers:
        try:signal_graph(program)
        except ValueError as error:fail('IR_VISUAL_SIGNAL',str(error))
    bands=uses_bands(program)
    if not graphics and not markers and bands!=(program.schema_version=='openpine.typed-ir.22'):fail('IR_BAND_SCHEMA','Visual bands require typed IR .22.')
    if bands:
        try:graph(program)
        except ValueError as error:fail('IR_VISUAL_REFERENCE',str(error))
    colors=uses_colors(program) or bands or markers
    if colors and runtime.identity.implementation_profile_id!=HISTORICAL_PROFILE_ID:fail('IR_COLOR_PROFILE','Colors require historical execution.')
    if not graphics and not markers and not bands and colors!=(program.schema_version=='openpine.typed-ir.21'):fail('IR_COLOR_SCHEMA','Colors require typed IR .21.')
    products=uses_product_results(program)
    if not graphics and not colors and products!=(program.schema_version=="openpine.typed-ir.20"):fail("IR_PRODUCT_SCHEMA","Extended results require typed IR .20.")
    graphs=uses_object_graphs(program)
    if not graphics and not colors and not products and graphs!=(program.schema_version=='openpine.typed-ir.19'):fail('IR_OBJECT_GRAPH_SCHEMA','Reference fields require typed IR .19.')
    matrices=uses_matrices(program)
    if not graphics and not colors and not products and not graphs and matrices!=(program.schema_version=="openpine.typed-ir.18"):fail("IR_MATRIX_SCHEMA","Matrix programs require typed IR .18.")
    if matrices and runtime.identity.language_version<5:fail("IR_MATRIX_VERSION","Matrices require v5/v6.")
    maps=uses_maps(program)
    if not graphics and not colors and not products and not graphs and not matrices and maps!=(program.schema_version=='openpine.typed-ir.17'):fail('IR_MAP_SCHEMA','Map programs require typed IR .17.')
    if maps and runtime.identity.language_version<5:fail('IR_MAP_VERSION','Maps require v5/v6.')
    from .enums import admit_types as admit_enums
    enum_types=admit_enums(runtime,program,fail);enums=bool(enum_types)
    from .objects import admit_types,admit_operation
    object_types=admit_types(runtime,program,fail);objects=bool(object_types)
    from packages.contracts.footprint import SIGNATURES as FOOTPRINT_CALLS, validate as validate_footprint
    validate_footprint(program)
    admitted_bases=(*SCALARS,'plot_style',*(('label',) if labels else ()),*(('line',) if lines else ()),*(('box',) if boxes else ()),*(('table',) if tables else ()),*(('linefill',) if linefills else ()),*(('polyline',) if polylines else ()),*(((*HANDLES,STYLE)) if bands else ()),*ARRAY_BASES,*object_types,*enum_types,*("array."+t for t in (*object_types,*enum_types)),*(('sort_order',) if runtime.identity.language_version>=5 else ()))
    if runtime.identity.language_version == 6:
        admitted_bases += (TEXT_FORMAT,)
        if colors:
            admitted_bases += ('plot_line_style',)
    if runtime.identity.language_version >= 4:
        admitted_bases += (DISPLAY_TYPE,)
    if runtime.identity.language_version >= 5:
        admitted_bases += (DESTINATION_TYPE, *(base for base in DRAWING_ARRAYS if base.removeprefix('array.') in admitted_bases))
    admitted_bases += tuple(base for base in MUTABLE_TYPES if array_element(base) in admitted_bases)
    admitted_bases=(*admitted_bases,*(map_base(k,v) for k in (*SCALARS,*enum_types) for v in (*SCALARS,*enum_types,*object_types,*DRAWING_BASES) if v in admitted_bases))
    admitted_bases=(*admitted_bases,*(matrix_base(t) for t in (*SCALARS,*enum_types,*object_types,*DRAWING_BASES) if t in admitted_bases))
    from packages.contracts.prepared_requests import uses_prepared,base_schema
    from packages.contracts.overloads import uses_overloads,Header,validate_headers
    overloaded=uses_overloads(program)
    from packages.contracts.methods import uses_methods,validate as validate_methods
    methods=uses_methods(program)
    if not (drawings or colors or products or objects or enums or maps or matrices) and methods!=(program.schema_version=='openpine.typed-ir.13'):fail('IR_SCHEMA','Method metadata requires typed IR .13.')
    if not (drawings or colors or products or objects or enums or maps or matrices) and overloaded!=(program.schema_version in ('openpine.typed-ir.12','openpine.typed-ir.13')):fail('IR_SCHEMA','Overload metadata requires typed IR .12/.13.')
    prepared=uses_prepared(program)
    if not drawings and not colors and not products and not objects and not enums and not maps and not matrices and not overloaded and prepared!=(program.schema_version=='openpine.typed-ir.11'):fail('IR_SCHEMA','Prepared request targets require typed IR .11.')
    schema=base_schema(program) if drawings or colors or products or objects or enums or maps or matrices or prepared or overloaded else program.schema_version
    from packages.contracts.loops import uses_loops
    from packages.contracts.environment import uses_environment
    environment=uses_environment(program)
    if environment != (schema=='openpine.typed-ir.10'):fail('IR_SCHEMA','Environment requires typed IR .10.')
    if environment and (runtime.identity.implementation_profile_id!=HISTORICAL_PROFILE_ID or f'openpine.environment.v{runtime.identity.language_version}.1' not in runtime.identity.semantic_profile_id.split('+')):fail('IR_PROFILE','Environment profile is not admitted.')
    arrays = uses_arrays(program)
    if not environment and (arrays or objects) != (schema == 'openpine.typed-ir.9'):fail('IR_SCHEMA', 'Reference storage requires typed IR .9.')
    if not environment and not arrays and not objects and uses_loops(program) != (schema == 'openpine.typed-ir.8'):fail('IR_SCHEMA', 'Loops require typed IR .8.')
    from packages.contracts.inputs import definitions,input_value_type,validate_definition
    input_defs=definitions(program)
    if schema not in ('openpine.typed-ir.7','openpine.typed-ir.8','openpine.typed-ir.9','openpine.typed-ir.10') and bool(input_defs)!=(schema=='openpine.typed-ir.6'):fail('IR_SCHEMA','Input nodes require typed IR .6.')
    if schema not in ('openpine.typed-ir.8','openpine.typed-ir.9','openpine.typed-ir.10') and uses_composite(program)!=(schema=='openpine.typed-ir.7'):fail('IR_SCHEMA','Composite nodes require typed IR .7.')
    if uses_composite(program) and not any(key.startswith('overload.openpine.composite.') for key in runtime.contracts):fail('IR_PROFILE','Composite profile is not admitted.')
    if program.identity != runtime.identity:
        fail("IR_IDENTITY", "Program identity differs from this session.")
    if runtime.identity.implementation_profile_id not in (LITERAL_PROFILE_ID, HISTORICAL_PROFILE_ID):
        fail("IR_PROFILE", "Unknown implementation profile.")
    if arrays and (runtime.identity.language_version < 4 or runtime.identity.implementation_profile_id != HISTORICAL_PROFILE_ID or f'openpine.arrays.v{runtime.identity.language_version}.1' not in runtime.identity.semantic_profile_id.split('+')):
        fail('IR_PROFILE','Versioned historical array profile is not admitted.')
    policy = language_policy(runtime.identity.language_version)
    from packages.contracts.context_ir import request_nodes
    request_nodes(program)
    from packages.contracts.strategy_ir import strategy_nodes
    strategy_nodes(program)
    if program.language_policy != policy:
        fail("IR_LANGUAGE_POLICY", "Program language policy differs from this runtime.")
    bindings = {}
    for binding in program.bindings:
        if not isinstance(binding, VariableContract) or binding.binding_id in bindings or not valid_type(binding.value_type) or binding.value_type.base not in admitted_bases or binding.mode not in ("bar", "var", "varip", "parameter", "counter") or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", binding.name):
            fail("IR_BINDING", "Invalid or repeated variable contract.")
        if binding.binding_id != site_id("binding", binding.span, binding.namespace) or (binding.mode in ('var','varip') and binding.value_type.qualifier != "series"):
            fail("IR_BINDING", "Invalid variable identity or persistence qualifier.")
        if binding.mode=='varip' and program.identity.language_version<4:fail('IR_BINDING','varip requires Pine v4 or later.')
        if binding.value_type.base in DRAWING_BASES and binding.mode not in ('bar', 'var', 'counter'):
            kind = binding.value_type.base
            fail(f'IR_{kind.upper()}_BINDING', f'{kind.capitalize()}s require ordinary, var or iterator bindings.')
        if is_drawing_array(binding.value_type.base) and (binding.mode != 'bar' or binding.namespace):
            fail('IR_DRAWING_ARRAY_SCOPE', 'Drawing inventories require ordinary bindings outside functions.')
        if binding.value_type.base in MUTABLE_TYPES and (binding.mode not in ('bar', 'var', 'counter') or binding.namespace):
            fail('IR_DRAWING_ARRAY_SCOPE', 'Drawing arrays require ordinary or var bindings outside functions.')
        if is_drawing_map(binding.value_type.base) and (binding.mode not in ('bar', 'var') or binding.namespace):
            fail('IR_MAP_DRAWING_SCOPE', 'Drawing maps require ordinary or var bindings outside functions.')
        if matrix_element(binding.value_type.base) in DRAWING_BASES and (binding.mode not in ('bar', 'var') or binding.namespace):
            fail('IR_MATRIX_DRAWING_SCOPE', 'Drawing matrices require ordinary or var bindings outside functions.')
        if graphs and binding.mode=='varip' and not collection_varip(binding.value_type.base,object_types):fail('IR_VARIP_GRAPH_TYPE','A varip collection requires value-only UDT field layouts.')
        bindings[binding.binding_id] = binding
    functions, groups = {}, {}
    if len(program.functions) > 64:
        fail("IR_FUNCTION", "Too many function definitions.")
    for function in program.functions:
        if not isinstance(function, FunctionContract) or function.function_id != site_id("function", function.span) or function.function_id in functions or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", function.name):
            fail("IR_FUNCTION", "Invalid or repeated function identity.")
        if len(function.parameters) > 16 or len({p.name for p in function.parameters}) != len(function.parameters) or len(set(function.captures)) != len(function.captures):
            fail("IR_FUNCTION", "Invalid function parameters/captures.")
        for parameter in function.parameters:
            if not isinstance(parameter, ParameterContract) or not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", parameter.name) or parameter.annotation not in (*admitted_bases, None) or parameter.qualifier not in ("simple", "series", None) or (parameter.qualifier and not parameter.annotation) or (is_object(parameter.annotation) and parameter.qualifier=='simple') or not function.span.start <= parameter.span.start < parameter.span.end <= function.span.end:
                fail("IR_FUNCTION", "Invalid function parameter specification.")
            if is_drawing_map(parameter.annotation):
                fail('IR_MAP_DRAWING_SCOPE', 'Drawing maps cannot be function parameters.')
            if matrix_element(parameter.annotation) in DRAWING_BASES:
                fail('IR_MATRIX_DRAWING_SCOPE', 'Drawing matrices cannot be function parameters.')
            if is_drawing_array(parameter.annotation) or parameter.annotation in MUTABLE_TYPES:
                fail('IR_DRAWING_ARRAY_SCOPE', 'Drawing inventories cannot be function parameters.')
        if any(key not in bindings or bindings[key].scope_id != "scope:root" for key in function.captures):
            fail("IR_FUNCTION_CAPTURE", "Function captures must name global bindings.")
        functions[function.function_id] = function
        groups.setdefault((isinstance(function,MethodContract),function.name),[]).append(function)
    for name,group in groups.items():
        if len(group)>16:fail('IR_FUNCTION','Too many overloads.')
        if len(group)>1 and any(not isinstance(f,OverloadedFunctionContract) for f in group):fail('IR_FUNCTION','Repeated names need explicit overload metadata.')
        if any(isinstance(f,OverloadedFunctionContract) for f in group):
            if runtime.identity.language_version<5:fail('IR_FUNCTION','Overloads require Pine v5/v6.')
            headers=[]
            for f in group:
                if not isinstance(f,OverloadedFunctionContract):fail('IR_FUNCTION','Mixed overload records.')
                headers.append(Header(f.function_id,tuple(p.name for p in f.parameters),tuple(p.annotation for p in f.parameters),tuple(p.qualifier for p in f.parameters),f.required_parameters))
            try:(validate_methods if isinstance(group[0],MethodContract) else validate_headers)(tuple(headers),runtime.identity.language_version)
            except ValueError as error:fail('IR_FUNCTION_OVERLOAD',str(error))
    sites, declarations = set(), set()
    allowed_input=None
    count = 0
    namespace, function_stack = "", ()
    loop_stack = ()
    instances = 0
    root_scope = {}
    array_element_na = False

    def limit(node, depth):
        nonlocal count
        count += 1
        if count > 8192 or depth > 128:
            fail("IR_LIMIT", "IR size/depth limit exceeded.", node)

    def owner(binding, scopes):
        return next((scope[binding.name] for scope in reversed(scopes) if binding.name in scope), None)

    display_inputs = boolean_inputs(program)
    format_defaults = None
    display_nodes = set()

    reserved_histories = set()
    def visit(node, scopes, depth=0, top_level=False, *, scale_allowed=False, fill_message_na=False):
        nonlocal format_defaults
        nonlocal namespace, function_stack, instances, loop_stack, array_element_na
        limit(node, depth)
        if not valid_type(getattr(node, "value_type", None)):
            fail("IR_VALUE_TYPE", "Invalid expression type.", node)
        if node.value_type.base in DISPLAY_TYPES and (node.value_type.base not in admitted_bases or id(node) not in display_nodes):
            fail("IR_VISUAL_DISPLAY", "Display values require a direct visual argument.", node)
        if node.value_type.base == chart_scale.TYPE and not scale_allowed:
            fail('IR_CHART_SCALE', 'Scale values require a direct declaration argument.', node)
        if node.value_type.base=='plot_line_style' and node.value_type.base not in admitted_bases:
            fail('IR_VALUE_TYPE','Plot line styles require Pine v6.',node)
        if node.value_type.base in DRAWING_BASES:
            kind = node.value_type.base
            if kind not in admitted_bases or namespace or not isinstance(node, (CallIR, ArrayIR, MatrixIR, MapIR, NAIR, LoadIR, ConditionalIR)):
                fail(f'IR_{kind.upper()}_VALUE', f'{kind.capitalize()} values require a local expression outside functions.', node)
        drawing_array = is_drawing_array(node.value_type.base)
        if drawing_array and (node.value_type.base not in admitted_bases or namespace
                              or not isinstance(node, (ReferenceIR, LoadIR, ConditionalIR))):
            fail('IR_DRAWING_ARRAY_SCOPE', 'Drawing inventories require a local indicator expression.', node)
        if node.value_type.base in MUTABLE_TYPES and (node.value_type.base not in admitted_bases or namespace):
            fail('IR_DRAWING_ARRAY_SCOPE', 'Drawing arrays require admitted drawing types outside functions.', node)
        if isinstance(node.value_type,TupleType) and any(t.base not in admitted_bases for t in node.value_type.elements):
            fail("IR_TUPLE_TYPE","Foreign tuple element type.",node)
        if ((is_object(node.value_type.base) or is_enum(node.value_type.base)) and node.value_type.base not in (*object_types,*enum_types) or is_array(node.value_type.base) and not drawing_array and node.value_type.base not in MUTABLE_TYPES and array_element(node.value_type.base) not in (*SCALARS,*object_types,*enum_types)):fail('IR_OBJECT_TYPE','Expression names a foreign nominal type.',node)
        if is_map(node.value_type.base) and node.value_type.base not in admitted_bases:fail('IR_MAP_TYPE','Foreign map type.',node)
        if is_matrix(node.value_type.base) and node.value_type.base not in admitted_bases:fail('IR_MATRIX_TYPE','Foreign matrix type.',node)
        if namespace and is_drawing_map(node.value_type.base):
            fail('IR_MAP_DRAWING_SCOPE', 'Drawing maps are outside the function profile.', node)
        if namespace and matrix_element(node.value_type.base) in DRAWING_BASES:
            fail('IR_MATRIX_DRAWING_SCOPE', 'Drawing matrices are outside the function profile.', node)
        if isinstance(node,EnumIR):
            visit(node.operand,scopes,depth+1)
            if node.operand.value_type.base not in enum_types or node.operation not in ('title','is_na') or node.value_type!=operation_type(node.operation,node.operand.value_type,runtime.identity.language_version):fail('IR_ENUM_OPERATION','Invalid enum operation.',node)
        elif isinstance(node,ObjectIR):
            if node.call_site_id in sites:fail('IR_OBJECT_SITE','Repeated object operation identity.',node)
            sites.add(node.call_site_id)
            admit_operation(node,object_types,visit,scopes,depth,namespace,fail)
        elif isinstance(node,MatrixIR):
            expected=site_id('matrix',node.span,namespace)
            if node.call_site_id!=expected or expected in sites:fail('IR_MATRIX_SITE','Invalid matrix call identity.',node)
            sites.add(expected)
            for arg in node.arguments:
                previous=array_element_na
                array_element_na=arg.expression if isinstance(arg.expression,NAIR) and arg.parameter_id in ('initial_value','value') else False
                try:visit(arg.expression,scopes,depth+1)
                finally:array_element_na=previous
            try:validate_matrix(node,runtime.identity.language_version,(*object_types,*enum_types),tuple(object_types.values()))
            except ValueError as error:fail('IR_MATRIX_CONTRACT',str(error),node)
        elif isinstance(node,MapIR):
            expected=site_id('map',node.span,namespace)
            if node.call_site_id!=expected or expected in sites:fail('IR_MAP_SITE','Invalid map call identity.',node)
            sites.add(expected)
            for arg in node.arguments:
                previous=array_element_na
                array_element_na=arg.expression if isinstance(arg.expression,NAIR) and arg.parameter_id in ('key','value') else False
                try:visit(arg.expression,scopes,depth+1)
                finally:array_element_na=previous
            try:validate_map(node,runtime.identity.language_version,(*object_types,*enum_types))
            except ValueError as error:fail('IR_MAP_CONTRACT',str(error),node)
        elif isinstance(node, ArrayIR):
            expected_site = site_id('array', node.span, namespace)
            if node.call_site_id != expected_site or expected_site in sites:fail('IR_ARRAY_SITE','Invalid array call identity.',node)
            sites.add(expected_site)
            for arg in node.arguments:
                previous = array_element_na
                string_operand = node.operation in ('split','join') and arg.parameter_id in ('string','separator')
                array_element_na = arg.expression if isinstance(arg.expression, NAIR) and (string_operand or arg.parameter_id in ('initial_value','value','val') or node.operation == 'from') else False
                try:visit(arg.expression, scopes, depth + 1)
                finally:array_element_na = previous
            try:validate_operation(node, runtime.identity.language_version,(*object_types,*enum_types),tuple(object_types.values()))
            except ValueError as error:fail('IR_ARRAY_CONTRACT',str(error),node)
        elif isinstance(node, (ForIR, WhileIR, ForInIR)):
            version = runtime.identity.language_version
            expected_site = site_id('loop', node.span, namespace)
            if (runtime.identity.implementation_profile_id != HISTORICAL_PROFILE_ID
                    or f'openpine.loops.v{version}.1' not in runtime.identity.semantic_profile_id.split('+')):
                fail('IR_PROFILE', 'Loop policy is not admitted.', node)
            if version < (2 if isinstance(node, ForIR) else 5):fail('IR_LOOP_VERSION', 'Loop is unavailable in this version.', node)
            if node.loop_id != expected_site or expected_site in sites or node.scope_id != branch_scope(node.span, 'loop', namespace):
                fail('IR_LOOP_SCOPE', 'Invalid loop identity/scope.', node)
            sites.add(expected_site)
            local_scopes = [*scopes, {}]
            if isinstance(node, ForIR):
                for child in (node.initial, node.final, node.step):
                    visit(child, scopes, depth + 1)
                    if child.value_type.base != 'int':fail('IR_LOOP_BOUND', 'Loop bounds/step require int.', node)
                counter = node.counter
                if (bindings.get(counter.binding_id) != counter or counter.binding_id in declarations or counter.mode != 'counter'
                        or counter.namespace != namespace or counter.scope_id != node.scope_id or counter.value_type != ValueType('int', 'series')
                        or not node.span.start <= counter.span.start < counter.span.end <= node.span.end):
                    fail('IR_LOOP_COUNTER', 'Invalid loop counter contract.', node)
                declarations.add(counter.binding_id)
                local_scopes[-1][counter.name] = counter
            elif isinstance(node, ForInIR):
                visit(node.collection, scopes, depth + 1)
                if not (is_array(node.collection.value_type.base) or is_map(node.collection.value_type.base) or is_matrix(node.collection.value_type.base)) or len(node.targets) not in (1,2):fail('IR_FOR_IN','Invalid array iterator.',node)
                element = array_element(node.collection.value_type.base)
                if is_matrix(node.collection.value_type.base):element=array_base(matrix_element(node.collection.value_type.base))
                pair=map_parts(node.collection.value_type.base)
                if pair is not None and len(node.targets)!=2:fail('IR_MAP_ITERATOR','Map iteration requires key/value targets.',node)
                for index, target in enumerate(node.targets):
                    if target is None:continue
                    typ = ValueType(pair[index] if pair is not None else 'int' if len(node.targets) == 2 and index == 0 else element, 'series')
                    if (bindings.get(target.binding_id) != target or target.binding_id in declarations or target.mode != 'counter'
                            or target.namespace != namespace or target.scope_id != node.scope_id or target.value_type != typ
                            or target.name in local_scopes[-1] or target.name == '_' or not node.span.start <= target.span.start < target.span.end <= node.span.end):
                        fail('IR_FOR_IN_TARGET','Invalid iterator variable.',node)
                    declarations.add(target.binding_id);local_scopes[-1][target.name] = target
            else:
                visit(node.condition, scopes, depth + 1)
                if node.condition.value_type.base != 'bool':fail('IR_LOOP_CONDITION', 'While requires bool.', node)
            previous_loops = loop_stack
            loop_stack = (*loop_stack, expected_site)
            try:
                statements(node.statements, local_scopes, node.scope_id, depth + 1)
                if node.result is not None:
                    visit(node.result, local_scopes, depth + 1)
                    typ = node.result.value_type
                    elements = typ.elements if isinstance(typ, TupleType) else (typ,)
                    if any((not result_element(t.base,runtime.identity.language_version) or t.base not in admitted_bases) if products else t.base not in ('int','float','bool') for t in elements) or node.value_type != qualified(typ, 'series'):
                        fail('IR_LOOP_RESULT', 'Invalid loop result type.', node)
                elif node.value_type != ValueType('void') or not node.statements:
                    fail('IR_LOOP_RESULT', 'A statement loop requires a nonempty body and void type.', node)
            finally:
                loop_stack = previous_loops
        elif isinstance(node,TupleIR):
            if not 2<=len(node.elements)<=16:fail('IR_TUPLE','Invalid tuple arity.',node)
            for child in node.elements:visit(child,scopes,depth+1)
            if any((not result_element(child.value_type.base,runtime.identity.language_version) or child.value_type.base not in admitted_bases) if products else child.value_type.base not in SCALARS for child in node.elements):fail('IR_TUPLE','Tuple elements must have admitted resolved types.',node)
            expected=qualified(TupleType(tuple(child.value_type for child in node.elements)),qualifier(*(c.value_type for c in node.elements)))
            if node.value_type!=expected:fail('IR_TUPLE','Tuple element types differ.',node)
        elif isinstance(node, LiteralIR):
            if node.value is None or node.value_type.qualifier != (member_qualifier(runtime.identity.language_version) if is_enum(node.value_type.base) else 'const') or not value_matches(node.value, node.value_type):
                fail("IR_LITERAL_TYPE", "Literal does not match its declared type/range.", node)
        elif isinstance(node, NAIR):
            array_na = ((arrays and (is_array(node.value_type.base) or is_map(node.value_type.base) or is_matrix(node.value_type.base))) or node.value_type.base in object_types) and node.value_type.qualifier == 'series'
            string_na = (fill_message_na or objects or arrays and node is array_element_na) and node.value_type == ValueType('string')
            enum_na=node.value_type.base in enum_types and node.value_type.qualifier=='const'
            if node.value_type.base not in DRAWING_BASES and not (colors and node.value_type==ValueType('color')) and not array_na and not string_na and not enum_na and (node.value_type.base not in (("int", "float", "bool") if policy.language_version < 6 else ("int", "float")) or node.value_type.qualifier != "const"):
                fail("IR_NA_TYPE", "na requires a resolved numeric type.", node)
        elif isinstance(node,InputIR):
            d=validate_definition(node.definition,program.identity.language_version)
            if is_enum(d.input_type):
                e=enum_types.get(d.input_type)
                if e is None or (d.enum_name,d.member_names,d.member_titles)!=(e.name,tuple(m.name for m in e.members),tuple(m.title for m in e.members)):fail('IR_ENUM_INPUT','Enum input metadata differs from its declared registry.',node)
            if (allowed_input is None or node is not allowed_input[1] or namespace or allowed_input[0].name!=d.name
                    or allowed_input[0].scope_id!='scope:root' or allowed_input[0].mode!='bar'
                    or node.value_type!=input_value_type(d.input_type)):
                fail('IR_INPUT_SCOPE','Input differs from its direct global declaration.',node)
        elif isinstance(node, LoadIR):
            binding = bindings.get(node.binding_id)
            if binding is None or owner(binding, scopes) != binding or node.value_type != binding.value_type:
                fail("IR_VARIABLE_SCOPE", "Load refers to an unavailable or shadowed variable.", node)
        elif isinstance(node, ReferenceIR):
            contract = runtime.references.get(node.contract.symbol_id)
            if contract is None or contract != node.contract or node.value_type != contract.value_type:
                fail("IR_REFERENCE", "Reference differs from its admitted context slot.", node)
            if contract.slot in ALL_KINDS:
                if not drawing_array or node.value_type.base != 'array.' + ALL_KINDS[contract.slot]:
                    fail('IR_DRAWING_ARRAY_SCOPE', 'Drawing inventory type differs from its admitted kind.', node)
            elif not contract.slot.startswith('environment.') and (contract.slot not in ("open", "high", "low", "close", "volume", "bar_index",'strategy.position_size','strategy.position_avg_price','strategy.equity',*('strategy.'+k for k in TRADE_VARIABLES)) or contract.value_type != ValueType(TRADE_VARIABLES.get(contract.slot.removeprefix('strategy.'),"int" if contract.slot == "bar_index" else "float"), "series")):
                fail("IR_REFERENCE", "Reference differs from its admitted context slot.", node)
            if runtime.identity.implementation_profile_id != HISTORICAL_PROFILE_ID:
                fail("IR_PROFILE", "Context references require the historical profile.", node)
        elif isinstance(node, HistoryIR):
            visit(node.operand, scopes, depth + 1)
            visit(node.offset, scopes, depth + 1)
            source = node.operand
            expected_id = "reference:" + source.contract.slot if isinstance(source, ReferenceIR) else source.binding_id if isinstance(source, LoadIR) else site_id("expression", source.span, namespace)
            if runtime.identity.implementation_profile_id != HISTORICAL_PROFILE_ID:
                fail("IR_PROFILE", "History requires historical execution.", node)
            if isinstance(source, HistoryIR) or (source.value_type.base not in ('int','float','bool','color','sort_order') and not is_reference(source.value_type.base) and not is_enum(source.value_type.base)) or source.value_type.qualifier != "series" or node.offset.value_type.base != "int" or node.value_type != source.value_type or node.series_id != expected_id:
                fail("IR_HISTORY", "History source, offset or identity is invalid.", node)
            if isinstance(node.offset, LiteralIR) and not 0 <= node.offset.value <= 100000:
                fail("IR_HISTORY", "Literal history offset is outside the supported range.", node)
        elif isinstance(node, ConvertIR):
            visit(node.operand, scopes, depth + 1)
            source = node.operand.value_type
            allowed = (source.base == "int" and node.value_type.base == "float") or (
                policy.numeric_conditions and source.base in ("int", "float") and node.value_type.base == "bool")
            tuple_conversion=isinstance(source,TupleType) and isinstance(node.value_type,TupleType)
            if tuple_conversion:
                allowed=(len(source.elements)==len(node.value_type.elements) and all(
                    (a.base==b.base or (a.base,b.base)==('int','float')) and QUALIFIERS.index(a.qualifier)<=QUALIFIERS.index(b.qualifier)
                    for a,b in zip(source.elements,node.value_type.elements,strict=True)))
            if not allowed or not tuple_conversion and node.value_type.qualifier != source.qualifier:
                fail("IR_CONVERSION", "Invalid explicit conversion.", node)
        elif isinstance(node, UnaryIR):
            visit(node.operand, scopes, depth + 1)
            valid = node.operator in ("+", "-") and node.operand.value_type.base in ("int", "float")
            valid |= node.operator == "not" and node.operand.value_type.base == "bool"
            if not valid or node.value_type != node.operand.value_type:
                fail("IR_UNARY", "Invalid unary operation.", node)
        elif isinstance(node, BinaryIR):
            visit(node.left, scopes, depth + 1)
            visit(node.right, scopes, depth + 1)
            try:
                expected = binary_type(node.operator, node.left.value_type, node.right.value_type, policy)
            except ValueError:
                fail("IR_BINARY", "Invalid binary operation.", node)
            if node.value_type != expected:
                fail("IR_BINARY_TYPE", "Binary result type differs from its operands.", node)
        elif isinstance(node, ConditionalIR):
            for child in (node.condition, node.when_true, node.when_false):
                visit(child, scopes, depth + 1)
            left, right = node.when_true.value_type, node.when_false.value_type
            same=(left.base==right.base and left.base in admitted_bases) or (isinstance(left,TupleType) and isinstance(right,TupleType) and tuple(e.base for e in left.elements)==tuple(e.base for e in right.elements))
            mixed_display = left.base != right.base and left.base in DISPLAY_TYPES and right.base in DISPLAY_TYPES
            result_type = ValueType(DESTINATION_TYPE) if mixed_display else left
            if (node.condition.value_type.base != "bool" or not (same or mixed_display)
                    or node.value_type != qualified(result_type, qualifier(node.condition.value_type, left, right))):
                fail("IR_CONDITIONAL", "Invalid typed conditional.", node)
        elif isinstance(node, BlockIR):
            if node.scope_id not in (branch_scope(node.span, "value:then", namespace), branch_scope(node.span, "value:else", namespace)):
                fail("IR_BLOCK_SCOPE", "Invalid value block scope.", node)
            local_scopes = [*scopes, {}]
            statements(node.statements, local_scopes, node.scope_id, depth + 1)
            visit(node.result, local_scopes, depth + 1)
            expected = qualified(node.result.value_type, dependency_qualifier(node.statements, node.result))
            if expected.base not in (*admitted_bases,'tuple') or node.value_type != expected:
                fail("IR_BLOCK_TYPE", "Invalid value block result.", node)
        elif isinstance(node, UserCallIR):
            function = functions.get(node.function_id)
            expected_site = site_id("user", node.span, namespace)
            if function is None or node.call_site_id != expected_site or expected_site in sites or node.function_id in function_stack:
                fail("IR_USER_CALL", "Invalid function call identity/dependency.", node)
            instances += 1
            if instances > 128 or len(function_stack) >= 12:
                fail("IR_FUNCTION_LIMIT", "Function instance/depth limit exceeded.", node)
            sites.add(expected_site)
            if len(node.parameters) != len(function.parameters) or len(node.arguments) != len(function.parameters):
                fail("IR_FUNCTION_ARGUMENT", "Function argument count differs from definition.", node)
            if isinstance(function,OverloadedFunctionContract):
                if isinstance(function,MethodContract) and (node.arguments[0].origin!='source' or node.arguments[0].source_index!=0):
                    fail('IR_METHOD_RECEIVER','The implicit method receiver must be the first evaluated source argument.',node)
                if any(required and argument.origin!='source' for required,argument in zip(function.required_parameters,node.arguments,strict=True)):
                    fail('IR_FUNCTION_DEFAULT','A required overload parameter cannot receive an inserted default.',node)
                if function_stack:
                    caller=functions[function_stack[-1]]
                    if caller.name==function.name and isinstance(caller,MethodContract)==isinstance(function,MethodContract) and function.span.start>=caller.span.start:
                        fail('IR_USER_CALL','Same-name calls may use earlier overloads only.',node)
            indices = [a.source_index for a in node.arguments if a.origin == 'source']
            if (any(a.origin not in ('source', 'default') for a in node.arguments)
                    or any(type(i) is not int for i in indices) or sorted(indices) != list(range(len(indices)))):
                fail('IR_EVALUATION_ORDER', 'Invalid function argument source positions.', node)
            if any(a.origin == 'default' and a.source_index is not None for a in node.arguments):
                fail('IR_FUNCTION_DEFAULT', 'Default arguments cannot claim explicit source positions.', node)
            order = tuple(sorted(range(len(node.arguments)), key=lambda i: (node.arguments[i].origin == 'default',
                node.arguments[i].source_index if node.arguments[i].source_index is not None else i)))
            if node.evaluation_order != order:
                fail("IR_EVALUATION_ORDER", "Invalid function argument evaluation order.", node)
            for argument in node.arguments:
                if argument.origin == 'default':
                    value = argument.expression
                    if isinstance(value, ConvertIR):value = value.operand
                    if (runtime.identity.language_version < 5 or argument.source_index is not None
                            or not isinstance(value, (LiteralIR, NAIR)) or value.value_type.qualifier != ('series' if value.value_type.base in object_types else member_qualifier(runtime.identity.language_version) if is_enum(value.value_type.base) and isinstance(value,LiteralIR) else 'const')
                            or value.value_type.base not in (*SCALARS,*object_types,*enum_types, 'na','sort_order')):
                        fail('IR_FUNCTION_DEFAULT', 'Function defaults require a closed scalar literal in Pine v5/v6.', node)
                visit(argument.expression, scopes, depth + 1)
            child_namespace = expected_site + "/"
            child_scope = f"scope:{child_namespace}function"
            parameter_scope = {}
            for specification, parameter, argument in zip(function.parameters, node.parameters, node.arguments, strict=True):
                if bindings.get(parameter.binding_id) != parameter or parameter.binding_id in declarations or parameter.mode != "parameter" or parameter.name != specification.name or parameter.span != specification.span or parameter.namespace != child_namespace or parameter.scope_id != child_scope or argument.parameter_id != parameter.binding_id:
                    fail("IR_FUNCTION_PARAMETER", "Parameter differs from its definition/instance.", node)
                supplied = argument.expression.value_type
                if parameter.value_type.base != supplied.base or (specification.annotation and parameter.value_type.base != specification.annotation) or QUALIFIERS.index(supplied.qualifier) > QUALIFIERS.index(parameter.value_type.qualifier) or (specification.qualifier and parameter.value_type.qualifier != specification.qualifier):
                    fail("IR_FUNCTION_PARAMETER", "Invalid typed function parameter.", node)
                parameter_scope[parameter.name] = parameter
                declarations.add(parameter.binding_id)
            captures = {name: binding for name, binding in root_scope.items() if binding.binding_id in function.captures}
            previous_namespace, previous_stack, previous_loops = namespace, function_stack, loop_stack
            namespace, function_stack = child_namespace, (*function_stack, node.function_id)
            loop_stack = ()
            try:
                local_scopes = [captures, parameter_scope]
                statements(node.statements, local_scopes, child_scope, depth + 1)
                visit(node.result, local_scopes, depth + 1)
            finally:
                namespace, function_stack, loop_stack = previous_namespace, previous_stack, previous_loops
            expected = qualified(node.result.value_type, dependency_qualifier(node.statements, node.result, node.arguments, node.parameters))
            if expected.base not in (*admitted_bases,'tuple') or node.value_type != expected:
                fail("IR_FUNCTION_RESULT", "Function result type differs from its body/arguments.", node)
        elif isinstance(node, CallIR):
            from packages.contracts.model import EditableCallIR
            if isinstance(node, EditableCallIR):
                from packages.runtime.visual_display import resolve_editable
                try:
                    resolve_editable(node, runtime.identity.language_version, display_inputs)
                except ValueError as error:
                    fail('IR_VISUAL_EDITABLE', str(error), node)
                visit(node.editable, scopes, depth + 1)
            from packages.contracts.alerts import CONDITION as ALERT_CONDITION, OPERATIONS as ALERT_OPERATIONS, nodes as alert_nodes, validate_call as validate_alert
            if node.operation in ALERT_OPERATIONS:
                if expression or node.operation == ALERT_CONDITION and (not top_level or namespace):
                    fail('IR_ALERT_SCOPE', 'Alert effects require the primary script and conditions require global statements.', node)
                if len(node.arguments) != (3 if node.operation == ALERT_CONDITION else 2):
                    fail('IR_ALERT_CONTRACT', 'Alert argument count differs from its signature.', node)
                try:validate_alert(node)
                except ValueError as error:fail('IR_ALERT_CONTRACT', str(error), node)
            if node.operation in ('context.request', 'context.lower_tf') and alert_nodes(node.arguments):
                fail('IR_ALERT_SCOPE', 'Alert effects require the primary script.', node)
            if node.operation in COPY_KINDS and (namespace or any(arg.origin != 'source' for arg in node.arguments)):
                fail('IR_DRAWING_COPY', 'Drawing copies require a source ID outside functions.', node)
            if node.operation in DRAWING_PROPERTIES and (namespace or any(arg.origin != 'source' for arg in node.arguments)):
                fail('IR_DRAWING_PROPERTY', 'Drawing access requires source arguments outside functions.', node)
            if node.operation in ('context.request','context.lower_tf') and uses_labels(node.arguments):
                fail('IR_LABEL_REQUEST', 'Label values and effects are outside request targets.', node)
            if node.operation in ('context.request','context.lower_tf') and uses_lines(node.arguments):
                fail('IR_LINE_REQUEST', 'Line values and effects are outside request targets.', node)
            if node.operation in ('context.request','context.lower_tf') and uses_boxes(node.arguments):
                fail('IR_BOX_REQUEST', 'Box values and effects are outside request targets.', node)
            if node.operation in ('context.request','context.lower_tf') and uses_tables(node.arguments):
                fail('IR_TABLE_REQUEST', 'Table values and effects are outside request targets.', node)
            if node.operation in ('context.request','context.lower_tf') and uses_linefills(node.arguments):
                fail('IR_LINEFILL_REQUEST', 'Linefill values and effects are outside request targets.', node)
            if node.operation in ('context.request','context.lower_tf') and uses_polylines(node.arguments):
                fail('IR_POLYLINE_REQUEST', 'Polyline values and effects are outside request targets.', node)
            if node.operation in LINEFILL_OPERATIONS:
                if namespace:
                    fail('IR_LINEFILL_FUNCTION', 'Linefill operations are outside the function profile.', node)
                if any(arg.origin == 'default' for arg in node.arguments):
                    fail('IR_LINEFILL_DEFAULT', 'All linefill arguments must be supplied by the source.', node)
            if node.operation in TABLE_OPERATIONS and namespace:
                fail('IR_TABLE_FUNCTION', 'Table effects are outside the function profile.', node)
            if node.operation in XLOC_OPERATIONS and namespace:
                fail('IR_XLOC_FUNCTION', 'Drawing effects are outside the function profile.', node)
            if node.operation in (*BOX_OPERATIONS, *BOX_BORDER_OPERATIONS, *BOX_TEXT_OPERATIONS) and namespace:
                fail('IR_BOX_FUNCTION', 'Box effects are outside the function profile.', node)
            if node.operation in BOX_OPERATIONS:
                try:
                    box_defaults(node, runtime.identity.language_version)
                except ValueError as error:
                    fail('IR_BOX_DEFAULT', str(error), node)
            if node.operation in LINE_OPERATIONS and node.operation not in (*XLOC_OPERATIONS, *POINT_OPERATIONS, *XLOC_ACCESS):
                if namespace:
                    fail('IR_LINE_FUNCTION', 'Line effects are outside the function profile.', node)
                if node.operation not in LINE_STYLE_OPERATIONS and any(arg.origin == 'default' for arg in node.arguments):
                    fail('IR_LINE_DEFAULT', 'All coordinates and IDs must be supplied by the source.', node)
            if node.operation in (*LABEL_OPERATIONS, *LABEL_STYLE_OPERATIONS, *LABEL_YLOC_OPERATIONS, *LABEL_TEXT_OPERATIONS) and namespace:
                fail('IR_LABEL_FUNCTION', 'Label effects are outside the function profile.', node)
            if node.operation in LABEL_OPERATIONS:
                try:
                    label_defaults(node)
                except ValueError as error:
                    fail('IR_LABEL_DEFAULT', str(error), node)
            if node.operation in ('context.request','context.lower_tf'):
                from packages.contracts.objects import private_request_function
                for i,arg in enumerate(node.arguments):
                    if i==2 and private_request_function(arg.expression,UserCallIR):continue
                    if uses_objects(arg):fail('IR_OBJECT_REQUEST','Requested objects must belong to a private scalar function.',node)
            contract = runtime.contracts.get(node.overload_id)
            if contract is None and runtime.identity.implementation_profile_id == HISTORICAL_PROFILE_ID:
                from packages.contracts.numeric_functions import recover_aggregate
                contract = recover_aggregate(node, runtime.identity.language_version)
            if not contract or any(getattr(node, name) != getattr(contract, name) for name in (
                "symbol_id", "assertion_id", "signature_sha256", "operation", "effects"
            )):
                fail("IR_CALL_CONTRACT", "Call differs from its admitted contract.", node)
            kernel = KERNELS.get(node.operation)
            if node.operation.startswith('swindow.'):
                from packages.contracts.dynamic_signals import validate_intrinsic as validate_signal_window
                try:validate_signal_window(node)
                except ValueError as error:fail('IR_SIGNAL_WINDOW_INPUT',str(error),node)
            if node.operation.startswith('window.'):
                from packages.contracts.dynamic_windows import validate_intrinsic as validate_window
                try:validate_window(node)
                except ValueError as error:fail('IR_WINDOW_INPUT',str(error),node)
            if node.operation.startswith('channel.'):
                from packages.contracts.channel_indicators import validate_call as validate_channel
                try:
                    validate_channel(node)
                except (ValueError, IndexError) as error:
                    fail('IR_CHANNEL_INPUT', str(error), node)
            if node.operation.startswith('trend.'):
                from packages.contracts.trend_indicators import validate_call as validate_trend
                try:
                    validate_trend(node)
                except (KeyError, ValueError, IndexError) as error:
                    fail('IR_TREND_INPUT', str(error), node)
            if node.operation in MOMENTUM_OPERATIONS:
                from packages.contracts.technical import validate_market_arguments
                slots = WPR_MARKET if node.operation == WPR else ()
                try:
                    validate_market_arguments(node.arguments, slots)
                    if any(arg.origin != 'source' for arg in node.arguments[len(slots):]):
                        raise ValueError('Oscillator parameters must come from the source.')
                except (ValueError, IndexError) as error:
                    fail('IR_MOMENTUM_INPUT', str(error), node)
            if node.operation in VOLUME_OPERATIONS:
                try:
                    validate_volume(node)
                except (ValueError, IndexError) as error:
                    fail('IR_VOLUME_INPUT', str(error), node)
            if node.operation in PIVOT_OPERATIONS:
                try:
                    validate_pivot(node)
                except (ValueError, IndexError) as error:
                    fail('IR_PIVOT_INPUT', str(error), node)
            if node.operation in LEVEL_OPERATIONS:
                try:
                    validate_pivot_levels(node)
                except (ValueError, IndexError) as error:
                    fail('IR_PIVOT_LEVEL_INPUT', str(error), node)
            from packages.contracts.trading_sessions import (
                OPERATIONS as SESSION_CALLS, OFFSET_OPERATIONS, validate_call as validate_session_call,
                validate_period_target,
            )
            if node.operation in (*SESSION_CALLS.values(), *OFFSET_OPERATIONS.values()):
                try:
                    validate_session_call(node, runtime.identity.language_version)
                except (ValueError, IndexError) as error:
                    fail('IR_SESSION_INPUT', str(error), node)
                validate_period_target(program, node)
            from packages.contracts.script_operations import HISTORY_RESERVE, reservation
            if node.operation==HISTORY_RESERVE:
                try:
                    if not top_level or not any(node is item for item in program.statements):
                        raise ValueError('max_bars_back requires a global statement.')
                    key,_,_=reservation(node)
                    if key in reserved_histories:
                        raise ValueError('Repeated max_bars_back declaration for one series.')
                    reserved_histories.add(key)
                except (ValueError,AttributeError) as error:
                    fail('IR_HISTORY_RESERVE',str(error),node)
            request=node.operation in ("context.request","context.lower_tf") and node.effects==("requests_context","reads_history")
            from packages.contracts.risk import OPERATIONS as RISK_OPERATIONS
            trading=node.operation in RISK_OPERATIONS or node.operation in ('simulation.strategy','simulation.strategy_lots','simulation.strategy_economics','simulation.strategy_intrabar','simulation.strategy_cycle','simulation.strategy_magnifier','simulation.entry','simulation.entry_pending','simulation.close','simulation.exit','simulation.cancel','simulation.cancel_all','simulation.exit_partial','simulation.close_partial','simulation.order','simulation.entry_group','simulation.exit_group','simulation.close_all','simulation.exit_extended')
            from packages.contracts.strategy_queries import OPERATIONS as TRADE_QUERIES
            trade_read=node.operation in ('trade.read',*TRADE_QUERIES) and node.effects==('reads_trading',)
            if (not request and not trading and not trade_read and node.operation not in (*POINT_OPERATIONS, *ALERT_OPERATIONS, *FOOTPRINT_CALLS)
                    and node.operation not in POLYLINE_OPERATIONS
                    and node.operation not in (*STYLED_POINT_LINES, STYLED_POINT_BOX, TEXT_POINT_BOX, STYLED_POINT_LABEL,
                                               VERTICAL_POINT_LABEL, TEXT_POINT_LABEL)
                    and (not kernel or node.effects != kernel.effects)):
                fail("IR_CAPABILITY", "Runtime operation/effects are unavailable.", node)
            if request and runtime.identity.implementation_profile_id!=HISTORICAL_PROFILE_ID:
                fail("IR_PROFILE","Context requests require historical execution.",node)
            if "updates_state" in node.effects and runtime.identity.implementation_profile_id != HISTORICAL_PROFILE_ID:
                fail("IR_PROFILE", "Stateful operations require historical execution.", node)
            if node.call_site_id != site_id("call", node.span, namespace) or node.call_site_id in sites:
                fail("IR_CALL_SITE", "Invalid or repeated call-site identity.", node)
            sites.add(node.call_site_id)
            if set(node.effects) & {"declaration", "emits_plot", "configures_risk"} and not top_level:
                fail("IR_EFFECT_POSITION", "Declarations and plot calls must be global.", node)
            if tuple(arg.parameter_id for arg in node.arguments) != contract.parameter_ids:
                fail("IR_PARAMETER_IDS", "Bound parameter sequence differs from its signature.", node)
            formatting = number_format_fields(node.overload_id)
            scaled = chart_scale.present(node.overload_id)
            base_call = unformatted_call(node)
            if drawing_limits.fields(node.overload_id):
                try:
                    validate_drawing_limits(node)
                except ValueError as error:
                    fail('IR_DRAWING_LIMITS', str(error), node)
            if visual_order.fields(node.overload_id):
                try:
                    validate_visual_order(node)
                except ValueError as error:
                    fail('IR_VISUAL_ORDER', str(error), node)
            if scaled:
                try:
                    resolve_chart_scale(node)
                except ValueError as error:
                    fail('IR_CHART_SCALE', str(error), node)
            if formatting:
                try:
                    if format_defaults is None:
                        format_defaults = number_format_values(program)
                    resolve_number_format(node, format_defaults)
                except ValueError as error:
                    fail('IR_NUMBER_FORMAT', str(error), node)
            display_call = has_display(node)
            if display_call:
                try:
                    validate_display_call(node)
                except ValueError as error:
                    fail('IR_VISUAL_DISPLAY', str(error), node)
            if node.operation in XLOC_OPERATIONS:
                try:
                    xloc_call(node, runtime.identity.language_version)
                except ValueError as error:
                    fail('IR_DRAWING_XLOC', str(error), node)
            if node.operation in XLOC_ACCESS:
                if namespace:
                    fail('IR_XLOC_FUNCTION', 'Drawing effects are outside the function profile.', node)
                try:
                    xloc_access_call(node, runtime.identity.language_version)
                except ValueError as error:
                    fail('IR_DRAWING_XLOC', str(error), node)
            if node.operation in LINE_STYLE_OPERATIONS:
                try:
                    line_style_call(node, runtime.identity.language_version)
                except ValueError as error:
                    fail('IR_LINE_STYLE_CALL', str(error), node)
            if node.operation in BOX_BORDER_OPERATIONS:
                try:
                    box_border_call(node, runtime.identity.language_version)
                except ValueError as error:
                    fail('IR_BOX_BORDER_CALL', str(error), node)
            if node.operation in BOX_TEXT_OPERATIONS:
                try:
                    box_text_call(node, runtime.identity.language_version)
                except ValueError as error:
                    fail('IR_BOX_TEXT_CALL', str(error), node)
            if node.operation in LABEL_STYLE_OPERATIONS:
                try:
                    label_style_call(node, runtime.identity.language_version)
                except ValueError as error:
                    fail('IR_LABEL_STYLE_CALL', str(error), node)
            if node.operation in LABEL_YLOC_OPERATIONS:
                try:
                    label_yloc_call(node, runtime.identity.language_version)
                except ValueError as error:
                    fail('IR_LABEL_YLOC_CALL', str(error), node)
            if node.operation in LABEL_TEXT_OPERATIONS:
                try:
                    label_text_call(node, runtime.identity.language_version)
                except ValueError as error:
                    fail('IR_LABEL_TEXT_CALL', str(error), node)
            if node.operation in POINT_OPERATIONS:
                if node.operation not in POINT_CALLS and namespace:
                    fail('IR_POINT_FUNCTION', 'Drawing effects are outside the function profile.', node)
                try:
                    point_call(node, runtime.identity.language_version)
                except ValueError as error:
                    fail('IR_POINT_CALL', str(error), node)
            if node.operation in POLYLINE_OPERATIONS:
                if namespace:
                    fail('IR_POLYLINE_FUNCTION', 'Polyline effects are outside the function profile.', node)
                try:
                    polyline_call(node, runtime.identity.language_version)
                except ValueError as error:
                    fail('IR_POLYLINE_CALL', str(error), node)
            if node.operation in TABLE_OPERATIONS:
                try:
                    table_call(node, runtime.identity.language_version)
                except ValueError as error:
                    fail('IR_TABLE_DEFAULT', str(error), node)
            if node.overload_id.startswith('overload.openpine.signals.'):
                from packages.contracts.signals import validate_intrinsic as validate_signal
                try:validate_signal(node,runtime.identity.language_version)
                except ValueError as error:fail('IR_SIGNAL_INPUT',str(error),node)
            from packages.contracts.numeric_functions import NEW_OPERATIONS as NEW_NUMERIC_OPERATIONS
            if node.operation in NEW_NUMERIC_OPERATIONS:
                from packages.contracts.numeric_functions import validate_call as validate_numeric
                # Existing literal-only catalogs retain their original ABI checks;
                # the captured ABI describes the full historical installation.
                if runtime.identity.implementation_profile_id==HISTORICAL_PROFILE_ID:
                    try:validate_numeric(node,runtime.identity.language_version)
                    except ValueError as error:fail('IR_NUMERIC_INPUT',str(error),node)
            if node.operation.startswith('scalar.'):
                from packages.contracts.scalar_functions import validate_call as validate_scalar
                try:validate_scalar(node,runtime.identity.language_version)
                except ValueError as error:fail('IR_SCALAR_INPUT',str(error),node)
            from packages.contracts.tick_price import FORMAT as TICK_FORMAT, ROUND as TICK_ROUNDING, validate_call as validate_tick
            if node.operation in (TICK_FORMAT, TICK_ROUNDING):
                try:validate_tick(node)
                except ValueError as error:fail('IR_TICK_PRICE_INPUT',str(error),node)
            from packages.contracts.string_format import OPERATION as STRING_FORMAT
            if node.operation == STRING_FORMAT and any(
                    arg.origin != 'source' or arg.source_index != index for index, arg in enumerate(node.arguments)):
                fail('IR_STRING_FORMAT_INPUT', 'Format arguments must come from source in positional order.', node)
            from packages.contracts.time_format import OPERATION as TIME_FORMAT, validate_defaults as time_format_defaults
            if node.operation == TIME_FORMAT:
                try:
                    time_format_defaults(node)
                except ValueError as error:
                    fail('IR_TIME_FORMAT_DEFAULT', str(error), node)
            if node.operation == 'ticker.standard' and node.arguments[0].origin == 'default':
                symbol = node.arguments[0].expression
                if (not isinstance(symbol, ReferenceIR) or symbol.contract.slot != 'environment.syminfo.tickerid'
                        or node.value_type != ValueType('string', 'simple')):
                    fail('IR_TICKER_DEFAULT', 'Expected the chart symbol as the default ticker.', node)
            from packages.contracts.calendar_zones import TIMESTAMP as ZONED_TIMESTAMP, UTC_TIMESTAMP, ZONED_PARTS, validate_arguments as validate_calendar_arguments
            if node.operation in (*ZONED_PARTS.values(), ZONED_TIMESTAMP, UTC_TIMESTAMP):
                try:
                    validate_calendar_arguments(node, runtime.identity.language_version)
                except ValueError as error:
                    fail('IR_CALENDAR_DEFAULT', str(error), node)
            if node.operation.startswith('markers.'):
                from packages.contracts.markers import validate_call as validate_marker
                try:validate_marker(base_call,runtime.identity.language_version)
                except ValueError as error:fail('IR_VISUAL_INPUT',str(error),node)
            if node.operation.startswith('ohlc.'):
                from packages.contracts.visual_ohlc import validate_call as validate_ohlc
                try:validate_ohlc(base_call,runtime.identity.language_version)
                except ValueError as error:fail('IR_VISUAL_INPUT',str(error),node)
            if node.operation.startswith('bands.'):
                from packages.contracts.bands import validate_call as validate_band
                try:validate_band(base_call,runtime.identity.language_version)
                except ValueError as error:fail('IR_VISUAL_INPUT',str(error),node)
            if node.operation.startswith('colors.'):
                from packages.contracts.colors import validate_call as validate_color
                try:validate_color(base_call,runtime.identity.language_version)
                except ValueError as error:fail('IR_COLOR_INPUT',str(error),node)
            if node.overload_id.startswith('overload.openpine.technical.'):
                from packages.contracts.technical import validate_intrinsic
                try:validate_intrinsic(node,runtime.identity.language_version)
                except ValueError as error:fail('IR_TECHNICAL_INPUT',str(error),node)
            for arg in node.arguments:
                if arg.origin not in ("source", "default") or (arg.origin == "default" and arg.source_index is not None):
                    fail("IR_ARGUMENT_ORIGIN", "Invalid argument origin.", node)
            if node.operation in FOOTPRINT_CALLS:
                from packages.contracts.footprint import DEFAULTS, REQUEST
                for (name,_), argument in zip(FOOTPRINT_CALLS[node.operation][0],node.arguments,strict=True):
                    if argument.origin == 'default' and (
                        node.operation != REQUEST or name not in DEFAULTS
                        or not isinstance(argument.expression,LiteralIR)
                        or type(argument.expression.value) is not float or argument.expression.value != DEFAULTS[name]):
                        fail('IR_FOOTPRINT_DEFAULT','Footprint argument default differs from its admitted contract.',node)
            indices = [arg.source_index for arg in node.arguments if arg.origin == "source"]
            if any(type(item) is not int for item in indices) or sorted(indices) != list(range(len(indices))):
                fail("IR_EVALUATION_ORDER", "Invalid source argument positions.", node)
            order = tuple(sorted(range(len(node.arguments)), key=lambda i: (node.arguments[i].origin == "default",
                node.arguments[i].source_index if node.arguments[i].source_index is not None else i)))
            if node.evaluation_order != order:
                fail("IR_EVALUATION_ORDER", "Argument evaluation order has changed.", node)
            alert_fields = fill_alert_fields(node) if node.operation in EXIT_OPERATIONS else ()
            nullable_fields = tuple(index for index, name in enumerate(alert_fields, len(node.arguments)-len(alert_fields))
                                    if name in OPTIONAL_MESSAGES)
            comment_end=len(node.arguments)-len(fill_alert_fields(node))
            nullable_fields+=tuple(range(comment_end-len(comment_fields(node)),comment_end))
            for position, arg in enumerate(node.arguments):
                if display_call and position == display_position(node):
                    try:
                        resolve_display(arg.expression, display_inputs, display_nodes)
                    except ValueError as error:
                        fail('IR_VISUAL_DISPLAY', str(error), node)
                visit(arg.expression, scopes, depth + 1, scale_allowed=scaled and position == chart_scale_position(node),
                      fill_message_na=position in nullable_fields or node.operation=='cast.string')
                display_nodes.clear()
                value_type = arg.expression.value_type
                if value_type.base not in contract.parameter_types[position] or QUALIFIERS.index(value_type.qualifier) > QUALIFIERS.index(contract.qualifier_limits[position]):
                    fail("IR_ARGUMENT_TYPE", "Incompatible bound argument type.", node)
            try:
                expected = call_type(contract, [a.expression.value_type for a in node.arguments])
            except ValueError:
                fail("IR_RESULT_TYPE", "Call arguments do not satisfy its result rule.", node)
            if node.value_type != expected:
                fail("IR_RESULT_TYPE", "Call result type differs from its contract.", node)
        else:
            fail("IR_NODE", "Unknown expression node.", node)

    def statements(nodes, scopes, scope_id="scope:root", depth=0):
        nonlocal allowed_input
        for node in nodes:
            if isinstance(node,UnpackIR):
                limit(node,depth);visit(node.expression,scopes,depth+1)
                typ=node.expression.value_type
                if not isinstance(typ,TupleType) or len(node.bindings)!=len(typ.elements):fail('IR_UNPACK','Unpack arity differs.',node)
                for binding,item in zip(node.bindings,typ.elements,strict=True):
                    if binding is None:continue
                    if (bindings.get(binding.binding_id)!=binding or binding.mode!='bar' or binding.name=='_'
                            or binding.namespace!=namespace or binding.scope_id!=scope_id or binding.binding_id in declarations or binding.name in scopes[-1]
                            or binding.value_type.base!=item.base or QUALIFIERS.index(item.qualifier)>QUALIFIERS.index(binding.value_type.qualifier)):
                        fail('IR_UNPACK','Invalid tuple declaration.',node)
                    declarations.add(binding.binding_id);scopes[-1][binding.name]=binding
            elif isinstance(node, StoreIR):
                limit(node, depth)
                binding = bindings.get(node.binding.binding_id)
                if binding != node.binding or type(node.declaration) is not bool:
                    fail("IR_STORE", "Store differs from its variable contract.", node)
                if binding.mode in ("parameter", "counter") or (namespace and binding.namespace != namespace):
                    fail("IR_FUNCTION_WRITE", "Function cannot write parameters or globals.", node)
                previous_input=allowed_input
                input_node=node.expression
                while isinstance(input_node,ConvertIR):input_node=input_node.operand
                allowed_input=(binding,input_node) if node.declaration and scope_id=='scope:root' and isinstance(input_node,InputIR) else None
                try:visit(node.expression, scopes, depth + 1, bool(scope_id=='scope:root' and binding.mode=='bar' and node.declaration and isinstance(node.expression,CallIR) and node.expression.operation in ('bands.plot','bands.hline')))
                finally:allowed_input=previous_input
                if node.expression.value_type.base != binding.value_type.base or QUALIFIERS.index(node.expression.value_type.qualifier) > QUALIFIERS.index(binding.value_type.qualifier):
                    fail("IR_STORE_TYPE", "Store value is incompatible with its variable.", node)
                if node.declaration:
                    if binding.namespace != namespace or binding.binding_id in declarations or binding.scope_id != scope_id or binding.name in scopes[-1]:
                        fail("IR_DECLARATION", "Duplicate or misplaced variable declaration.", node)
                    declarations.add(binding.binding_id)
                    scopes[-1][binding.name] = binding
                elif owner(binding, scopes) != binding or binding.value_type.qualifier != "series":
                    fail("IR_VARIABLE_SCOPE", "Assignment does not target the nearest mutable owner.", node)
            elif isinstance(node, IfIR):
                limit(node, depth)
                visit(node.condition, scopes, depth + 1)
                if node.condition.value_type.base != "bool" or not node.body:
                    fail("IR_IF", "Invalid condition or empty if body.", node)
                statements(node.body, [*scopes, {}], branch_scope(node.span, "then", namespace), depth + 1)
                statements(node.otherwise, [*scopes, {}], branch_scope(node.span, "else", namespace), depth + 1)
            elif isinstance(node, CallIR):
                visit(node, scopes, depth + 1, scope_id == "scope:root")
            elif isinstance(node, EvaluateIR):
                limit(node, depth)
                visit(node.expression, scopes, depth + 1)
            elif isinstance(node, LoopControlIR):
                limit(node, depth)
                if node.action not in ('break', 'continue') or not loop_stack or node.loop_id != loop_stack[-1]:
                    fail('IR_LOOP_CONTROL', 'Control must target the nearest loop in this function.', node)
            else:
                fail("IR_STATEMENT", "Unknown statement node.", node)

    for t in getattr(program, 'object_types', ()):
        for f in t.fields:visit(f.default,[],0)
    statements(program.statements, [root_scope])
    if declarations != bindings.keys():
        fail("IR_BINDINGS", "Variable table and declarations differ.")
    from packages.contracts.bands import OUTPUTS
    has_outputs=any(isinstance(n.expression if isinstance(n,StoreIR) else n,CallIR) and (n.expression if isinstance(n,StoreIR) else n).operation in OUTPUTS for n in program.statements)
    strategy=bool(program.statements and isinstance(program.statements[0],CallIR) and program.statements[0].operation in STRATEGY_DECLARATIONS)
    has_outputs = (has_outputs or labels and uses_labels(program.statements, calls_only=True)
                   or lines and uses_lines(program.statements, calls_only=True)
                   or boxes and uses_boxes(program.statements, calls_only=True)
                   or tables and uses_tables(program.statements, calls_only=True)
                   or linefills and uses_linefills(program.statements, calls_only=True)
                   or polylines and uses_polylines(program.statements, calls_only=True))
    if not program.statements or not isinstance(program.statements[0], CallIR) or program.statements[0].operation not in ("harness.indicator",'simulation.strategy','simulation.strategy_lots','simulation.strategy_economics','simulation.strategy_intrabar','simulation.strategy_cycle','simulation.strategy_magnifier') or sum(
        isinstance(node, CallIR) and node.operation in ("harness.indicator",'simulation.strategy','simulation.strategy_lots','simulation.strategy_economics','simulation.strategy_intrabar','simulation.strategy_cycle','simulation.strategy_magnifier') for node in program.statements
    ) != 1 or not strategy and not expression and not has_outputs:
        fail("IR_PROGRAM_SHAPE", "One declaration followed by global output is required.")
    if expression and (not isinstance(program.statements[-1],EvaluateIR) or program.statements[-1].expression.value_type.base not in ('int','float','bool','tuple')):
        fail('IR_PROGRAM_SHAPE','Private expression requires a final numeric/bool evaluation.')
