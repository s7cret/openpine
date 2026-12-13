"""Bind the versioned input slice without evaluating arbitrary source expressions."""
from packages.compiler.frontend import parser
from packages.contracts import InputDefinition
from packages.contracts.date_input import input_profile as date_input_profile
from packages.contracts.inputs import input_policy,input_value_type,validate_definition,source_slots
from packages.contracts.trading_sessions import admitted_input as session_admitted, input_profile as session_input_profile


def is_input(name):return name=='input' or name.startswith('input.')


def hoist_generic_inputs(statements):
    """One global setting per syntactic input(), even inside a function or branch."""
    from dataclasses import fields, is_dataclass, replace

    names = set()
    pending = list(statements)
    while pending:
        node = pending.pop()
        if is_dataclass(node):
            name = getattr(node, 'name', None)
            if isinstance(name, str):
                names.add(name.split('.')[0])
            pending.extend(getattr(node, f.name) for f in fields(node) if f.name != 'span')
        elif isinstance(node, tuple):
            pending.extend(node)
    if 'input' not in names:
        return statements

    result, lifted = [], {}

    def visit(node):
        if isinstance(node, parser.Call) and is_input(node.name):
            if node.name != 'input':
                return node
            if node.span not in lifted:
                name = f'_input_{node.span.start}'
                while name in names:
                    name += '_'
                names.add(name)
                lifted[node.span] = name
                result.append(parser.Declaration(name, None, 'bar', node, node.span))
            return parser.Reference(lifted[node.span], node.span)
        if isinstance(node, tuple):
            values = tuple(map(visit, node))
            return node if all(x is y for x, y in zip(node, values)) else values
        if is_dataclass(node):
            updates = {}
            for f in fields(node):
                if f.name != 'span':
                    value = getattr(node, f.name)
                    child = visit(value)
                    if child is not value:
                        updates[f.name] = child
            if updates:
                return replace(node, **updates)
        return node

    for i, statement in enumerate(statements):
        direct = (isinstance(statement, parser.Declaration) and statement.mode == 'bar'
                  and isinstance(statement.expression, parser.Call) and is_input(statement.expression.name))
        result.append(statement if not i or direct else visit(statement))
    return tuple(result)


def bind(binder,node):
    from .input_arguments import normalize
    node = normalize(binder, node)
    from .input_presentation import present
    return present(binder, node, bind_base)


def bind_base(binder, node):
    if node.expression.name=='input.enum':
        from .enum_inputs import bind as bind_enum
        return bind_enum(binder,node)
    from .binder import BoundInput
    call=node.expression;version=binder.catalog.language_version;policy=input_policy(version)
    release=binder.catalog.snapshot.inputs
    if not release or release['versions'][str(version)]['policy']!=policy:
        binder.fail('SPEC_UNRESOLVED','INPUT_PROFILE','No admitted input policy for this version.',call.span)
    def fail(message):binder.fail('PROFILE_UNCOVERED','INPUT_DECLARATION',message,call.span,'rule.inputs')
    if node.mode!='bar':fail('Inputs require an ordinary direct global declaration.')
    typed=call.name.removeprefix('input.') if call.name!='input' else None
    if typed is not None and (version<5 or typed not in ('int','float','bool','string','source','symbol','timeframe','color','time','session','price','text_area')):fail('This input function is unavailable in the selected version/profile.')
    if typed in ('price','text_area'):
        rows = binder.catalog.snapshot.references[version]['entries']
        if not any(r['name']==call.name and r['category']=='functions' for r in rows):
            fail('Missing version evidence for the input form.')
    if typed in ('symbol','timeframe'):
        from packages.contracts.primary_targets import admit_profile
        from .specification import ROOT
        try:admit_profile(ROOT,binder.catalog.snapshot,version)
        except ValueError as error:fail(str(error))
    args={};positional=0;named=False;positions=['defval','title']+(['type'] if version<5 else [])
    allowed={'defval','title'}
    if version<5:allowed|={'type','minval','maxval','step'}
    if version>=3 and typed not in ('price','text_area'):allowed.add('options')
    if typed in ('int','float'):allowed|={'minval','maxval','step'}
    if version>=4:allowed|={'tooltip','inline','group'}
    if typed=='text_area':allowed.discard('inline')
    for argument in call.arguments:
        if argument.name is None:
            if named or positional>=len(positions):fail('Only defval/title and legacy type are positional in this profile; name other arguments.')
            name=positions[positional];positional+=1
        else:name=argument.name;named=True
        if name not in allowed or name in args:fail('Unknown, unavailable or duplicate input argument: '+name)
        args[name]=argument.expression
    if 'defval' not in args:fail('Input requires defval.')
    def literal(value):
        if isinstance(value,parser.ColorLiteral):fail('Color inputs are outside this bounded input profile.')
        if isinstance(value,parser.Literal) and value.value is not None:return value.value
        if isinstance(value,parser.Unary) and value.operator in ('+','-') and isinstance(value.operand,parser.Literal) and type(value.operand.value) in (int,float):
            return value.operand.value if value.operator=='+' else -value.operand.value
        from .input_presentation import scalar_constant
        return scalar_constant(binder, value, fail)
    from .color_inputs import selected as color_input
    picked=color_input(binder,node,args,typed)
    if picked is not None:return picked
    default_node=args['defval'];source=isinstance(default_node,parser.Reference) and default_node.name in source_slots(version)
    legacy_type=args.get('type')
    date=typed=='time' or isinstance(legacy_type,parser.Reference) and legacy_type.name=='input.time'
    if date:
        from .date_input import admitted,constant
        if not admitted(binder.catalog):fail('Date inputs require the versioned Pine v4–v6 historical profile.')
        if any(name in args for name in ('options','minval','maxval','step')):fail('Date inputs accept dates without numeric constraints or options.')
        default=constant(binder,binder.expression(default_node),'int',lambda message,span: fail(message))
        kind='time'
    else:
        default=default_node.name if source else literal(default_node)
        kind=typed or ('source' if source else {int:'int',float:'float',bool:'bool',str:'string'}[type(default)])
    if 'type' in args and not date:
        raw=args['type'];value=raw.name if isinstance(raw,parser.Reference) else literal(raw)
        types={'integer':'int','float':'float','bool':'bool','string':'string','source':'source'}
        if isinstance(raw,parser.Reference) and version in (3,4):
            types['session']='session'
        if isinstance(raw,parser.Reference):
            if version==4:
                if not value.startswith('input.'):fail('v4 type constants require input.*.')
                value=value.removeprefix('input.')
            elif value.startswith('input.'):fail('This version uses bare legacy input type constants.')
        if value not in types:fail('Unsupported legacy input type.')
        kind=types[value]
    if kind=='session' and not session_admitted(binder.catalog.snapshot,version):
        fail('Trading session inputs require the versioned Pine v3–v6 profile.')
    if kind=='source' and not source or source and kind!='source':fail('Source inputs require a supported OHLCV default.')
    if source and 'close' not in binder.catalog.references:fail('Source inputs require the historical profile.')
    if kind in ('float','price') and type(default) is int:default=float(default)
    options=()
    if 'options' in args:
        if not isinstance(args['options'],parser.InputOptions):fail('Input options require a literal list.')
        options=tuple(literal(v) for v in args['options'].values)
        if not options:fail('Input options cannot be empty.')
        if kind=='float':options=tuple(float(v) if type(v) is int else v for v in options)
    metadata={key:literal(args[key]) for key in ('tooltip','group','inline') if key in args}
    ranges={key:literal(args[name]) for name,key in (('minval','minimum'),('maxval','maximum'),('step','step')) if name in args}
    if kind=='float':ranges={k:float(v) if type(v) is int else v for k,v in ranges.items()}
    from packages.contracts.primary_targets import input_profile
    profile={'symbol':input_profile,'timeframe':input_profile,'time':date_input_profile,
             'session':session_input_profile}.get(kind)
    definition=InputDefinition('input:'+node.name,node.name,literal(args['title']) if 'title' in args else node.name,
        kind,default,**ranges,options=options,**metadata,profile_id=profile(version) if profile else policy['profile_id'])
    try:validate_definition(definition,version)
    except ValueError as error:fail(str(error))
    return BoundInput(definition,input_value_type(kind),call.span)
