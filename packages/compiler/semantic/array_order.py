"""Bind ordering intrinsics through the ordinary array node and lexical binder."""
from packages.contracts import ValueType
from packages.contracts.arrays import is_array
from packages.contracts.objects import is_object
from packages.contracts.array_order import SORT,SEARCH,RANK,available,parameters,result_type,order_type,order_value,field_layout,admit
from .binder import BoundArgument,BoundArray,BoundLiteral,BoundLoad,BoundUnary,BoundBinary,BoundConditional

def constant(binder, node):
    """Fold bounded const selectors with the same operators as execution."""
    from math import isfinite
    from packages.contracts.scalar_functions import ScalarBudget, concat
    from packages.contracts.scalar_ops import binary
    from packages.contracts.scalar_registry import OPERATIONS, invoke
    from .binder import BoundConversion, BoundCall

    cache = {}
    bindings = binder.shared.get('constant_bindings', {})
    budget = ScalarBudget()
    policy = binder.catalog.policy

    def visit(expr, depth=0):
        budget.charge(1)
        if depth > 64 or expr.value_type.qualifier != 'const':
            raise ValueError('Sort field requires a bounded const selector.')
        child = lambda value: visit(value, depth + 1)
        if isinstance(expr, BoundLiteral):
            value = expr.value
        elif isinstance(expr, BoundLoad):
            key = expr.binding.binding_id
            if key not in bindings:
                raise ValueError('Unresolved selector binding.')
            if key not in cache:
                cache[key] = child(bindings[key])
            value = cache[key]
        elif isinstance(expr, BoundUnary):
            operand = child(expr.operand)
            value = not operand if expr.operator == 'not' else -operand if expr.operator == '-' else operand
        elif isinstance(expr, BoundConversion) and expr.value_type.base == 'float':
            value = float(child(expr.operand))
        elif isinstance(expr, BoundBinary):
            left = child(expr.left)
            if policy.logical_evaluation == 'lazy' and (
                    expr.operator == 'and' and left is False or expr.operator == 'or' and left is True):
                return left
            right = child(expr.right)
            if expr.operator == '+' and expr.value_type.base == 'string':
                value = concat(left, right, budget)
            else:
                value = binary(expr.operator, left, right, expr.value_type.base, policy)
        elif isinstance(expr, BoundConditional):
            value = child(expr.when_true if child(expr.condition) else expr.when_false)
        elif isinstance(expr, BoundCall) and expr.contract.operation in OPERATIONS:
            args = [None] * len(expr.arguments)
            for i in expr.evaluation_order:
                args[i] = child(expr.arguments[i].expression)
            value = invoke(expr.contract.operation, tuple(args), budget, binder.catalog.language_version)
        else:
            raise ValueError('Unsupported const selector expression.')
        if value is None or type(value) is int and not -(2**63) <= value < 2**63 or type(value) is float and not isfinite(value):
            raise ValueError('Undefined or out-of-range selector value.')
        return value

    return visit(node)

def bind(binder,call,op,expressions):
    v=binder.catalog.language_version
    def fail(code,text):binder.fail('LANGUAGE_INVALID',code,text,call.span)
    from .specification import ROOT
    try:admit(ROOT,binder.catalog.snapshot,v)
    except ValueError as e:binder.fail('SPEC_UNRESOLVED','ARRAY_ORDER_PROFILE',str(e),call.span)
    receiver=next((expressions[i] for i,a in enumerate(call.arguments) if a.name=='id'),expressions[0] if expressions and call.arguments[0].name is None else None)
    if receiver is None:fail('MISSING_ARGUMENT','Missing array id.')
    if not is_array(receiver.value_type.base):fail('ARRAY_TYPE','Ordering requires an array reference.')
    element=receiver.value_type.base[6:]
    if v<5 and op!='sort':fail('ARRAY_ORDER_VERSION','This array operation requires Pine v5/v6.')
    if is_object(element) and v<6:fail('ARRAY_ORDER_VERSION','UDT ordering requires Pine v6.')
    if not available(op,v,element,len(expressions)):fail('ARRAY_ORDER_TYPE','This operation does not order these elements.')
    names=parameters(op,v,element,len(expressions));bound={};position=0;named=False
    for i,(a,e) in enumerate(zip(call.arguments,expressions,strict=True)):
        if a.name is None:
            if named:fail('POSITIONAL_AFTER_NAMED','Positional arguments must precede named arguments.')
            index=position;position+=1
        else:
            named=True
            if a.name not in names:fail('UNKNOWN_ARGUMENT','Unknown ordering argument.')
            index=names.index(a.name)
        if index>=len(names):fail('TOO_MANY_ARGUMENTS','Too many ordering arguments.')
        if index in bound:fail('DUPLICATE_ARGUMENT','Repeated ordering argument.')
        bound[index]=BoundArgument(names[index],e,'source',i)
    for i,name in enumerate(names):
        if i in bound:continue
        if name=='order':value=BoundLiteral(order_value(v),ValueType(order_type(v)),call.span)
        elif name=='sort_field':value=BoundLiteral(0,ValueType('int'),call.span)
        else:fail('MISSING_ARGUMENT','Missing ordering argument: '+name)
        bound[i]=BoundArgument(name,value,'default',None)
    key=element
    if is_object(element):
        try:
            value=constant(binder,bound[2].expression)
            _,key=field_layout(element,value,binder.object_types)
        except (ValueError,TypeError,ArithmeticError) as e:fail('ARRAY_SORT_FIELD',str(e))
        old=bound[2];bound[2]=BoundArgument('sort_field',BoundLiteral(value,ValueType('int' if type(value) is int else 'string'),old.expression.span),old.origin,old.source_index)
    for i,a in list(bound.items()):
        e=a.expression
        if a.parameter_id=='order':e=binder.coerce(e,order_type(v),'ARRAY_ORDER_TYPE')
        elif a.parameter_id=='nth':e=binder.coerce(e,'int','ARRAY_RANK_TYPE')
        elif a.parameter_id=='val':
            from .binder import BoundNA
            # Compare mixed numeric types directly. Converting a large integer
            # needle to a float can manufacture a match at a neighbouring key.
            if not (key in ('int', 'float') and e.value_type.base in ('int', 'float')):
                e=BoundNA(ValueType('string'),e.span) if isinstance(e,BoundNA) and key=='string' else binder.coerce(e,key,'ARRAY_SEARCH_TYPE')
        bound[i]=BoundArgument(a.parameter_id,e,a.origin,a.source_index)
    args=tuple(bound[i] for i in range(len(names)));order=tuple(sorted(range(len(args)),key=lambda i:(args[i].origin=='default',args[i].source_index if args[i].source_index is not None else i)))
    return BoundArray(op,element,args,order,result_type(op,element),call.span,binder.namespace)
