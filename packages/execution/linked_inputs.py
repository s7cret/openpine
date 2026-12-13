"""Bind outputs of completed chart indicators and explicit local symbol selections."""

from dataclasses import dataclass
from hashlib import sha256
from math import isfinite
from struct import pack

from packages.contracts.inputs import definitions, invalid
from packages.contracts.model import RunResult
from packages.contracts.wire import digest


@dataclass(frozen=True)
class PlotSource:
    result: RunResult
    selector: str

    def resolve(self, identity):
        result = self.result
        if not isinstance(result, RunResult) or identity is None or result.data != identity:
            invalid('Input plots must come from the same historical dataset.')
        if getattr(result, 'simulation', None) is not None:
            invalid('Strategy results cannot supply indicator plots.')
        matches = [o for o in result.outputs if getattr(o, 'kind', 'plot') == 'plot'
                   and self.selector in (o.output_id, o.title)]
        if len(matches) != 1 or matches[0].value_type.base not in ('int','float'):
            invalid('Choose a unique numeric indicator plot ID or title.')
        output = matches[0]
        if type(output.values) is not tuple or len(output.values) != len(identity.times):
            invalid('Input plot must have one observation per chart bar.')
        # Stream the hash without serializing an entire large output to temporary JSON.
        checksum = sha256()
        for value in output.values:
            if value is None:
                checksum.update(b'n')
            elif type(value) is int and -(2**63) <= value < 2**63:
                checksum.update(b'i'+pack('>q',value))
            elif type(value) is float and isfinite(value):
                checksum.update(b'f'+pack('>d',float(value)))
            else:
                invalid('Input series must contain only finite numbers or na.')
        token = digest({'program':result.program_sha256, 'data':identity.sha256,
                        'plot':output.output_id, 'values':checksum.hexdigest()})
        return '@plot:'+token, output.values


@dataclass(frozen=True)
class SymbolSelection:
    name: str
    catalog: tuple[str, ...]

    def resolve(self):
        if (type(self.catalog) is not tuple or not 1 <= len(self.catalog) <= 100000 or
                type(self.name) is not str or not self.name or
                any(type(key) is not str or key.count(':') not in (1, 2) for key in self.catalog)):
            invalid('Supply a bounded local catalog of qualified symbols.')
        matches = {key for key in self.catalog if self.name == key or (
            key.count(':') == 1 and self.name == key.partition(':')[2])}
        if len(matches) != 1:
            invalid('Choose an unambiguous listed symbol or qualify its exchange.')
        return matches.pop()


def resolve_inputs(program, overrides, data):
    if type(overrides) is not dict or not any(isinstance(v,(PlotSource,SymbolSelection)) for v in overrides.values()):
        return overrides, {}
    from packages.marketdata import data_identity
    fields = {key: d.input_type for d in definitions(program) for key in (d.input_id,d.name)}
    selected = dict(overrides)
    plots = {}
    identity = None
    for name,value in overrides.items():
        if isinstance(value, PlotSource):
            if fields.get(name) != 'source' or data is None:
                invalid('A plot override requires a source input and chart bars.')
            if identity is None:
                identity = data_identity(data)
            token, observations = value.resolve(identity)
            selected[name] = token
            plots[token] = observations
        elif isinstance(value, SymbolSelection):
            if fields.get(name) != 'symbol':
                invalid('A symbol override requires a symbol input.')
            selected[name] = value.resolve()
    return selected, plots
