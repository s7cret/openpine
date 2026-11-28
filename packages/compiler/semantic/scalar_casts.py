"""Historical scalar casts and stateful replacement of missing observations."""
from packages.contracts import CallContract, ValueType
from .specification import value_sha

CASTS = ('bool', 'string', 'fixnan')


def install(catalog):
    if 'close' not in catalog.references:
        return
    version = catalog.language_version
    rows = catalog.snapshot.references[version]['entries']
    for name in CASTS:
        proof = [row for row in rows if row['name'] == name and row['category'] == 'functions']
        if not proof:
            continue
        parameter = 'source' if name == 'fixnan' and version >= 5 else 'x'
        if name == 'fixnan':
            bases = ('int', 'float', 'color') if version in (1,2,6) else ('int', 'float', 'bool', 'color')
            choices = [(base, (base,), 'series', 'series', 'fixed') for base in bases]
        else:
            allowed = (('bool','int','float') if name == 'bool' else ('string',))
            choices = [(name, allowed, 'series', 'const', 'derived')]
        for base, types, limit, qualifier, rule in choices:
            oid = f'overload.openpine.casts.v{version}.{name}.{base}'
            pid = f'parameter.{oid}.{parameter}'
            effects = ('reads_history','updates_state') if name == 'fixnan' else ()
            signature = {'parameters':[{'name':parameter,'parameter_id':pid,
                'requiredness':{'state':'required'},'default':{'kind':'none'}}],
                'binding':{'named':version >= 3},'effects':list(effects)}
            contract = CallContract('symbol.'+oid, oid, 'assertion.'+oid, value_sha(proof), 'series.fixnan' if name=='fixnan' else 'cast.'+name,
                (pid,), (types,), (limit,), None, effects, ValueType(base, qualifier), rule)
            catalog.contracts[oid] = contract
            catalog.signatures.setdefault(name, []).append((signature, contract))


def select(binder, call, arguments, variants):
    if call.name != 'fixnan' or len(arguments) != 1:
        return variants
    base = arguments[0].value_type.base
    if base == 'na':
        binder.fail('LANGUAGE_INVALID','ARGUMENT_TYPE','fixnan requires a typed source.', call.span)
    return [pair for pair in variants if base == pair[1].result_type.base] or variants
