"""Install reviewed math APIs while verifying the unchanged legacy numeric ABI."""
from packages.contracts.numeric_functions import LEGACY_OPERATIONS, MATH_CONSTANTS, contracts, new_contracts, registered_apis
from packages.contracts.numeric_targets import admit_profile
from .specification import ROOT,SpecError

def select_aggregate(catalog, expression, implemented):
    from packages.contracts.numeric_functions import wide_aggregate
    if 'close' not in catalog.references:
        return implemented
    contract = wide_aggregate(catalog.language_version, implemented[0][1].operation, len(expression.arguments))
    if contract is None:
        return implemented
    parameters = [dict(name=pid.rsplit('.', 1)[-1], parameter_id=pid, requiredness={'state': 'required'},
                       default={'kind': 'none'}) for pid in contract.parameter_ids]
    return [({'parameters': parameters, 'binding': {'named': False}, 'effects': []}, contract)]


def install(catalog):
    if 'close' not in catalog.references:return
    version=catalog.language_version
    try:admit_profile(ROOT,catalog.snapshot,version)
    except ValueError as error:raise SpecError('SPEC_EVIDENCE',str(error)) from error
    expected={k:v for k,v in contracts(version).items() if v.operation in LEGACY_OPERATIONS}
    actual={k:v for k,v in catalog.contracts.items() if v.operation in LEGACY_OPERATIONS}
    if actual!=expected:raise SpecError('SPEC_EVIDENCE','Legacy numeric ABI differs from the reviewed baseline.')
    if version >= 4:
        catalog.constants.update(MATH_CONSTANTS)
    from packages.contracts.numeric_functions import ARCHIVED_POWER
    for oid, contract in contracts(version).items():
        if oid.endswith(ARCHIVED_POWER):
            catalog.contracts[oid] = contract
    registered=new_contracts(version)
    for a in registered_apis(version):
        c=registered[a['id']];catalog.contracts[c.overload_id]=c
        signature={'parameters':[{'name':n,'parameter_id':pid,'requiredness':{'state':'required'},'default':{'kind':'none'}} for n,pid in zip(a['parameters'],c.parameter_ids,strict=True)],'binding':{'named':a['named']},'effects':[]}
        catalog.signatures.setdefault(a['name'], []).append((signature,c))


def archive_forms(catalog, call, arguments, variants):
    """Bind the spelling from the reference without changing legacy IR contracts."""
    from packages.contracts.numeric_functions import ARCHIVED_POWER, scalar_extension
    version = catalog.language_version
    if 'close' not in catalog.references or version not in (3, 4):
        return variants
    operation = variants[0][1].operation
    if scalar_extension(version, operation, len(arguments)):
        return variants
    if (version == 3 and call.name in ('min','max') and len(arguments) == 2
            and any(arg.name is not None for arg in call.arguments)):
        signature, base = next((s,c) for s,c in variants if len(c.parameter_ids) == 2)
        params = [dict(p,name=n) for p,n in zip(signature['parameters'],('x','y'),strict=True)]
        return [(dict(signature,parameters=params,binding={'named':True}),base)]
    if call.name == 'pow' and len(arguments) == 2:
        exponent = next((e for i,(arg,e) in enumerate(zip(call.arguments,arguments,strict=True))
                         if arg.name == 'exponent' or arg.name is None and i == 1),None)
        if exponent is not None and not scalar_extension(version,operation,2,
                                                         exponent_qualifier=exponent.value_type.qualifier):
            signature, base = variants[0]
            fixed = catalog.contracts[base.overload_id+ARCHIVED_POWER]
            params = [dict(p,parameter_id=pid) for p,pid in zip(signature['parameters'],fixed.parameter_ids,strict=True)]
            return [(dict(signature,parameters=params),fixed)]
    return variants
