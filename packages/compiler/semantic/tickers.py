from packages.contracts import CallContract, ValueType
from packages.contracts.tickers import PARAMETERS, STANDARD, names
from .specification import SpecError, value_sha


def install(catalog):
    version = catalog.language_version
    for name, operation in names(version).items():
        rows = [row for row in catalog.snapshot.references[version]['entries']
                if row['category'] == 'functions' and row['name'] == name
                and 'series string' not in row['result_type_spellings']]
        # August 2015 supplies both constructor forms absent from the June snapshot.
        historical = name == 'tickerid' and version in (1, 2)
        if len(rows) != 1 or (not rows[0]['syntax_spellings'] and not (historical and version == 1)):
            raise SpecError('SPEC_EVIDENCE', 'Missing fixed ticker constructor signature.')
        oid = f'overload.openpine.fixed-ticker.v{version}.{operation}'
        parameters = [{'name': param, 'parameter_id': f'parameter.{oid}.{param}',
                       'requiredness': {'state': 'required'}, 'default': {'kind': 'none'}}
                      for param in PARAMETERS[operation]]
        if operation == STANDARD:
            if rows[0]['parameters'][0]['default_claim']['spellings'] != ['syminfo.tickerid']:
                raise SpecError('SPEC_EVIDENCE', 'Unexpected ticker.standard symbol default.')
            parameters[0].update(requiredness={'state': 'optional'},
                                 default={'kind': 'reference', 'name': 'syminfo.tickerid'})
        signature = {'parameters': parameters, 'binding': {'named': version >= 3}, 'effects': []}
        contract = CallContract('symbol.' + oid, oid, 'assertion.' + oid, value_sha(rows[0]), operation,
                                tuple(p['parameter_id'] for p in parameters), (('string',),) * len(parameters),
                                ('simple',) * len(parameters), None, (), ValueType('string', 'simple'))
        catalog.contracts[oid] = contract
        catalog.signatures[name] = [(signature, contract)]
        if version == 6:
            series(catalog, name, signature, contract)
        if operation in ('ticker.new','ticker.modify') and (version >= 3 or historical):
            from dataclasses import replace
            from packages.contracts.tickers import MODIFIERS
            count = 1 if historical else 4 if version >= 5 else 2
            variants=[]
            for sig,base in catalog.signatures[name]:
                vid=base.overload_id+'.modified'
                ids=tuple(f'parameter.{vid}.{key}' for key in MODIFIERS[:count])
                extra=[{'name':key,'parameter_id':pid,'requiredness':{'state':'optional'},
                        'default':{'kind':'literal','value':''}} for key,pid in zip(MODIFIERS,ids)]
                if historical:
                    extra[0].update(requiredness={'state':'required'}, default={'kind':'none'})
                variant=replace(base,overload_id=vid,assertion_id=base.assertion_id+'.modified',
                    signature_sha256=value_sha({'source':base.signature_sha256,'modifiers':ids}),
                    parameter_ids=(*base.parameter_ids,*ids),parameter_types=(*base.parameter_types,*(('string',),)*count),
                    qualifier_limits=(*base.qualifier_limits,*(base.result_type.qualifier,)*min(count,2),*('simple',)*(count-2)))
                catalog.contracts[vid]=variant
                variants.append(({**sig,'parameters':[*sig['parameters'],*extra]},variant))
            catalog.signatures[name].extend(variants)


def series(catalog, name, signature, simple):
    from dataclasses import replace
    rows = [row for row in catalog.snapshot.references[6]['entries'] if row['name'] == name
            and row['result_type_spellings'] == ['series string']]
    if len(rows) != 1 or [p['name'] for p in rows[0]['parameters']][:len(signature['parameters'])] != [
            p['name'] for p in signature['parameters']]:
        raise SpecError('SPEC_EVIDENCE', f'Missing series ticker signature for {name}.')
    variant = replace(simple, overload_id=simple.overload_id + '.series',
                      assertion_id=simple.assertion_id + '.series', signature_sha256=value_sha(rows[0]),
                      qualifier_limits=('series',) * len(simple.parameter_ids),
                      result_type=ValueType('string', 'series'))
    catalog.contracts[variant.overload_id] = variant
    catalog.signatures[name].append((signature, variant))
