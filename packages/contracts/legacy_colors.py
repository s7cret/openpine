"""Additive v1/v2 fill and background signatures, retaining old saved IDs."""
from dataclasses import replace
from .wire import digest

SUFFIX = '.optional-color'
ARCHIVE = '.june-2015'


def optional(api, version):
    params = [dict(p, types=['int','float']) if api['name']=='fill' and p['name']=='transp' else p
              for p in api['parameters']]
    return dict(api, id=api['id']+SUFFIX, defaults=['#2196F3FF', *api['defaults']], named=version==2,
                parameters=params)


def archived(api):
    defaults = ['#000080FF', *api['defaults'][1:]]
    if api['name'] == 'fill':
        defaults[1] = 'Plots Background' if api['operation'] == 'bands.fill_plot' else 'Hlines Background'
    return dict(api, id=api['id'] + ARCHIVE, defaults=defaults, named=True)


def bind(api, contract, catalog):
    api = optional(api, catalog.language_version)
    current = variant(api, contract, SUFFIX)
    if catalog.language_version == 1:
        catalog.contracts[current.overload_id] = current
        api = archived(api)
        current = variant(api, contract, SUFFIX + ARCHIVE)
    return api, current


def variant(api, contract, suffix):
    oid = contract.overload_id+suffix
    return replace(contract, overload_id=oid, assertion_id=contract.assertion_id+suffix,
                   signature_sha256=digest(api),
                   parameter_ids=tuple(f'parameter.{oid}.{p["name"]}' for p in api['parameters']),
                   parameter_types=tuple(tuple(p['types']) for p in api['parameters']))


def find(apis, node, version):
    for api in apis:
        if (version <= 2 and api['name'] in ('fill','bgcolor')
                and node.overload_id.endswith((SUFFIX, SUFFIX + ARCHIVE))):
            api = optional(api, version)
            if version == 1 and node.overload_id.endswith(ARCHIVE):
                api = archived(api)
        if 'overload.'+api['id'] == node.overload_id:
            return api
    return None
