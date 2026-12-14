"""Resolve an explicit Pine package graph before the common Binder and IR pipeline."""

from dataclasses import fields, is_dataclass, replace
from hashlib import sha256

from packages.contracts import Diagnostic, OpenPineError, SourceSpan
from packages.contracts.libraries import GENERATED_PREFIX, LibraryPin, sources
from .frontend import parser


def tree(value):
    yield value
    if type(value) is tuple:
        for item in value:
            yield from tree(item)
    elif is_dataclass(value) and not isinstance(value,SourceSpan):
        for field in fields(value):
            if field.name != 'span':
                yield from tree(getattr(value,field.name))


def fail(code, message, span):
    raise OpenPineError(Diagnostic('PROFILE_UNCOVERED',code,message,span))


def link(statements, source, catalog, payload, implementation_profile):
    from packages.contracts import HISTORICAL_PROFILE_ID
    importing = any(isinstance(node,parser.LibraryImport) for node in statements)
    if any(isinstance(node,parser.LibraryExport) or isinstance(node,parser.Call) and node.name=='library'
           for node in statements):
        fail('LIBRARY_MODULE','Supply library() modules in the pinned bundle and compile their consumer.',
             source.span(0,0))
    if not importing and payload is None:
        return statements,()
    if not importing or catalog.language_version < 5 or implementation_profile != HISTORICAL_PROFILE_ID:
        fail('LIBRARY_PROFILE','Pinned library imports require a historical Pine v5/v6 consumer.',source.span(0,0))
    try:
        supplied = sources(payload)
    except ValueError as error:
        fail('LIBRARY_BUNDLE',str(error),source.span(0,0))

    grammar = catalog.snapshot.grammar
    version = catalog.language_version
    namespaces = {name.split('.',1)[0] for name in (*catalog.signatures,*catalog.references) if '.' in name}
    namespaces.update(('array','map','matrix'))
    builtin_values = set(catalog.references)|set(catalog.constants)|set(getattr(catalog,'color_constants',{}))
    pins = {}
    modules = {}
    type_names = set()
    enum_names = set()
    constant_names = set()
    request_modes = {}
    linked = []
    active = []
    next_offset = len(source.text)+1
    source_bytes = len(source.text.encode('utf-8'))

    def check_names(nodes,aliases):
        visible = {node.name for node in tree(nodes)
                   if isinstance(node,(parser.Function,parser.Parameter,parser.Declaration,parser.ObjectType,parser.EnumType))}
        names = visible | {node.name for node in tree(nodes)
                           if isinstance(node,(parser.Reference,parser.Call))}
        if any(name.startswith(GENERATED_PREFIX) for name in names):
            fail('LIBRARY_NAMESPACE','The generated library namespace is reserved.',source.span(0,0))
        if set(aliases) & (visible|namespaces|builtin_values):
            fail('LIBRARY_ALIAS','An import alias conflicts with a declaration or built-in namespace.',source.span(0,0))

    def imports(nodes):
        result = {}
        for node in nodes:
            if not isinstance(node,parser.LibraryImport):
                continue
            if node.alias in result:
                fail('LIBRARY_ALIAS',f'Duplicate import alias {node.alias!r}.',node.span)
            result[node.alias] = load(node.path,node.span)
        check_names(nodes,result)
        return result

    def transform(value, aliases, *, prefix='', local=frozenset(), parameters=frozenset(),
                  functions=frozenset(), offset=0):
        def rewrite(child):
            return transform(child,aliases,prefix=prefix,local=local,parameters=parameters,
                             functions=functions,offset=offset)

        if type(value) is tuple:
            return tuple(map(rewrite,value))
        if isinstance(value,SourceSpan):
            return replace(value,start=value.start+offset,end=value.end+offset) if offset else value
        if not is_dataclass(value):
            return value
        def nominal(name):
            if name.startswith(('array<','matrix<','map<','array.new<','matrix.new<','map.new<')) and name.endswith('>'):
                family,_,elements=name.partition('<')
                return family+'<'+','.join(nominal(element.strip()) for element in elements[:-1].split(','))+'>'
            if name in local_types:
                return prefix+name
            alias,_,member = name.partition('.')
            if alias in aliases:
                result = aliases[alias].get(member)
                if result not in type_names:
                    fail('LIBRARY_PRIVATE', f'{name} is not an exported library type.', value.span)
                return result
            return name

        local_types = frozenset(n for n in functions if prefix+n in type_names)
        annotation = getattr(value,'annotation',None)
        if annotation:
            value = replace(value,annotation=nominal(annotation))
        if isinstance(value,parser.Call):
            if value.name.startswith(('array.new<','matrix.new<','map.new<')) and value.name.endswith('>'):
                name=nominal(value.name)
                return replace(value,name=name,arguments=rewrite(value.arguments),span=rewrite(value.span))
            typename,_,member_name = value.name.rpartition('.')
            if member_name in ('new','copy') and (typename in local_types or typename.partition('.')[0] in aliases and '.' in typename):
                return parser.Call(nominal(typename)+'.'+member_name,rewrite(value.arguments),rewrite(value.span))
            if isinstance(value,parser.MemberCall) and isinstance(value.receiver,parser.Reference):
                alias,member = value.receiver.name,value.member
            else:
                alias,_,member = value.name.partition('.')
            if alias in aliases:
                try:
                    name = aliases[alias][member]
                except KeyError:
                    fail('LIBRARY_PRIVATE',f'{alias}.{member} is not an exported library function.',value.span)
                return parser.Call(name,rewrite(value.arguments),rewrite(value.span))
            if prefix and not isinstance(value,parser.MemberCall) and value.name in functions:
                return replace(value,name=prefix+value.name,arguments=rewrite(value.arguments),span=rewrite(value.span))
            if prefix and not isinstance(value,parser.MemberCall) and (
                    value.name not in catalog.signatures and value.name.split('.',1)[0] not in namespaces):
                fail('LIBRARY_SCOPE',f'Unknown function in library scope: {value.name}.',value.span)
            if prefix and value.name.startswith(('strategy.','input.')):
                fail('LIBRARY_EFFECT','Library functions cannot submit orders or configure inputs.',value.span)
            if prefix and value.name.startswith('request.'):
                if not request_modes[prefix]:
                    fail('LIBRARY_EFFECT','Enable dynamic_requests in the library to make local requests.',value.span)
                for i,arg in enumerate(value.arguments):
                    if arg.name=='expression' or arg.name is None and i==2 and value.name in (
                            'request.security','request.security_lower_tf','request.seed'):
                        if any(isinstance(item,parser.Reference) and item.name.partition('.')[0] in parameters
                               for item in tree(arg.expression)):
                            fail('LIBRARY_REQUEST_DEPENDENCY','The requested expression cannot depend on parameters.',arg.span)
            if (prefix and isinstance(value,parser.MemberCall) and value.qualified
                    and isinstance(value.receiver,parser.Reference) and alias in namespaces
                    and alias not in local and alias not in parameters):
                return replace(value,receiver=replace(value.receiver,span=rewrite(value.receiver.span)),
                               arguments=rewrite(value.arguments),span=rewrite(value.span))
        if isinstance(value,parser.Reference):
            if value.name.split('.',1)[0] in aliases:
                alias,_,field=value.name.partition('.')
                if aliases[alias].get(field) in constant_names:
                    return replace(value,name=aliases[alias][field],span=rewrite(value.span))
                typename,_,member=value.name.rpartition('.')
                if '.' in typename:
                    resolved=nominal(typename)
                    if resolved in enum_names:
                        return replace(value,name=resolved+'.'+member,span=rewrite(value.span))
                fail('LIBRARY_EXPORT','Expected an exported enum member or a callable library function.',value.span)
            if prefix and value.name.partition('.')[0] not in parameters and (value.name in local or value.name not in builtin_values):
                return replace(value,name=prefix+value.name,span=rewrite(value.span))
        if prefix and isinstance(value,(parser.Declaration,parser.Reassignment)) and value.name in local:
            return replace(value,name=prefix+value.name,expression=rewrite(value.expression),span=rewrite(value.span))
        return replace(value,**{field.name:rewrite(getattr(value,field.name)) for field in fields(value)})

    def load(path, span):
        nonlocal next_offset, source_bytes
        if path in active:
            fail('LIBRARY_CYCLE','Library import cycle: '+' → '.join((*active,path)),span)
        if path in modules:
            return modules[path]
        if path not in supplied:
            fail('LIBRARY_MISSING',f'Pinned local source for {path} is required.',span)
        if len(active)>=8:
            fail('LIBRARY_DEPTH','At most eight library import levels are admitted.',span)
        checksum,text = supplied[path]
        dependency = parser.Source(text,path)
        if parser.language_version(dependency,grammar['directive_pattern']) != version:
            fail('LIBRARY_VERSION','This profile links library and consumer in the same Pine version.',span)
        part = parser.Parser(dependency,grammar,version=version).parse()
        headers = [node for node in part if isinstance(node,parser.Call) and node.name=='library']
        declarations = [node for node in part if not isinstance(node,parser.LibraryImport)]
        if len(headers)!=1 or not declarations or declarations[0] is not headers[0]:
            fail('LIBRARY_DECLARATION','A local library must begin with library(title).',dependency.span(0,0))
        head = headers[0]
        header_parameters = ('title','overlay','dynamic_requests')
        header = {}
        named = False
        for index, argument in enumerate(head.arguments):
            if argument.name is not None:
                named = True
                key = argument.name
            else:
                key = header_parameters[index] if not named and index < len(header_parameters) else None
            expected = str if key == 'title' else bool
            expression = argument.expression
            if (key not in header_parameters or key in header or not isinstance(expression,parser.Literal)
                    or type(expression.value) is not expected):
                fail('LIBRARY_DECLARATION','Use a literal title and optional literal library flags.',argument.span)
            header[key] = expression.value
        if header.get('title')!=path.split('/')[1]:
            fail('LIBRARY_TITLE','library(title) must match the pinned import path.',head.span)
        definitions = [node.definition if isinstance(node,parser.LibraryExport) else node for node in declarations[1:]]
        exported = [node.definition for node in declarations if isinstance(node,parser.LibraryExport)]
        if not exported or any(not isinstance(node,(parser.Function,parser.ObjectType,parser.EnumType,parser.LibraryConstant)) for node in definitions):
            fail('LIBRARY_BODY','Use typed functions, object types, enums and methods in a local library.',head.span)
        from packages.contracts.methods import RECEIVERS
        types = {node.name for node in exported if isinstance(node,(parser.ObjectType,parser.EnumType))}
        for node in definitions:
            if isinstance(node,parser.Method):
                receiver=node.parameters[0].annotation if node.parameters else None
                if (node not in exported or not receiver or receiver not in types and receiver not in RECEIVERS
                        and not receiver.startswith(('array<','matrix<','map<'))):
                    fail('LIBRARY_METHOD','Methods require a built-in or exported receiver type.',node.span)
        for node in exported:
            if isinstance(node,parser.Function) and any(parameter.annotation is None for parameter in node.parameters):
                fail('LIBRARY_PARAMETER','Every exported parameter requires an explicit type.',node.span)
        active.append(path)
        aliases = imports(part)
        active.pop()
        check_names(tuple(definitions),aliases)
        visibility = {}
        for node in definitions:
            visible = any(node is export for export in exported)
            if node.name in visibility and visibility[node.name]!=visible:
                fail('LIBRARY_EXPORT','All overloads under an exported name must have the same visibility.',node.span)
            visibility[node.name]=visible
        offset = next_offset
        next_offset += len(text)+1
        source_bytes += len(text.encode('utf-8'))
        if source_bytes > 65536:
            fail('LIBRARY_SOURCE_LIMIT','Combined linked source exceeds 64 KiB.',span)
        prefix = GENERATED_PREFIX+sha256(path.encode('utf-8')).hexdigest()[:16]+'_'
        functions = frozenset(visibility)
        from packages.contracts.model import default_dynamic_requests
        request_modes[prefix]=header.get('dynamic_requests',default_dynamic_requests(version))
        enum_names.update(prefix+n.name for n in definitions if isinstance(n,parser.EnumType))
        constant_names.update(prefix+n.name for n in definitions if isinstance(n,parser.LibraryConstant))
        type_names.update(prefix+n.name for n in definitions if isinstance(n,(parser.ObjectType,parser.EnumType)))
        for node in definitions:
            if isinstance(node,(parser.ObjectType,parser.EnumType,parser.LibraryConstant)):
                rewritten = transform(node,aliases,prefix=prefix,functions=functions,offset=offset)
                linked.append(replace(rewritten,name=prefix+node.name))
                continue
            parameters = frozenset(parameter.name for parameter in node.parameters)
            locals_ = frozenset(declaration.name for declaration in tree(node.body)
                                if isinstance(declaration,parser.Declaration)) - parameters
            rewritten = transform(node,aliases,prefix=prefix,local=locals_,parameters=parameters,
                                  functions=functions,offset=offset)
            if isinstance(rewritten,parser.Method):
                linked.append(rewritten)
                rewritten = parser.Function(rewritten.name,rewritten.parameters,rewritten.body,rewritten.span)
            linked.append(replace(rewritten,name=prefix+node.name))
        modules[path] = {name:prefix+name for name,visible in visibility.items() if visible}
        pins[path] = LibraryPin(path,checksum,version)
        return modules[path]

    aliases = imports(statements)
    main = transform(tuple(node for node in statements if not isinstance(node,parser.LibraryImport)),aliases)
    return (*main[:1],*linked,*main[1:]),tuple(pins[path] for path in sorted(pins))
