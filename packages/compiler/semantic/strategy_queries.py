"""Register Pine strategy queries and additive currency settings."""
from dataclasses import replace
from packages.contracts import CallContract, ValueType
from packages.contracts.strategy_queries import CURRENCY_SUFFIX, OPERATIONS, QUANTITY
from packages.contracts.trading import STRATEGY_DECLARATIONS
from packages.contracts.wire import digest
from packages.compiler.frontend import parser


def install(catalog):
    catalog.account_currency_calls = {}
    if catalog.language_version < 4:
        return
    rows = catalog.snapshot.references[catalog.language_version]['entries']
    for operation in (OPERATIONS if catalog.language_version>=5 else ()):
        name = 'strategy.' + operation.split('.')[1]
        evidence, = (r for r in rows if r['category'] == 'functions' and r['name'] == name)
        parameter = 'fill_price' if operation == QUANTITY else 'value'
        oid = f"overload.openpine.strategy.v{catalog.language_version}.{name}"
        pid = f'parameter.{oid}.{parameter}'
        signature = {'parameters':[required(parameter,pid)],'binding':{'named':True},'effects':['reads_trading']}
        contract = CallContract('symbol.'+oid,oid,'assertion.'+oid,evidence['source_record_sha256'],operation,
            (pid,), (('float',),), ('series',), None, ('reads_trading',), ValueType('float','series'), 'fixed')
        catalog.contracts[oid] = contract
        catalog.signatures[name] = [(signature,contract)]
    for contract in tuple(catalog.contracts.values()):
        if contract.operation not in STRATEGY_DECLARATIONS:
            continue
        oid = contract.overload_id + CURRENCY_SUFFIX
        variant = replace(contract, overload_id=oid, assertion_id=contract.assertion_id+CURRENCY_SUFFIX,
            signature_sha256=digest({'base':contract.signature_sha256,'profile':'strategy-account-currency.1'}),
            parameter_ids=(*contract.parameter_ids,f'parameter.{oid}.currency'),
            parameter_types=(*contract.parameter_types,('string',)),qualifier_limits=(*contract.qualifier_limits,'const'))
        catalog.contracts[oid] = variant
        catalog.account_currency_calls[contract.overload_id] = variant


def install_queue(catalog):
    from packages.contracts.strategy_queries import QUEUE_SUFFIX, QUEUE
    if catalog.language_version < 3:
        for base in tuple(catalog.contracts.values()):
            if base.operation not in STRATEGY_DECLARATIONS:
                continue
            oid = base.overload_id + '+caption'
            catalog.contracts[oid] = replace(base, overload_id=oid, assertion_id=base.assertion_id+'+caption',
                signature_sha256=digest({'base':base.signature_sha256,'caption':1}),
                parameter_ids=(*base.parameter_ids,f'parameter.{oid}.shorttitle'),
                parameter_types=(*base.parameter_types,('string',)),qualifier_limits=(*base.qualifier_limits,'const'))
        return
    for base in tuple(catalog.contracts.values()):
        if base.operation not in STRATEGY_DECLARATIONS:
            continue
        oid = base.overload_id + QUEUE_SUFFIX
        catalog.contracts[oid] = replace(base, overload_id=oid, assertion_id=base.assertion_id+QUEUE_SUFFIX,
            signature_sha256=digest({'base':base.signature_sha256,'queue':'limit-ticks.1'}),
            parameter_ids=(*base.parameter_ids,f'parameter.{oid}.{QUEUE}'),
            parameter_types=(*base.parameter_types,('int',)),qualifier_limits=(*base.qualifier_limits,'const'))


    from packages.contracts.strategy_queries import MARGIN_SUFFIX, MARGIN
    from packages.contracts.economics import OPERATION
    if catalog.language_version >= 4:
        for base in tuple(catalog.contracts.values()):
            if base.operation not in (OPERATION,'simulation.strategy_cycle','simulation.strategy_magnifier','simulation.strategy_intrabar'):
                continue
            oid = base.overload_id + MARGIN_SUFFIX
            catalog.contracts[oid] = replace(base, overload_id=oid, assertion_id=base.assertion_id+MARGIN_SUFFIX,
                signature_sha256=digest({'base':base.signature_sha256,'margin':'percent.1'}),
                parameter_ids=(*base.parameter_ids, *(f'parameter.{oid}.{n}' for n in MARGIN)),
                parameter_types=(*base.parameter_types,('float',),('float',)),
                qualifier_limits=(*base.qualifier_limits,'const','const'))

            base = catalog.contracts[oid]
            oid += '+caption'
            catalog.contracts[oid] = replace(base, overload_id=oid, assertion_id=base.assertion_id+'+caption',
                signature_sha256=digest({'base':base.signature_sha256,'caption':1}),
                parameter_ids=(*base.parameter_ids,f'parameter.{oid}.shorttitle'),
                parameter_types=(*base.parameter_types,('string',)),qualifier_limits=(*base.qualifier_limits,'const'))


    from packages.contracts.strategy_queries import CALC_SUFFIX, CALC_FIELDS
    if catalog.language_version >= 5:
        fields = CALC_FIELDS[:2] if catalog.language_version == 5 else CALC_FIELDS
        for base in tuple(catalog.contracts.values()):
            if base.operation not in STRATEGY_DECLARATIONS:
                continue
            oid = base.overload_id + CALC_SUFFIX
            catalog.contracts[oid] = replace(base, overload_id=oid, assertion_id=base.assertion_id+CALC_SUFFIX,
                signature_sha256=digest({'base':base.signature_sha256,'calculation':fields}),
                parameter_ids=(*base.parameter_ids, *(f'parameter.{oid}.{name}' for name, _, _ in fields)),
                parameter_types=(*base.parameter_types, *((kind,) for _, kind, _ in fields)),
                qualifier_limits=(*base.qualifier_limits, *('const',)*len(fields)))


def required(name, identity):
    return {'name':name,'parameter_id':identity,'requiredness':{'state':'required'},'default':{'kind':'none'}}


def select(binder, call, signature, contract):
    from packages.contracts.strategy_queries import QUEUE_SUFFIX, QUEUE
    call, signature, contract = currency(binder, call, signature, contract)
    if (call.name == 'strategy' and binder.catalog.language_version in (1, 2)
            and any(a.name == 'shorttitle' for a in call.arguments)):
        contract = binder.catalog.contracts[contract.overload_id+'+caption']
        signature = {**signature, 'parameters':[*signature['parameters'],required('shorttitle',contract.parameter_ids[-1])]}
    if (call.name=='strategy' and binder.catalog.language_version>=3
            and any(a.name==QUEUE for a in call.arguments)):
        contract=binder.catalog.contracts[contract.overload_id+QUEUE_SUFFIX]
        signature={**signature,'parameters':[*signature['parameters'],required(QUEUE,contract.parameter_ids[-1])]}
    from packages.contracts.strategy_queries import MARGIN_SUFFIX, MARGIN
    if call.name=='strategy' and binder.catalog.language_version>=4 and any(a.name in (*MARGIN,'shorttitle') for a in call.arguments):
        contract=binder.catalog.contracts[contract.overload_id+MARGIN_SUFFIX]
        default = 0.0 if binder.catalog.language_version==5 else 100.0
        params = [{**required(name, pid),'requiredness':{'state':'optional'},
                   'default':{'kind':'literal','value':default}}
                  for name,pid in zip(MARGIN,contract.parameter_ids[-2:],strict=True)]
        signature={**signature,'parameters':[*signature['parameters'],*params]}
        if any(a.name=='shorttitle' for a in call.arguments):
            contract=binder.catalog.contracts[contract.overload_id+'+caption']
            signature={**signature,'parameters':[*signature['parameters'],required('shorttitle',contract.parameter_ids[-1])]}
    from packages.contracts.strategy_queries import CALC_SUFFIX, CALC_FIELDS
    if call.name == 'strategy' and binder.catalog.language_version >= 5:
        fields = CALC_FIELDS[:2] if binder.catalog.language_version == 5 else CALC_FIELDS
        if any(a.name in {f[0] for f in fields} for a in call.arguments):
            contract = binder.catalog.contracts[contract.overload_id+CALC_SUFFIX]
            params = [{**required(name, pid), 'requiredness':{'state':'optional'},
                       'default':{'kind':'literal','value':default}}
                      for (name, _, default), pid in zip(fields, contract.parameter_ids[-len(fields):], strict=True)]
            signature = {**signature, 'parameters':[*signature['parameters'], *params]}
    return call, signature, contract


def currency(binder, call, signature, contract):
    if call.name != 'strategy' or not binder.catalog.account_currency_calls:
        return call, signature, contract
    args = list(call.arguments)
    for i, argument in enumerate(args):
        if argument.name != 'currency':
            continue
        expr = argument.expression
        if isinstance(expr,parser.Reference):
            if expr.name in ('currency.NONE','syminfo.currency'):
                del args[i]
                return replace(call,arguments=tuple(args)),signature,contract
            if expr.name.startswith('currency.'):
                args[i] = replace(argument,expression=parser.Literal(expr.name.split('.')[1], expr.span))
        variant = binder.catalog.account_currency_calls[contract.overload_id]
        return replace(call,arguments=tuple(args)),{**signature,'parameters':[
            *signature['parameters'],required('currency',variant.parameter_ids[-1])]},variant
    return call, signature, contract
