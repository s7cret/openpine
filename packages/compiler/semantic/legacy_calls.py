"""Historical conditional and two-series RSI signatures."""
from dataclasses import replace

from packages.contracts import CallContract, ValueType
from packages.contracts.wire import digest

IFF = 'legacy.iff'
RATIO = 'legacy.rsi_ratio'
BASES = ('int', 'float', 'bool', 'color', 'string')


def install(catalog):
    catalog.legacy_calls = {}
    version = catalog.language_version
    if version > 4 or 'close' not in catalog.references:
        return
    rows = catalog.snapshot.references[version]['entries']

    def register(name, operation, base, fields, types, limits, rule):
        evidence, = (r for r in rows if r['name'] == name and r['category'] == 'functions')
        oid = f'overload.openpine.legacy.v{version}.{name}.{base}'
        ids = tuple(f'parameter.{oid}.{field}' for field in fields)
        params = [{'name':f,'parameter_id':p,'requiredness':{'state':'required'},
                   'default':{'kind':'none'}} for f,p in zip(fields,ids,strict=True)]
        contract = CallContract('symbol.'+oid, oid, 'assertion.'+oid, digest(evidence), operation, ids,
            types, limits, None, (), ValueType(base,'series' if operation==RATIO else 'const'),rule)
        signature = {'parameters':params,'binding':{'named':version>=3},'effects':[]}
        catalog.contracts[oid] = contract
        return signature, contract

    fields = ('x','y','z') if version < 3 else ('condition','then','_else')
    bases = BASES
    if version == 4:
        from packages.contracts.arrays import ARRAY_BASES, array_base
        drawings = ('line', 'label', 'box', 'table')
        bases = (*BASES, *drawings, *ARRAY_BASES, *(array_base(b) for b in drawings))
    for base in bases:
        pair = register('iff',IFF,base,fields,(('bool',),(base,),(base,)),('series',)*3,'derived')
        catalog.legacy_calls[base] = pair
        catalog.signatures.setdefault('iff',[]).append(pair)
    pair = register('rsi',RATIO,'float',('x','y'),(('float',),)*2,('series',)*2,'fixed')
    catalog.signatures['rsi'].append(pair)


def normalize(binder, call):
    version = binder.catalog.language_version
    if version < 3 or version > 4:
        return call
    aliases = {'cum':{'x':'source'},'rsi':{'x':'source','y':'length'}}.get(call.name)
    if aliases is None:
        return call
    return replace(call,arguments=tuple(replace(a,name=aliases.get(a.name,a.name)) for a in call.arguments))


def bind_iff(binder, call):
    fields = ('x','y','z') if binder.catalog.language_version < 3 else ('condition','then','_else')
    indexed = {}
    expressions = tuple(binder.expression(a.expression) for a in call.arguments)
    for i, arg in enumerate(call.arguments):
        key = arg.name if arg.name is not None else fields[i] if i < 3 else None
        if key not in fields or key in indexed:
            binder.fail('LANGUAGE_INVALID','IFF_ARGUMENTS','iff requires one condition and two branches.',arg.span)
        indexed[key] = i
    if len(indexed) != 3:
        binder.fail('LANGUAGE_INVALID','IFF_ARGUMENTS','iff requires one condition and two branches.',call.span)
    ci, li, ri = (indexed[name] for name in fields)
    condition = binder.condition(expressions[ci])
    left, right = expressions[li], expressions[ri]
    targets = {getattr(node.value_type, 'base', None) for node in (left, right)} - {'na'}
    if binder.catalog.language_version == 4 and len(targets) == 1 and targets <= {'line','label','box','table'}:
        base, = targets
        left, right = binder.coerce(left,base), binder.coerce(right,base)
    else:
        left,right,base = binder.common(left,right,call.span)
    if not isinstance(base,str) or base not in binder.catalog.legacy_calls:
        binder.fail('PROFILE_UNCOVERED','IFF_TYPE','iff requires matching supported branch types.',call.span)
    prepared = list(expressions)
    prepared[ci],prepared[li],prepared[ri] = condition,left,right
    return binder.call(call,tuple(prepared),*binder.catalog.legacy_calls[base],False)


def select_rsi(call, expressions, variants):
    ratio = next((pair for pair in variants if pair[1].operation==RATIO),None)
    if ratio is None:
        return call, variants
    second = next((expr for i,(arg,expr) in enumerate(zip(call.arguments,expressions,strict=True))
                   if arg.name in ('length','y') or (arg.name is None and i==1)),None)
    if second is None or second.value_type.qualifier != 'series':
        return call, [pair for pair in variants if pair != ratio]
    names = {'source':'x','length':'y'}
    return replace(call,arguments=tuple(replace(a,name=names.get(a.name,a.name)) for a in call.arguments)), [ratio]
