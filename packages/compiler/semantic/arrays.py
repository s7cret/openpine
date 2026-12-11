"""Bind the finite array intrinsic family; evaluate source arguments only once."""

from packages.contracts import ValueType
from packages.contracts.arrays import V5_REDUCTIONS, RANKED_STATISTICS, ranked_since, DISPERSION,ELEMENTS, OPERATIONS, array_base, array_element, array_from_max_arity, parameters, result_type,is_array
from packages.contracts.objects import is_object
from packages.contracts.enums import is_enum
from packages.contracts.chart_points import BASE as POINT, POINT_ARRAY, POINT_ARRAY_OPS
from packages.contracts.drawings import BASES as DRAWING_BASES
from packages.contracts.drawing_objects import MUTABLE_OPERATIONS, V5_MUTABLE_OPERATIONS, MUTABLE_TYPES, READ_OPERATIONS, is_drawing_array
from .binder import BoundArgument, BoundArray, BoundNA, BoundLiteral
ELEMENTS = (*ELEMENTS, 'color')


def bind_is_na(binder, call, expression):
    if is_drawing_array(expression.value_type.base):
        binder.fail('PROFILE_UNCOVERED', 'DRAWING_ARRAY_READ_ONLY', 'Drawing inventories support element reads, search and iteration.', call.span)
    if call.arguments[0].name not in (None, 'x'):
        binder.fail('LANGUAGE_INVALID', 'UNKNOWN_ARGUMENT', 'Expected na(x).', call.span)
    return BoundArray('is_na', array_element(expression.value_type.base),
        (BoundArgument('id', expression, 'source', 0),), (0,), ValueType('bool', 'series'), call.span, binder.namespace)


def bind(binder, call, *, prepared=None):
    fail = lambda code, text: binder.fail('LANGUAGE_INVALID', code, text, call.span)
    version = binder.catalog.language_version
    if version < 4:fail('ARRAY_VERSION', 'Arrays require Pine v4 or later.')
    if not getattr(binder.catalog.snapshot, 'arrays', None):
        binder.fail('PROFILE_UNCOVERED', 'ARRAY_PROFILE', 'Array policy is not pinned.', call.span)
    name = call.name.removeprefix('array.')
    element = None
    if name.startswith('new<'):
        if version < 5:fail('ARRAY_SYNTAX_VERSION', 'Generic constructors require Pine v5 or v6.')
        element, op = binder.type_base(name[4:-1]), 'new'
    elif name.startswith('new_'):
        element, op = name[4:], 'new'
    else:op = name
    if op in V5_REDUCTIONS and version < 5:
        fail('ARRAY_VERSION', 'This array operation requires Pine v5 or later.')
    if op in RANKED_STATISTICS and version < ranked_since(op):
        fail('ARRAY_VERSION', 'This array statistic requires Pine v5 or later.')
    if call.name=='str.split':
        op,element='split','string'
    if (op not in OPERATIONS and call.name!='str.split') or op == 'is_na' or element is not None and element not in (*ELEMENTS, *DRAWING_BASES) and not is_object(element) and not is_enum(element):
        binder.fail('PROFILE_UNCOVERED', 'ARRAY_OPERATION', 'Array operation/element is outside this profile.', call.span)
    if element in DRAWING_BASES:
        binder.check_drawing_type(element, call.span)
        if binder.namespace:
            binder.fail('PROFILE_UNCOVERED', 'DRAWING_ARRAY_SCOPE', 'Drawing arrays are local to the script calculation.', call.span)
        if element == 'polyline' and name.startswith('new_'):
            binder.fail('PROFILE_UNCOVERED', 'ARRAY_OPERATION', 'Use array.new<polyline>().', call.span)
    from packages.contracts.array_operations import OPERATIONS as ADDITIONAL,admit
    if op in ADDITIONAL or op == 'from' and version >= 5:
        from .specification import ROOT
        try:admit(ROOT,binder.catalog.snapshot,version)
        except ValueError as e:binder.fail('SPEC_UNRESOLVED','ARRAY_OPERATIONS_PROFILE',str(e),call.span)
    if op=='slice':
        from .specification import ROOT
        from packages.contracts.array_slice import admit
        try:admit(ROOT,binder.catalog.snapshot,version)
        except ValueError as e:binder.fail('SPEC_UNRESOLVED','ARRAY_SLICE_PROFILE',str(e),call.span)
    expressions = tuple(binder.expression(a.expression) for a in call.arguments) if prepared is None else prepared
    if op != 'concat' and op not in READ_OPERATIONS and any(is_drawing_array(e.value_type.base) for e in expressions):
        binder.fail('PROFILE_UNCOVERED', 'DRAWING_ARRAY_READ_ONLY', 'Drawing inventories are read-only.', call.span)
    if op not in POINT_ARRAY_OPS and any(e.value_type.base == POINT_ARRAY for e in expressions):
        binder.fail('PROFILE_UNCOVERED', 'POINT_ARRAY_OPERATION', 'Operation is outside the chart.point array profile.', call.span)
    drawing_operations = V5_MUTABLE_OPERATIONS if version >= 5 else MUTABLE_OPERATIONS
    if op not in drawing_operations and any(e.value_type.base in MUTABLE_TYPES for e in expressions):
        binder.fail('PROFILE_UNCOVERED', 'DRAWING_ARRAY_OPERATION', 'Operation is outside the drawing array profile.', call.span)
    from packages.contracts.array_order import OPERATIONS as ORDER
    if op in ORDER or op in ('min','max') and len(expressions)>1:
        from .array_order import bind as bind_order
        return bind_order(binder,call,op,expressions)
    if op == 'from':
        if not expressions:fail('ARRAY_ARITY', 'array.from requires at least one argument.')
        if any(a.name is not None for a in call.arguments):fail('UNKNOWN_ARGUMENT', 'array.from accepts positional values.')
        bases = {e.value_type.base for e in expressions}
        if version >= 5 or bases <= {'int', 'float', 'na'}:
            bases.discard('na')
        if bases and bases <= {'int', 'float'}:
            element = 'float' if 'float' in bases else 'int'
        elif len(bases) == 1:
            (element,) = bases
            if element in DRAWING_BASES:
                if version < 5:fail('ARRAY_VERSION', 'Drawing array.from requires Pine v5 or later.')
                binder.check_drawing_type(element, call.span)
                if binder.namespace:
                    binder.fail('PROFILE_UNCOVERED', 'DRAWING_ARRAY_SCOPE', 'Drawing arrays are local to the script calculation.', call.span)
            elif element not in ELEMENTS and not is_object(element) and not is_enum(element):
                fail('ARRAY_ELEMENT_TYPE', 'Array elements must have one admitted type.')
        else:fail('ARRAY_ELEMENT_TYPE', 'Array elements must have one admitted type.')
        limit = array_from_max_arity(version, element)
        if len(expressions) > limit:fail('ARRAY_ARITY', f'array.from accepts at most {limit} arguments of this type.')
    names = parameters(op, len(expressions),version=version)
    bound, positional, named = {}, 0, False
    for index, (argument, expression) in enumerate(zip(call.arguments, expressions, strict=True)):
        if argument.name is None:
            if named:fail('POSITIONAL_AFTER_NAMED', 'Positional arguments must precede named arguments.')
            position = positional;positional += 1
        else:
            named = True
            if argument.name not in names:fail('UNKNOWN_ARGUMENT', 'Unknown array argument.')
            position = names.index(argument.name)
        if position >= len(names):fail('TOO_MANY_ARGUMENTS', 'Too many array arguments.')
        if position in bound:fail('DUPLICATE_ARGUMENT', 'Array argument supplied twice.')
        bound[position] = BoundArgument(names[position], expression, 'source', index)
    for position, name in enumerate(names):
        if position not in bound:
            if name=='biased':
                bound[position]=BoundArgument(name,BoundLiteral(True,ValueType('bool'),call.span),'default',None)
                continue
            if op=='fill' and position in (2,3):
                expression=BoundLiteral(0,ValueType('int'),call.span) if position==2 else BoundNA(ValueType('int'),call.span)
                bound[position]=BoundArgument(name,expression,'default',None);continue
            if op != 'new' or position == 0 and version == 4 and element != 'table':fail('MISSING_ARGUMENT', 'Missing array argument: ' + name)
            if position == 0:expression = BoundLiteral(0, ValueType('int'), call.span)
            elif element == 'bool' and version == 6:expression = BoundLiteral(False, ValueType('bool'), call.span)
            else:expression = BoundNA(ValueType(element,'series' if is_object(element) or element in DRAWING_BASES else 'const'), call.span)
            bound[position] = BoundArgument(name, expression, 'default', None)
    if op not in ('new', 'from','split'):
        base = bound[0].expression.value_type.base
        if not is_array(base):fail('ARRAY_TYPE', 'Array operation requires an array reference.')
        if op == 'concat' and is_drawing_array(base):
            binder.fail('PROFILE_UNCOVERED', 'DRAWING_ARRAY_READ_ONLY', 'Drawing inventories are read-only.', call.span)
        element = array_element(base)
    if op in ('every','some') and element not in ('bool','int','float'):
        fail('ARRAY_PREDICATE_TYPE','Array predicate requires numeric or bool elements.')
    if op=='join' and element not in ('string','int','float'):
        fail('ARRAY_ELEMENT_TYPE','Join requires a string or numeric array.')
    if op in ('first', 'last') and version < 5:
        binder.fail('PROFILE_UNCOVERED', 'ARRAY_OPERATION', 'First/last require Pine v5 or v6.', call.span)
    if is_object(element):
        from .specification import ROOT
        from packages.contracts.object_arrays import admit
        if version<5:fail('UDT_ARRAY_VERSION','Object arrays require Pine v5/v6.')
        from packages.contracts.footprint import ROW
        if element not in (POINT,ROW) and element not in {binder.type_base(n) for n in binder.shared.get('object_definitions',{})}:fail('UDT_ARRAY_TYPE','Unknown array element type.')
        try:admit(ROOT,binder.catalog.snapshot,version)
        except ValueError as e:binder.fail('SPEC_UNRESOLVED','UDT_ARRAY_PROFILE',str(e),call.span)
    if op in ('sum', 'avg', 'min', 'max', 'abs', 'covariance',*DISPERSION,*RANKED_STATISTICS) and element not in ('int', 'float'):
        fail('ARRAY_NUMERIC', 'Array statistics require numeric elements.')
    for position, argument in list(bound.items()):
        name, expression = argument.parameter_id, argument.expression
        if name=='percentage':expression=binder.coerce(expression,'float','ARRAY_PERCENTAGE_TYPE')
        if name=='biased':expression=binder.coerce(expression,'bool','ARRAY_BIASED_TYPE')
        if op in ('split','join') and name in ('string','separator'):
            expression=(BoundNA(ValueType('string'),expression.span) if isinstance(expression,BoundNA)
                        else binder.coerce(expression,'string','ARRAY_ELEMENT_TYPE'))
        if name in ('size', 'index','index_from','index_to'):expression = binder.coerce(expression, 'int', 'ARRAY_INDEX_TYPE')
        elif op=='covariance' and name=='id2':
            if expression.value_type.base not in ('array.int','array.float'):
                fail('ARRAY_NUMERIC','Covariance requires two numeric arrays.')
        elif name=='id2':
            supplied = expression.value_type.base
            if not (op == 'concat' and is_drawing_array(supplied) and supplied == 'array.' + element):
                expression = binder.coerce(expression, array_base(element), 'ARRAY_ELEMENT_TYPE')
        elif op == 'from' or name in ('initial_value', 'value'):
            if isinstance(expression, BoundNA) and element == 'string':expression = BoundNA(ValueType('string'), expression.span)
            else:expression = binder.coerce(expression, element, 'ARRAY_ELEMENT_TYPE')
        bound[position] = BoundArgument(name, expression, argument.origin, argument.source_index)
    args = tuple(bound[i] for i in range(len(names)))
    order = tuple(sorted(range(len(args)), key=lambda i: (args[i].origin == 'default',
        args[i].source_index if args[i].source_index is not None else i)))
    return BoundArray(op, element, args, order, result_type(op, element, version=version), call.span, binder.namespace)
