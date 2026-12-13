"""Bind script operations against the corresponding pinned reference rows."""
from packages.contracts import CallContract, ValueType
from packages.contracts.script_operations import (
    DATE_STRING, DRAWING_CASTS, DRAWING_NA, HISTORY_RESERVE, LOG_ARITY, LOG_OPERATIONS,
    RANDOM, RUNTIME_ERROR, SYMBOL_PARTS,
)
from packages.contracts.string_format import SCALARS, parameter_names
from packages.contracts.wire import digest
from packages.compiler.frontend import parser


def install(catalog):
    version = catalog.language_version
    if 'close' not in catalog.references or version < 4:
        return
    rows = catalog.snapshot.references[version]['entries']

    def register(name, operation, fields, base, qualifier, *, rule='fixed', effects=(), suffix=''):
        source = [r for r in rows if r['category']=='functions' and r['name']==name]
        if not source:
            raise ValueError(f'Missing source signature for {name} in v{version}.')
        oid = f'overload.openpine.script.v{version}.{operation}{suffix}'
        ids = tuple(f'parameter.{oid}.{name}' for name,*_ in fields)
        parameters = [{'name':name,'parameter_id':pid,
            'requiredness':{'state':'required' if default is None else 'optional'},
            'default':{'kind':'none'} if default is None else {'kind':'literal','value':default}}
            for (name,_,_,default),pid in zip(fields,ids,strict=True)]
        sig = {'parameters':parameters,'binding':{'named':True},'effects':list(effects)}
        contract = CallContract('symbol.'+oid,oid,'assertion.'+oid,digest(source),operation,ids,
            tuple(types for _,types,_,_ in fields),tuple(limit for _,_,limit,_ in fields),
            None,effects,ValueType(base,qualifier),rule)
        catalog.contracts[oid] = contract
        catalog.signatures.setdefault(name,[]).append((sig,contract))

    numeric = ('int','float')
    register('random' if version==4 else 'math.random',RANDOM,
        (('min',numeric,'series',0.0),('max',numeric,'series',1.0),('seed',('int',),'input' if version == 4 else 'series',0)),
        'float','series',effects=('updates_state',))
    from packages.contracts.drawings import BASES
    from packages.contracts.drawing_objects import drawing_array_version
    drawings = tuple(kind for kind in BASES if version >= drawing_array_version(kind))
    register('na', DRAWING_NA, (('x', drawings, 'series', None),), 'bool', 'series')
    register('max_bars_back',HISTORY_RESERVE,
        (('var',('int','float','bool','color'),'series',None),('num',('int',),'const',None)),'void','const')
    if version >= 5:
        register('max_bars_back',HISTORY_RESERVE,
            (('var',('label','line') if version == 5 else BASES,'series',None),('num',('int',),'const',None)),
            'void','const',suffix='.drawing')
    if version == 6:
        from packages.contracts.script_operations import HISTORY_REFERENCE
        register('max_bars_back',HISTORY_RESERVE,
            (('var',(HISTORY_REFERENCE,),'series',None),('num',('int',),'const',None)),
            'void','const',suffix='.reference')
    if version == 4:
        arrays = tuple('array.' + t for t in SCALARS)
        register('tostring','strings.collection',(('x',arrays,'series',None),),
                 'string','series',suffix='.plain')
        register('tostring','strings.collection',(('x',arrays[:2],'series',None),
                 ('y',('string',),'series',None)), 'string','series',suffix='.mask')
    if version >= 5:
        for operation in SYMBOL_PARTS:
            name = 'syminfo.' + operation.split('.')[1]
            register(name,operation,(('symbol',('string',),'simple',None),),'string','simple',suffix='.simple')
            register(name,operation,(('symbol',('string',),'series',None),),'string','series',suffix='.series')
        arrays = tuple('array.' + t for t in SCALARS)
        collections = (*arrays, *('matrix.' + t for t in SCALARS))
        numeric_collections = tuple(t for t in collections if t.endswith(('.int', '.float')))
        register('str.tostring','strings.collection',(('value',collections,'series',None),),
                 'string','series',suffix='.plain')
        register('str.tostring','strings.collection',(('value',numeric_collections,'series',None),
                 ('format',('string',),'series',None)), 'string','series',suffix='.mask')
        message = (('message',('string',),'series',None),)
        register('runtime.error',RUNTIME_ERROR,message,'void','const')
        for operation in LOG_OPERATIONS:
            name = 'log.' + operation.rsplit('_',1)[1]
            register(name,operation,message,'void','const',suffix='.message')
            for count in range(1,LOG_ARITY+1):
                fields = (('formatString',('string',),'series',None),*
                    ((n,SCALARS,'series',None) for n in parameter_names(count)[1:]))
                register(name,operation,fields,'void','const',suffix=f'.format.{count}')
                collection_fields = (fields[0], *((n, (*types, *arrays), q, d) for n, types, q, d in fields[1:]))
                register(name,operation,collection_fields,'void','const',suffix=f'.array.{count}')
    if version == 6:
        register('timestamp',DATE_STRING,(('dateString',('string',),'series',None),),'int','series')


def select(call, arguments, candidates):
    if call.name == 'na' and len(arguments) == 1:
        from packages.contracts.drawings import BASES
        drawing = arguments[0].value_type.base in BASES
        return [pair for pair in candidates if (pair[1].operation == DRAWING_NA) == drawing] or candidates
    if call.name.startswith('log.') or call.name == 'str.format':
        arrays = any(getattr(arg.value_type,'base','').startswith('array.') for arg in arguments[1:])
        return [pair for pair in candidates if len(pair[0]['parameters'])==len(arguments)
                and ('.array.' in pair[1].overload_id) == arrays] or candidates
    if call.name in ('syminfo.prefix','syminfo.ticker') and len(arguments)==1:
        suffix = '.series' if arguments[0].value_type.qualifier=='series' else '.simple'
        return [pair for pair in candidates if pair[1].overload_id.endswith(suffix)]
    return candidates


def bind_cast(binder,call):
    version = binder.catalog.language_version
    if version < DRAWING_CASTS[call.name]:
        return None
    if len(call.arguments)!=1 or call.arguments[0].name not in (None,'x'):
        binder.fail('LANGUAGE_INVALID','CAST_ARGUMENT','Drawing cast requires one x argument.',call.span)
    binder.check_drawing_type(call.name,call.span)
    return binder.coerce(binder.expression(call.arguments[0].expression),call.name,'ARGUMENT_TYPE')


def bind_offset(binder,call):
    early = binder.catalog.language_version < 3
    slots = ('x','y') if early else ('source','offset')
    arguments = {}
    for i,arg in enumerate(call.arguments):
        if i and arg.name is None and call.arguments[i-1].name is not None:
            binder.fail('LANGUAGE_INVALID','POSITIONAL_AFTER_NAMED','Positional arguments must precede named arguments.',arg.span)
        name = slots[i] if arg.name is None and i<2 else arg.name
        if name not in slots or name in arguments or early and arg.name is not None:
            binder.fail('LANGUAGE_INVALID','OFFSET_ARGUMENT','Expected a series and a history index.',arg.span)
        arguments[name] = arg.expression
    if set(arguments)!=set(slots):
        binder.fail('LANGUAGE_INVALID','OFFSET_ARGUMENT','Expected a series and a history index.',call.span)
    return binder.expression(parser.History(arguments[slots[0]],arguments[slots[1]],call.span))


def bind_history(binder,call,arguments,signature,contract,top_level):
    from .binder import BoundLoad, BoundLiteral, BoundReference
    from .date_input import constant
    if not top_level or binder.namespace:
        binder.fail('PROFILE_UNCOVERED','HISTORY_RESERVE_SCOPE','max_bars_back requires a global statement.',call.span)
    bound = binder.call(call,arguments,signature,contract,top_level)
    src,num = (argument.expression for argument in bound.arguments)
    if not isinstance(src,(BoundLoad,BoundReference)) or (src.value_type.qualifier!='series' and
            (binder.catalog.language_version < 5 or not isinstance(src,BoundLoad))):
        binder.fail('LANGUAGE_INVALID','HISTORY_RESERVE_SOURCE','max_bars_back requires a named series.',src.span)
    def fail(message,span):
        binder.fail('LANGUAGE_INVALID','HISTORY_RESERVE_SIZE',message,span)
    count = constant(binder,num,'int',fail)
    if not 0 <= count <= 100000:
        fail('max_bars_back size must be 0..100000.',num.span)
    from dataclasses import replace
    return replace(bound,arguments=(bound.arguments[0],replace(bound.arguments[1],
        expression=BoundLiteral(count,ValueType('int'),num.span))))
