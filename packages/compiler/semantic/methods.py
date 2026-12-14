"""Bind method receivers once and lower through existing call paths."""
from packages.compiler.frontend import parser
from packages.contracts import ValueType
from packages.contracts.drawings import BASES as DRAWING_BASES
from packages.contracts.methods import key,builtin,resolve,admit,RECEIVERS,INSTANCE_OPERATIONS
from packages.contracts.overloads import bind_positions,base
from packages.contracts.scopes import site_id
from packages.contracts.objects import is_object
from packages.contracts.footprint import SIGNATURES as FOOTPRINT_CALLS, TYPES as FOOTPRINT_TYPES
from packages.contracts.arrays import is_array
from packages.contracts.maps import is_map,OPERATIONS as MAP_OPERATIONS
from packages.contracts.matrices import is_matrix,OPERATIONS as MATRIX_OPERATIONS


def drawing_method(catalog, receiver, member):
    if catalog.language_version < 5 or receiver not in DRAWING_BASES:
        return None
    name = f'{receiver}.{member}'
    if any(contract and contract.parameter_types and contract.parameter_types[0] == (receiver,)
           and signature['parameters'][0]['requiredness']['state'] == 'required'
           for signature, contract in catalog.signatures.get(name, ())):
        return name
    return None


def resolve_prepared(headers, intrinsic, names, prepared, version):
    types = tuple(e.value_type for e in prepared)
    try:
        return resolve(headers, intrinsic, names, types, version)
    except ValueError as error:
        if (str(error) != 'METHOD_NO_MATCH' or intrinsic is None
                or intrinsic.function_id not in ('builtin.matrix.add_row', 'builtin.matrix.add_col')
                or intrinsic.types[0] != 'matrix.float'):
            raise
        # A fresh vector can take the matrix's element type, just as in the
        # namespace call. Prefer an exact user overload before widening.
        from .binder import BoundArray, BoundMatrix
        from packages.contracts.matrices import wider_result
        positions, reason = bind_positions(intrinsic, names)
        if reason or 2 not in positions:
            raise
        index = positions[2]
        vector = prepared[index]
        target = ValueType('array.float', 'series')
        if not (isinstance(vector, BoundArray) and vector.operation == 'from' and vector.element == 'int'
                or isinstance(vector, BoundMatrix) and wider_result(vector.operation, types[index]) == target):
            raise
        # Matrix binding performs the actual coercion on the existing expression.
        return resolve((), intrinsic, names, (*types[:index], target, *types[index+1:]), version)


def bind(binder,node):
    v=binder.catalog.language_version
    if v<5:binder.fail('LANGUAGE_INVALID','METHOD_VERSION','Methods require Pine v5 or v6.',node.span)
    from .specification import ROOT
    try:admit(ROOT,binder.catalog.snapshot,v)
    except ValueError as e:binder.fail('SPEC_UNRESOLVED','METHOD_PROFILE',str(e),node.span)
    receiver=binder.expression(node.receiver)
    if receiver.value_type.base in FOOTPRINT_TYPES:
        name = f'{receiver.value_type.base}.{node.member}'
        if name in FOOTPRINT_CALLS and v == 6:
            arguments = (parser.Argument(None, node.receiver, node.receiver.span), *node.arguments)
            return binder.builtin_call(parser.Call(name, arguments, node.span), receiver=receiver)
    if receiver.value_type.base in DRAWING_BASES:
        name = drawing_method(binder.catalog, receiver.value_type.base, node.member)
        if name is None:
            binder.fail('LANGUAGE_INVALID', 'METHOD_UNAVAILABLE',
                        'No drawing method is admitted for this receiver and version.', node.span)
        arguments = (parser.Argument(None, node.receiver, node.receiver.span), *node.arguments)
        return binder.builtin_call(parser.Call(name, arguments, node.span), receiver=receiver)
    from packages.contracts.enums import is_enum
    if receiver.value_type.base not in RECEIVERS and not is_object(receiver.value_type.base) and not is_array(receiver.value_type.base) and not is_enum(receiver.value_type.base) and not is_map(receiver.value_type.base) and not is_matrix(receiver.value_type.base):binder.fail('LANGUAGE_INVALID','METHOD_RECEIVER_TYPE','Method receiver requires an admitted scalar/reference type.',node.span)
    group=binder.visible_functions(key(node.member)) if key(node.member) in binder.shared['groups'] else []
    intrinsic=builtin(node.member,receiver.value_type.base,v)
    if not group and intrinsic is None:binder.fail('LANGUAGE_INVALID','METHOD_UNAVAILABLE','No method is admitted for this name/receiver.',node.span)
    arguments=(parser.Argument(None,node.receiver,node.receiver.span),*node.arguments)
    names=tuple(a.name for a in arguments)
    headers=tuple(binder.function_header(n) for n in group)
    matching=tuple(h for h in headers if h.types[0]==receiver.value_type.base)
    if not matching and intrinsic is None:binder.fail('LANGUAGE_INVALID','METHOD_RECEIVER_TYPE','No method has this receiver type.',node.span)
    shaped=(*matching,*((intrinsic,) if intrinsic else ()))
    errors=[bind_positions(h,names)[1] for h in shaped]
    if all(errors):
        code=errors[0] if len(set(errors))==1 else 'METHOD_NO_MATCH'
        binder.fail('LANGUAGE_INVALID',code,'No method accepts these argument names/count.',node.span)
    prepared=(receiver,*(binder.expression(a.expression) for a in node.arguments))
    if (is_map(receiver.value_type.base) or is_matrix(receiver.value_type.base)) and intrinsic is not None and bind_positions(intrinsic,names)[1] is None:
        from .binder import BoundNA
        from packages.contracts.objects import is_reference
        fixed=list(prepared);position=0
        for i,(name,expression) in enumerate(zip(names,prepared,strict=True)):
            if name is None:slot=position;position+=1
            else:slot=intrinsic.names.index(name)
            expected=intrinsic.types[slot]
            if isinstance(expression,BoundNA) and expression.value_type.base=='na' and (
                    expected=='string' or is_enum(expected) or is_reference(expected) or expected in DRAWING_BASES):
                qualifier = 'series' if is_reference(expected) or expected in DRAWING_BASES else 'const'
                fixed[i]=BoundNA(ValueType(expected,qualifier),expression.span)
        prepared=tuple(fixed)
    try:chosen=resolve_prepared(matching,intrinsic,names,prepared,v)
    except ValueError as e:binder.fail('LANGUAGE_INVALID',str(e),'No unique method matches the receiver and arguments.',node.span)
    if chosen.function_id.startswith('builtin.'):
        if is_matrix(receiver.value_type.base):
            from .matrices import bind
            return bind(binder,parser.Call('matrix.'+node.member,arguments,node.span),prepared=prepared)
        if is_map(receiver.value_type.base):
            from .maps import bind
            return bind(binder,parser.Call('map.'+node.member,arguments,node.span),prepared=prepared)
        if is_object(receiver.value_type.base):
            from .objects import operation
            return operation(binder,'copy',receiver.value_type.base,[('id',receiver)],node.span)
        from .arrays import bind as bind_array
        return bind_array(binder,parser.Call('array.'+node.member,arguments,node.span),prepared=prepared)
    return binder.user_call(parser.Call(key(node.member),arguments,node.span),
        definition=binder.shared['definitions'][chosen.function_id],prepared=prepared)


def static_edges(binder,node,definition,function_id,resolver,local):
    group=binder.visible_functions(key(node.member),function_id) if key(node.member) in binder.shared['groups'] else []
    footprint_member = any(f'{base}.{node.member}' in FOOTPRINT_CALLS for base in FOOTPRINT_TYPES)
    collection_member = node.member in (*INSTANCE_OPERATIONS, *MAP_OPERATIONS, *MATRIX_OPERATIONS) or footprint_member
    drawing_member = any(drawing_method(binder.catalog, kind, node.member) for kind in DRAWING_BASES)
    if not group and not (collection_member or drawing_member):
        binder.fail('LANGUAGE_INVALID','METHOD_UNAVAILABLE','Unknown method in a function body.',node.span)
    params={p.name:p for p in definition.parameters}
    def typ(e):
        if isinstance(e,parser.Reference) and e.name in params and resolver.references.get(id(e)) is local[e.name]:
            p=params[e.name]
            return ValueType(binder.type_base(base(p.annotation)),'series' if local[e.name].mutable else p.qualifier or 'series') if p.annotation else None
        if isinstance(e,parser.ColorLiteral):return ValueType('color')
        if isinstance(e,parser.Literal):
            from .binder import literal_type
            return ValueType('na') if e.value is None else literal_type(e.value)
        return None
    types=tuple(typ(e) for e in (node.receiver,*(a.expression for a in node.arguments)))
    names=(None,*(a.name for a in node.arguments))
    if all(t is not None for t in types):
        try:h=resolve(tuple(binder.function_header(n) for n in group),builtin(node.member,types[0].base,binder.catalog.language_version),names,types,binder.catalog.language_version)
        except ValueError:return set()
        return set() if h.function_id.startswith('builtin.') else {h.function_id}
    shaped=[n for n in group if bind_positions(binder.function_header(n),names)[1] is None]
    receiver = types[0]
    if len(shaped) == 1 and not collection_member and (
            not drawing_member or receiver is not None and receiver.base not in DRAWING_BASES):
        return {site_id('function', shaped[0].span)}
    return set()
