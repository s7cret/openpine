"""Additive v1/v2 fill and background signatures, retaining old saved IDs."""
from dataclasses import replace
from .wire import digest

SUFFIX = '.optional-color'


def optional(api, version):
    params = [dict(p, types=['int','float']) if api['name']=='fill' and p['name']=='transp' else p
              for p in api['parameters']]
    return dict(api, id=api['id']+SUFFIX, defaults=['#2196F3FF', *api['defaults']], named=version==2,
                parameters=params)


def bind(api, contract, version):
    api = optional(api, version)
    oid = contract.overload_id+SUFFIX
    return api, replace(contract, overload_id=oid, assertion_id=contract.assertion_id+SUFFIX,
                        signature_sha256=digest(api),
                        parameter_ids=tuple(f'parameter.{oid}.{p["name"]}' for p in api['parameters']),
                        parameter_types=tuple(tuple(p['types']) for p in api['parameters']))


def find(apis, node, version):
    for api in apis:
        if version <= 2 and api['name'] in ('fill','bgcolor') and node.overload_id.endswith(SUFFIX):
            api = optional(api, version)
        if 'overload.'+api['id'] == node.overload_id:
            return api
    return None
