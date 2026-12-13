"""Closed array ABI and the bounded, versioned reference-object profile."""

from dataclasses import fields, is_dataclass
from .model import ValueType, ArrayIR, ForInIR, NAIR, LiteralIR
from .drawing_objects import (MUTABLE_OPERATIONS, MUTABLE_TYPES, READ_OPERATIONS,
                              drawing_array_version, is_drawing_array)
from .drawings import BASES as DRAWING_BASES, MUTABLE_ARRAY_PREFIX

ELEMENTS = ('int', 'float', 'bool', 'string')
ARRAY_FROM_WIDE_ARITY = 4000
ARRAY_BASES = tuple('array.' + element for element in (*ELEMENTS,'color'))
KNOWN_ARRAY_BASES = (*ARRAY_BASES, *MUTABLE_TYPES)


def array_base(element):
    mutable = MUTABLE_ARRAY_PREFIX + element
    return mutable if mutable in MUTABLE_TYPES else 'array.' + element


def array_from_max_arity(version, element):
    if version < 4:
        return 0
    return ARRAY_FROM_WIDE_ARITY if element in ('int', 'float', 'bool', 'color') else 999


def array_element(base):
    return base.removeprefix(MUTABLE_ARRAY_PREFIX) if base in MUTABLE_TYPES else base.removeprefix('array.')


def is_array(base):
    from .object_arrays import is_object_array
    from .enums import is_enum_array
    return base in KNOWN_ARRAY_BASES or is_drawing_array(base) or is_object_array(base) or is_enum_array(base)
BASE_OPERATIONS = ('new', 'from', 'size', 'get', 'set', 'push', 'pop', 'shift',
              'unshift', 'clear', 'copy', 'sum', 'avg', 'min', 'max', 'is_na')
from .array_operations import OPERATIONS as ADDITIONAL_OPERATIONS
from .array_order import OPERATIONS as ORDER_OPERATIONS
DISPERSION=('range','variance','stdev','standardize')
PERCENTILES = ('percentile_nearest_rank', 'percentile_linear_interpolation')
RANKED_STATISTICS = ('median', 'mode', *PERCENTILES, 'percentrank')


def ranked_since(operation):
    return 4 if operation in ('median', 'mode') else 5


V5_REDUCTIONS = ('abs', 'every', 'some')
ESTIMATES=('variance','stdev')
OPERATIONS=(*BASE_OPERATIONS,*ADDITIONAL_OPERATIONS,*ORDER_OPERATIONS,*DISPERSION,*RANKED_STATISTICS,*V5_REDUCTIONS,"covariance","slice","first","last","join")
MAX_LENGTH = 100000
MAX_OBJECTS = 100000
MAX_CELLS = 1000000
MAX_STRING_BYTES = 16 * 1024 * 1024


def array_policy(version):
    return {'available': version >= 4, 'for_in': version >= 5,
        'generic_syntax': version >= 5, 'negative_indices': version == 6,
        'elements': list(ELEMENTS), 'assignment': 'reference', 'copy': 'independent',
        'reference_qualifier': 'series', 'history': 'past_object_id_not_value_snapshot',
        'for_in_collection': 'evaluated_once', 'for_in_size': 'before_each_iteration',
        'for_in_targets': 'immutable_local_value_or_index_value',
        'missing_bool_element': 'false' if version == 6 else 'na',
        'statistics': 'ignore_na_empty_or_all_na_returns_na',
        'sum_result': 'element_type', 'avg_result': 'float', 'min_max': 'first_rank_only',
        'from_arity': [1, 32], 'max_length': MAX_LENGTH, 'max_objects': MAX_OBJECTS,
        'max_cells': MAX_CELLS, 'max_string_bytes': MAX_STRING_BYTES,
        'gc': 'completed_bar_persistent_and_history_roots',
        'preview': 'copy_on_write_objects', 'checkpoint': 'closed_heap_and_typed_references',
        'external_execution_verified': False}


def array_apis(version):
    if version < 4:return []
    result = [{'name':'array.new_' + element,'operation':'new','element':element,
        'parameters':['size','initial_value'],'size_optional':version >= 5} for element in ELEMENTS]
    if version >= 5:result.append({'name':'array.new<type>','operation':'new','elements':list(ELEMENTS),
        'parameters':['size','initial_value'],'size_optional':True})
    result.append({'name':'array.from','operation':'from','arity':[1,32],'element_inference':'homogeneous_with_int_float_promotion'})
    for op in BASE_OPERATIONS:
        if op in ('new','from'):continue
        result.append({'name':'na' if op == 'is_na' else 'array.'+op,'operation':op,
            'parameters':list(parameters(op)), 'elements':['int','float'] if op in ('sum','avg','min','max') else list(ELEMENTS)})
    return result


def uses_arrays(value):
    from .maps import is_map
    from .matrices import is_matrix
    from .model import ObjectFieldContract
    if isinstance(value,ObjectFieldContract) and (is_array(value.base) or is_map(value.base) or is_matrix(value.base)):return True
    from .matrices import is_matrix
    from .maps import is_map
    from .model import MapIR,MatrixIR,ParameterContract
    if isinstance(value,MatrixIR) or isinstance(value,ValueType) and is_matrix(value.base):return True
    if isinstance(value,ParameterContract) and is_matrix(value.annotation):return True
    if isinstance(value,ParameterContract) and is_map(value.annotation):return True
    if isinstance(value,MapIR) or isinstance(value,ValueType) and is_map(value.base):return True
    if isinstance(value, (ArrayIR, ForInIR)): return True
    if isinstance(value, ValueType) and is_array(value.base): return True
    if is_dataclass(value): return any(uses_arrays(getattr(value, f.name)) for f in fields(value))
    return type(value) is tuple and any(map(uses_arrays, value))


def parameters(operation, arity=0, *, version=6):
    if operation == 'covariance':
        return ('id1','id2','biased') if version >= 5 else ('id1','id2')
    if operation in PERCENTILES:return ('id','percentage')
    if operation == 'percentrank':return ('id','index')
    if operation in ESTIMATES and version>=5:return ('id','biased')
    if operation=='split':return ('string','separator')
    if operation=='join':return ('id','separator')
    if operation in ADDITIONAL_OPERATIONS:
        from .array_operations import parameters as extra_parameters
        return extra_parameters(operation)
    if operation == 'slice':return ('id','index_from','index_to')
    if operation == 'from': return tuple(f'arg{i}' for i in range(arity))
    if operation == 'new': return ('size', 'initial_value')
    if operation == 'get': return ('id', 'index')
    if operation == 'set': return ('id', 'index', 'value')
    if operation in ('push', 'unshift'): return ('id', 'value')
    return ('id',)


def result_type(operation, element, *, version=4):
    if operation == 'covariance':return ValueType('float','series')
    if operation in ('every','some'):return ValueType('bool','series')
    if operation in ('abs','standardize'):return ValueType(array_base(element),'series')
    if operation=='split':return ValueType('array.string','series')
    if operation=='join':return ValueType('string','series')
    if operation in ADDITIONAL_OPERATIONS:
        from .array_operations import result_type as extra_result
        return extra_result(operation,element)
    if operation in ('new', 'from', 'copy', 'slice'): return ValueType(array_base(element), 'series')
    if operation in ('set', 'push', 'unshift', 'clear'): return ValueType('void')
    if operation == 'size': return ValueType('int', 'series')
    if operation == 'is_na': return ValueType('bool', 'series')
    base = 'float' if operation == 'avg' and version < 5 else element
    return ValueType(base, 'series')


def validate_operation(node, version, object_types=(), layouts=()):
    """Recompute the complete ABI; saved IR cannot choose arbitrary effects/types."""
    from .objects import is_object
    from .enums import is_enum
    from .chart_points import BASE as POINT, POINT_ARRAY_OPS
    if node.element == POINT and node.operation not in POINT_ARRAY_OPS:
        raise ValueError('Operation is outside the chart.point array profile.')
    drawing = node.element in DRAWING_BASES
    op, element, args = node.operation, node.element, node.arguments
    array_type = array_base(element)
    inventory = drawing and args and is_drawing_array(args[0].expression.value_type.base)
    if inventory:
        if version < 5 or op not in READ_OPERATIONS and not (version == 6 and op == 'is_na'):
            raise ValueError('Drawing inventories allow only element reads and search in Pine v5/v6.')
        array_type = 'array.' + element
    elif drawing and (array_type not in MUTABLE_TYPES or version < drawing_array_version(element) or op not in MUTABLE_OPERATIONS):
        raise ValueError('Operation or version is outside the mutable drawing array profile.')
    if op in ('first', 'last') and version < 5:
        raise ValueError('First/last require Pine v5 or v6.')
    if node.operation in ORDER_OPERATIONS or node.operation in ('min','max') and len(node.arguments)>1:
        from .array_order import validate
        return validate(node,version,layouts)
    nominal=is_object(node.element)
    if version < 4 or node.operation not in (*OPERATIONS,'split') or node.element not in (*ELEMENTS,'color') and not drawing and not ((nominal or is_enum(node.element)) and version>=5 and node.element in object_types):
        raise ValueError('Array operation/version/element is unavailable.')
    if op in V5_REDUCTIONS and version < 5:
        raise ValueError('This array operation requires Pine v5 or later.')
    if op in ('every','some') and element not in ('bool','int','float'):
        raise ValueError('Array predicate requires numeric or bool elements.')
    if op in RANKED_STATISTICS and version < ranked_since(op):
        raise ValueError('Unsupported version for ranked array statistic.')
    if op == 'from' and not 1 <= len(args) <= array_from_max_arity(version, element):
        raise ValueError('Array.from arity exceeds the versioned element limit.')
    if op=='split' and element!='string' or op=='join' and element not in ('string','int','float'):
        raise ValueError('Invalid split/join array element type.')
    names = parameters(op, len(args),version=version)
    if len(args) != len(names) or tuple(a.parameter_id for a in args) != names:
        raise ValueError('Array parameters differ from the closed signature.')
    if any(a.origin not in ('source', 'default') or a.origin == 'default' and a.source_index is not None for a in args):
        raise ValueError('Invalid array argument origin.')
    indices = [a.source_index for a in args if a.origin == 'source']
    if any(type(i) is not int for i in indices) or sorted(indices) != list(range(len(indices))):
        raise ValueError('Invalid array source order.')
    order = tuple(sorted(range(len(args)), key=lambda i: (args[i].origin == 'default',
        args[i].source_index if args[i].source_index is not None else i)))
    if any(type(i) is not int for i in node.evaluation_order) or node.evaluation_order != order: raise ValueError('Array argument order differs.')
    if op in (*ESTIMATES,'covariance'):
        for arg in args:
            if arg.origin=='default' and not (arg.parameter_id=='biased' and version>=5 and
                isinstance(arg.expression,LiteralIR) and arg.expression.value is True and arg.expression.value_type==ValueType('bool')):
                raise ValueError('Invalid array estimator default.')
    elif op not in ('new','fill') and any(a.origin != 'source' for a in args): raise ValueError('Unexpected array argument default.')
    if op=='fill':
        from .array_operations import valid_default
        if any(a.origin=='default' and not valid_default(op,i,a.expression) for i,a in enumerate(args)):
            raise ValueError('Invalid closed array fill default.')
    if op == 'new':
        for index, arg in enumerate(args):
            if arg.origin != 'default':continue
            expected = (isinstance(arg.expression, LiteralIR) and arg.expression.value_type == ValueType('int') and type(arg.expression.value) is int and arg.expression.value == 0) if index == 0 else (
                isinstance(arg.expression, LiteralIR) and arg.expression.value_type == ValueType('bool') and arg.expression.value is False if element == 'bool' and version == 6 else
                isinstance(arg.expression, NAIR) and arg.expression.value_type == ValueType(element,'series' if nominal or drawing else 'const'))
            if not expected:raise ValueError('Array constructor default differs from its versioned signature.')
    if op in ADDITIONAL_OPERATIONS:
        from .array_operations import argument_types
        types=argument_types(op,element,array_type)
        if op == 'concat' and drawing and args[1].expression.value_type.base == 'array.' + element:
            types = (array_type, 'array.' + element)
    elif op == 'new': types = ('int', element)
    elif op == 'covariance':
        second = args[1].expression.value_type.base
        if second not in ('array.float','array.int'):
            raise ValueError('Covariance requires two numeric arrays.')
        types = (array_type, second, 'bool')[:len(names)]
    elif op in PERCENTILES: types = (array_type,'float')
    elif op == 'percentrank': types = (array_type,'int')
    elif op in ESTIMATES and version>=5: types = (array_type,'bool')
    elif op == 'from': types = (element,) * len(args)
    elif op == 'split': types = ('string','string')
    elif op == 'join': types = (array_type,'string')
    elif op == 'slice': types = (array_type,'int','int')
    elif op == 'get': types = (array_type, 'int')
    elif op == 'set': types = (array_type, 'int', element)
    elif op in ('push', 'unshift'): types = (array_type, element)
    elif op == 'is_na' and element == 'string' and args[0].expression.value_type.base == 'string':types = ('string',)
    else: types = (array_type,)
    if tuple(a.expression.value_type.base for a in args) != types:
        raise ValueError('Array element/argument types differ.')
    if op in ('sum', 'avg', 'min', 'max', 'abs', 'covariance',*DISPERSION,*RANKED_STATISTICS) and element not in ('int', 'float'):
        raise ValueError('Array statistics require numeric elements.')
    if (node.value_type != result_type(op, element, version=version)
            and not (op == 'avg' and version == 4 and element == 'int'
                     and node.value_type == ValueType('int', 'series'))):
        raise ValueError('Array result type differs.')
