from packages.contracts import CallContract, ValueType
from packages.contracts.synthetic_tickers import DEFAULTS, FORMS, KINDS, PROFILE, TYPES
from .specification import SpecError, value_sha


def names(version):
    return tuple(kind if version < 5 else 'ticker.' + kind for kind in KINDS)


def install(catalog):
    version = catalog.language_version
    for kind, name in zip(KINDS, names(version), strict=True):
        candidates = []
        rows = [row for row in catalog.snapshot.references[version]['entries']
                if row['category'] == 'functions' and row['name'] == name]
        expected = (4 if kind == 'kagi' else 2) if version == 6 else 1
        if len(rows) != expected:
            raise SpecError('SPEC_EVIDENCE', f'Missing synthetic ticker reference for {name}.')
        for row in rows:
            result = 'series' if row['result_type_spellings'] == ['series string'] else 'simple'
            for syntax in row['syntax_spellings']:
                spellings = tuple(s.split(':', 1)[0].strip() for s in
                                  syntax.split('(', 1)[1].split(')', 1)[0].split(','))
                if version <= 2:
                    index = 0 if kind == 'pointfigure' else 1
                else:
                    index = FORMS[kind].index(spellings)
                roles = FORMS[kind][index]
                operation = f"synthetic.{kind}.{'archive' if version <= 2 else 'modern'}.{index}"
                oid = f'overload.openpine.synthetic.v{version}.{kind}.{index}.{result}'
                params = []
                for spelling, role in zip(spellings, roles, strict=True):
                    optional = kind == 'renko' and index == 2 and role in DEFAULTS
                    params.append({'name': spelling, 'parameter_id': f'parameter.{oid}.{role}',
                                   'requiredness': {'state': 'optional' if optional else 'required'},
                                   'default': {'kind': 'literal', 'value': DEFAULTS[role]} if optional
                                   else {'kind': 'none'}})
                types = tuple(('int',) if kind == 'pointfigure' and role == 'reversal' else TYPES[role]
                              for role in roles)
                contract = CallContract('symbol.' + oid, oid, 'assertion.' + oid,
                                        value_sha({'row': row, 'syntax': syntax, 'profile': PROFILE}),
                                        operation, tuple(p['parameter_id'] for p in params), types,
                                        (result,) * len(params), None, (), ValueType('string', result))
                catalog.contracts[oid] = contract
                candidates.append(({'parameters': params, 'binding': {'named': version >= 3},
                                    'effects': []}, contract))
        catalog.signatures[name] = candidates


def select(candidates, arguments):
    """When both qualifiers are admitted, bind the narrowest matching overload."""
    if len(candidates) > 1 and any(c.result_type == ValueType('string', 'series') for _, c in candidates):
        qualifier = 'series' if any(a.value_type.qualifier == 'series' for a in arguments) else 'simple'
        return [(s, c) for s, c in candidates if c.result_type.qualifier == qualifier]
    return candidates
