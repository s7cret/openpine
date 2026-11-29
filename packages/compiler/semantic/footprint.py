"""Install only the attested Pine v6 request and its reference-object readers."""

from packages.contracts import CallContract, ValueType
from packages.contracts.footprint import DEFAULTS, REQUEST, SIGNATURES, signature_digest
from .specification import SpecError


def install(catalog):
    if catalog.language_version != 6:
        return
    for name, (parameters, result) in SIGNATURES.items():
        rows = [r for r in catalog.snapshot.references[6]['entries']
                if r['name'] == name and r['category'] == 'functions']
        if len(rows) != 1 or tuple(p['name'] for p in rows[0]['parameters']) != tuple(k for k,_ in parameters):
            raise SpecError('SPEC_EVIDENCE', f'Missing pinned footprint signature for {name}.')
        oid = f'overload.openpine.footprint.v6.{name}'
        params = [{'name': p, 'parameter_id': f'parameter.{oid}.{p}',
                   'requiredness': {'state': 'optional' if name == REQUEST and p in DEFAULTS else 'required'},
                   'default': {'kind':'literal','value':DEFAULTS[p]} if name == REQUEST and p in DEFAULTS
                   else {'kind':'none'}} for p,_ in parameters]
        effects = ('reads_history',) if name == REQUEST else ()
        contract = CallContract('symbol.'+oid, oid, 'assertion.'+oid, signature_digest(rows[0]), name,
            tuple(p['parameter_id'] for p in params),
            tuple((typ,) for _,typ in parameters),
            ('simple',)*len(params) if name == REQUEST else ('series',)*len(params),
            None, effects, ValueType(result, 'series'))
        catalog.contracts[oid] = contract
        catalog.signatures[name] = [({'parameters':params,'binding':{'named':True},'effects':list(effects)},contract)]
