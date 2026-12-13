"""Expose the bounded positional str.format family through ordinary calls."""

from dataclasses import replace
from packages.contracts.string_format import MAX_VALUES, NAME, VERSIONS, SCALARS, contracts, parameter_names
from packages.contracts.wire import digest

from .specification import SpecError


def install(catalog):
    version = catalog.language_version
    if version not in VERSIONS or 'close' not in catalog.references:
        return
    entries = catalog.snapshot.references[version]['entries']
    rows = [row for row in entries if row['name'] == NAME and row['category'] == 'functions']
    results = [['string', 'series[string]']] if version == 4 else [['simple string'], ['series string']]
    if (sorted(row['result_type_spellings'] for row in rows) != sorted(results)
            or any([parameter['name'] for parameter in row['parameters']] != ['formatString', 'arg0, arg1, ...']
                   for row in rows)):
        raise SpecError('SPEC_EVIDENCE', f'String format signatures differ in Pine v{version}.')

    candidates = []
    for count, contract in enumerate(contracts(version).values()):
        parameters = [{'name': name, 'parameter_id': identifier, 'requiredness': {'state': 'required'}}
                      for name, identifier in zip(parameter_names(count), contract.parameter_ids, strict=True)]
        candidates.append(({'parameters': parameters, 'binding': {'named': False}, 'effects': []}, contract))
        catalog.contracts[contract.overload_id] = contract
    # The original scalar contracts and their overload ids are frozen.
    arrays = tuple('array.' + base for base in SCALARS)
    for count, (signature, scalar) in enumerate(tuple(candidates)[1:], 1):
        types = (('string',), *((SCALARS + arrays,) * count))
        variant = replace(scalar, parameter_types=types,
                          overload_id=scalar.overload_id + '.array.values',
                          assertion_id=scalar.assertion_id + '.array.values',
                          signature_sha256=digest({'scalar': scalar.signature_sha256, 'types': types}))
        candidates.append((signature, variant))
        catalog.contracts[variant.overload_id] = variant
    catalog.signatures[NAME] = candidates


def select(binder, call, candidates):
    if not call.arguments:
        binder.fail('LANGUAGE_INVALID', 'MISSING_ARGUMENT', "Missing argument 'formatString'.", call.span)
    count = len(call.arguments) - 1
    if count > MAX_VALUES:
        binder.fail('PROFILE_UNCOVERED', 'STRING_FORMAT_ARITY',
                    f'str.format supports up to {MAX_VALUES} substitution values.', call.span)
    return (candidates[count], candidates[MAX_VALUES + count]) if count else (candidates[0],)
