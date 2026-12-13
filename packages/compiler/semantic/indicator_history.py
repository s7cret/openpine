"""Preserve an explicit study/indicator history size ahead of display options."""
from dataclasses import replace
from packages.contracts.script_operations import HISTORY_SUFFIX
from packages.contracts.wire import digest
from packages.contracts.trading import STRATEGY_DECLARATIONS


def supported(version, operation):
    return operation == 'harness.indicator' or (version >= 3 and operation in STRATEGY_DECLARATIONS)


def install(catalog):
    if 'close' not in catalog.references:
        return
    for contract in tuple(catalog.contracts.values()):
        if not supported(catalog.language_version, contract.operation):
            continue
        oid = contract.overload_id + HISTORY_SUFFIX
        catalog.contracts[oid] = replace(
            contract, overload_id=oid, assertion_id=contract.assertion_id + HISTORY_SUFFIX,
            signature_sha256=digest({'base': contract.signature_sha256, 'max_bars_back': [1, 100000]}),
            parameter_ids=(*contract.parameter_ids, f'parameter.{oid}.max_bars_back'),
            parameter_types=(*contract.parameter_types, ('int',)),
            qualifier_limits=(*contract.qualifier_limits, 'const'))


def select(binder, call, signature, contract):
    if not supported(binder.catalog.language_version, contract.operation) or not any(a.name == 'max_bars_back' for a in call.arguments):
        return signature, contract
    extended = binder.catalog.contracts[contract.overload_id + HISTORY_SUFFIX]
    parameter = dict(name='max_bars_back', parameter_id=extended.parameter_ids[-1],
                     requiredness={'state':'required'}, default={'kind':'none'})
    return {**signature, 'parameters': [*signature['parameters'], parameter]}, extended
