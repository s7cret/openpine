"""Closed rectangular collections on the shared reference heap."""
from dataclasses import fields,is_dataclass
from .model import ValueType
from .drawings import BASES as DRAWING_BASES
from .wire import read_json,digest

PROFILE='openpine.matrices.1'
NUMERIC_PREDICATES = ('is_zero', 'is_binary', 'is_identity', 'is_diagonal', 'is_antidiagonal', 'is_triangular', 'is_symmetric', 'is_antisymmetric', 'is_stochastic')
PREDICATES = ('is_square', *NUMERIC_PREDICATES)
ARITHMETIC = ('sum','diff','mult','kron','pow')
NUMERIC_STATISTICS = ('min','max','avg','median','mode','trace','det','rank')
OPERATIONS=('new','get','set','fill','rows','columns','elements_count','copy','row','col','add_row','add_col','remove_row','remove_col','swap_rows','swap_columns','reshape','transpose','submatrix','concat','reverse','sort','inv','pinv','eigenvalues','eigenvectors','is_na',*NUMERIC_STATISTICS,*ARITHMETIC,*PREDICATES)
MAX_DIMENSION = (1 << 63) - 1

def element(base):return base[7:] if type(base) is str and base.startswith('matrix.') else None
def base(element):return 'matrix.'+element
def is_matrix(value):
    t=element(value)
    if t is None:return False
    from .arrays import ELEMENTS
    from .objects import is_object
    from .enums import is_enum
    return t in (*ELEMENTS, 'color', *DRAWING_BASES) or is_object(t) or is_enum(t)

def uses_matrices(value):
    from .model import ObjectFieldContract
    if isinstance(value,ObjectFieldContract) and (is_matrix(value.base)):return True
    from .model import MatrixIR,ParameterContract
    if isinstance(value,ParameterContract) and (is_matrix(value.annotation) or type(value.annotation) is str and value.annotation.startswith('matrix<')):return True
    if isinstance(value,MatrixIR) or isinstance(value,ValueType) and is_matrix(value.base):return True
    if is_dataclass(value):return any(uses_matrices(getattr(value,f.name)) for f in fields(value))
    return type(value) is tuple and any(map(uses_matrices,value))

def signature(op,version=6,t=None):
    """Parameter name, type family and closed default (None means required)."""
    if op=='new':return (('rows','int','zero'),('columns','int','zero'),('initial_value','element','missing'))
    if op=='pow':return (('id','matrix',None),('power','int',None))
    if op in ARITHMETIC:return (('id1','matrix',None),('id2','operand',None))
    if op=='concat':return (('id1','matrix',None),('id2','matrix',None))
    first=(('id','matrix',None),)
    if op=='submatrix':return first+(('from_row','int','zero'),('to_row','int','rows'),('from_column','int','zero'),('to_column','int','columns'))
    if op=='sort':
        from .objects import is_object
        specs=first+(('column','int','zero'),('order','sort_order','ascending'))
        return specs+(('sort_field','selector','zero'),) if t and is_object(t) and version==6 else specs
    rest={'get':(('row','int',None),('column','int',None)),
        'set':(('row','int',None),('column','int',None),('value','element',None)),
        'fill':(('value','element',None),('from_row','int','zero'),('to_row','int','rows'),('from_column','int','zero'),('to_column','int','columns')),
        'row':(('row','int',None),),'col':(('column','int',None),),
        'add_row':(('row','int','rows'),('array_id','array','array_missing')),
        'add_col':(('column','int','columns'),('array_id','array','array_missing')),
        'remove_row':(('row','int','last_row'),),'remove_col':(('column','int','last_column'),),
        'swap_rows':(('row1','int',None),('row2','int',None)),
        'swap_columns':(('column1','int',None),('column2','int',None)),
        'reshape':(('rows','int',None),('columns','int',None))}
    return first+rest.get(op,())

def argument_type(kind,t):
    if kind in ('operand','selector'):return None
    if kind=='sort_order':return kind
    from .arrays import array_base
    return base(t) if kind=='matrix' else array_base(t) if kind=='array' else t if kind=='element' else 'int'


def matches_argument(kind, element_type, supplied_type):
    if kind in ('operand', 'selector'):
        return True
    if kind == 'array' and element_type in DRAWING_BASES and supplied_type == 'array.' + element_type:
        return True
    return supplied_type == argument_type(kind, element_type)


def result_type(op,t,operand=None):
    if op in ARITHMETIC:
        if op=='pow':
            if t not in ('int','float') or operand!='int':raise ValueError('Matrix power requires a numeric matrix and an integer exponent.')
            return ValueType(base(t),'series')
        if op=='kron' and operand not in ('matrix.int','matrix.float'):
            raise ValueError('Kronecker product requires two numeric matrices.')
        vector = operand in ('array.int','array.float')
        if t not in ('int','float') or not (operand in ('int','float','matrix.int','matrix.float') or vector and op == 'mult'):
            raise ValueError('Expected a numeric scalar or matrix, or a vector for multiplication.')
        numeric = 'float' if t == 'float' or operand.split('.')[-1] == 'float' else 'int'
        return ValueType(('array.' if vector else 'matrix.') + numeric,'series')
    if op in ('inv','pinv','eigenvalues','eigenvectors'):
        if t not in ('int','float'):raise ValueError('Expected a numeric matrix.')
        if op=='eigenvalues':return ValueType('array.'+t,'series')
        return ValueType(base(t),'series')
    if op in PREDICATES:
        if op in NUMERIC_PREDICATES and t not in ('int','float'):
            raise ValueError('Expected a numeric matrix for this predicate.')
        return ValueType('bool','series')
    if op in NUMERIC_STATISTICS:return ValueType('int' if op=='rank' else t,'series')
    from .arrays import array_base
    result=base(t) if op in ('new','copy','transpose','submatrix','concat') else t if op=='get' else array_base(t) if op in ('row','col','remove_row','remove_col') else 'int' if op in ('rows','columns','elements_count') else 'bool' if op=='is_na' else 'void'
    return ValueType(result,'const' if result=='void' else 'series')

def wider_result(operation, original):
    """Additional pinned float results for fresh matrices and vectors only."""
    if operation not in (*ARITHMETIC, 'inv', 'pinv', 'eigenvalues', 'eigenvectors'):
        return None
    if original == ValueType('matrix.int', 'series'):
        return ValueType('matrix.float', 'series')
    if original == ValueType('array.int', 'series'):
        return ValueType('array.float', 'series')
    return None


def integer_scalar_result(node):
    """Only these three matrix<int> signatures admit a float scalar."""
    return (node.operation in ('sum', 'diff', 'mult') and node.element == 'int'
            and node.arguments[1].expression.value_type.base == 'float')


def validate(node,version,nominal,object_types=()):
    from .model import NAIR,LiteralIR
    from .objects import is_object
    from .enums import is_enum
    if version<5 or node.operation not in OPERATIONS or not is_matrix(base(node.element)):raise ValueError('Unavailable matrix operation/type/version.')
    if (is_object(node.element) or is_enum(node.element)) and node.element not in nominal:raise ValueError('Foreign matrix nominal type.')
    if node.operation in NUMERIC_STATISTICS and node.element not in ('int','float'):
        raise ValueError('Matrix statistics require numeric elements.')
    if node.operation=='sort':
        from .array_order import available,field_layout
        if not available('sort',version,node.element):raise ValueError('Unsupported matrix sort element.')
    specs=signature(node.operation,version,node.element)
    if len(node.arguments)!=len(specs):raise ValueError('Matrix arity differs.')
    operand = node.arguments[1].expression.value_type.base if node.operation in ARITHMETIC else None
    source=[];defaults=[]
    for i,(a,(name,kind,default)) in enumerate(zip(node.arguments,specs,strict=True)):
        if kind=='selector':
            e=a.expression
            if type(e) is not LiteralIR or e.value_type!=ValueType('int' if type(e.value) is int else 'string'):raise ValueError('Expected a const matrix field selector.')
            field_layout(node.element,e.value,object_types)
        if a.parameter_id!=name or not matches_argument(kind,node.element,a.expression.value_type.base):raise ValueError('Matrix parameter/type differs.')
        if a.origin=='source' and type(a.source_index) is int:source.append((a.source_index,i))
        elif a.origin=='default' and a.source_index is None and default is not None:
            e=a.expression
            if default=='zero':valid=type(e) is LiteralIR and type(e.value) is int and e.value==0 and e.value_type==ValueType('int')
            elif default=='ascending':valid=type(e) is LiteralIR and e.value_type==ValueType('sort_order') and e.value=='ascending'
            elif default=='missing' and node.element=='bool' and version==6:valid=type(e) is LiteralIR and e.value is False and e.value_type==ValueType('bool')
            else:valid=type(e) is NAIR
            if not valid:raise ValueError('Forged matrix default.')
            defaults.append(i)
        else:raise ValueError('Matrix argument provenance differs.')
    if sorted(i for i,_ in source)!=list(range(len(source))) or node.evaluation_order!=tuple(i for _,i in sorted(source))+tuple(defaults):raise ValueError('Matrix argument order differs.')
    original = result_type(node.operation,node.element,operand)
    if (node.value_type != original and node.value_type != wider_result(node.operation, original)
            and not (node.value_type == ValueType('matrix.int', 'series') and integer_scalar_result(node))):
        raise ValueError('Matrix result type differs.')

def policy(v):
    from .footprint import TYPES
    return {'profile_id':PROFILE if v>=5 else None,'available':v>=5,'language_version':v,'elements':['int','float','bool','string','color','enum','flat_udt','chart.point',*DRAWING_BASES,*(TYPES if v==6 else ())] if v>=5 else [],
        'operations':list(OPERATIONS) if v>=5 else [],'methods':v>=5,'max_elements':100000,'max_dimension':MAX_DIMENSION if v>=5 else 100000,
        'indices':'defined_nonnegative_in_both_versions','empty_shape':'zero_dimensions_retained;only_0x0_infers_opposite_dimension_on_insert',
        'defaults':'new_0_0_typed_missing;bool_v6_false;insert_at_end;remove_last;fill_full_extent;omitted_array_fills_missing',
        'copies':'independent_shape_and_slots;shallow_object_and_drawing_aliases','iteration':'row_count_and_shape_at_entry;independent_row_copy_read_before_iteration;shape_change_fails_next_iteration',
        'storage':'shared_heap;row_major_dense_buffer;matrix_to_flat_record_edges;no_cycles',
        'mutation':'full_buffer_staging;remove_and_returned_array_preflight_together;atomic_publication;existing_limits',
        'checkpoint':'typed-ir.18;runtime-state.11;array-heap.4;packed_udt_ids;legacy_programs_unchanged',
        'excluded':['drawing_matrices_in_varip','nested_collections','reference_udt_fields'],
        'external_execution_verified':False,'limits_increased':v>=5,'heap_limits_increased':False}

def admit(root,snapshot,v):
    value=read_json(root/'spec/matrices-profile.json')
    if value.get('schema_version')!='openpine.matrices-spec.1' or value['source_lock_sha256']!=digest(snapshot.lock) or value['versions'][str(v)]!={'policy':policy(v),'reference_sha256':digest(snapshot.references[v])}:raise ValueError('Matrix profile differs from pinned evidence.')
