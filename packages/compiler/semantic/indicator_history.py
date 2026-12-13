"""Preserve an explicit study/indicator history size ahead of display options."""
from dataclasses import replace
from packages.contracts.script_operations import HISTORY_SUFFIX
from packages.contracts.wire import digest


def install(catalog):
    if 'close' not in catalog.references:
        return
    for contract in tuple(catalog.contracts.values()):
        if contract.operation != 'harness.indicator':
            continue
        oid = contract.overload_id + HISTORY_SUFFIX
        catalog.contracts[oid] = replace(
            contract, overload_id=oid, assertion_id=contract.assertion_id + HISTORY_SUFFIX,
            signature_sha256=digest({'base': contract.signature_sha256, 'max_bars_back': [1, 100000]}),
            parameter_ids=(*contract.parameter_ids, f'parameter.{oid}.max_bars_back'),
            parameter_types=(*contract.parameter_types, ('int',)),
            qualifier_limits=(*contract.qualifier_limits, 'const'))


def select(binder, call, signature, contract):
    if contract.operation != 'harness.indicator' or not any(a.name == 'max_bars_back' for a in call.arguments):
        return signature, contract
    extended = binder.catalog.contracts[contract.overload_id + HISTORY_SUFFIX]
    parameter = dict(name='max_bars_back', parameter_id=extended.parameter_ids[-1],
                     requiredness={'state':'required'}, default={'kind':'none'})
    return {**signature, 'parameters': [*signature['parameters'], parameter]}, extended
