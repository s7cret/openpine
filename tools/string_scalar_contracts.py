"""Match the compact scalar ABI to each pinned text overload."""

from collections import defaultdict
from itertools import product

from packages.contracts.model import ValueType
from packages.contracts.scopes import QUALIFIERS
from packages.contracts.script_strings import SCALAR_NAMES


NAMES = frozenset('str.'+name for name in SCALAR_NAMES)
V5_GAPS = {
    'str.pos':'архив v5 не определяет результат поиска na',
    'str.substring':'архив v5 не определяет выход за правую границу и индексы na',
    'str.trim':'архив v5 не задаёт точный набор пробелов и управляющих символов',
    'str.tonumber':'архив v5 не уточняет допуск экспоненциальной записи',
}
OPTIONAL = {'str.repeat':('separator',''), 'str.replace':('occurrence',0),
            'str.substring':('end_pos',None)}


def source_forms(entries):
    grouped = defaultdict(list)
    for row in entries:
        if row['category']=='functions' and row['name'] in NAMES:
            params = tuple(p['name'] for p in row['parameters'])
            grouped[row['name'],params].append(row)
    forms = dict(grouped)
    for (name,params),rows in grouped.items():
        option = OPTIONAL.get(name)
        if option and params[-1]==option[0] and (name,params[:-1]) not in grouped:
            # In v6 the substring reference lists only the form with an end.
            # Its parameter prose supplies the source length as the default.
            forms[name,params[:-1]] = rows
    return forms


def projection(rows,width):
    seen = set()
    for row in rows:
        layout = tuple(p['type_spellings'] for p in row['parameters'][:width])
        seen.update(product(*layout))
    for vector in sorted(seen):
        arguments = tuple(read_type(item) for item in vector)
        strongest = max(QUALIFIERS.index(t.qualifier) for t in arguments)
        applicable = []
        for row in rows:
            if not all(t in p['type_spellings'] for t,p in zip(vector,row['parameters'][:width],strict=True)):
                continue
            spelling, = row['result_type_spellings']
            result = read_type(spelling)
            rank = QUALIFIERS.index(result.qualifier)
            if rank>=strongest:
                applicable.append((rank,row,result))
        weakest = min(option[0] for option in applicable)
        (_,row,result), = (option for option in applicable if option[0]==weakest)
        yield vector,row,result


def read_type(spelling):
    qualifier,base = spelling.split()
    return ValueType(base,qualifier)


def checked_entries(entries,signatures):
    witnesses,failed = {},set()
    forms = source_forms(entries)
    for (name,params),rows in forms.items():
        selected = []
        for signature,contract in signatures.get(name,()):
            args = signature['parameters']
            required = sum(p['requiredness']['state']=='required' for p in args)
            if contract and tuple(p['name'] for p in args[:len(params)])==params and required<=len(params)<=len(args):
                selected.append((signature,contract))
        ids = {row['entry_id'] for row in rows}
        if len(selected)!=1:
            failed.update(ids)
            continue
        signature,contract = selected[0]
        omitted = signature['parameters'][len(params):]
        if omitted and (len(omitted)!=1 or (omitted[0]['name'],omitted[0]['default'].get('value')) != OPTIONAL[name]):
            failed.update(ids)
            continue
        if not signature['binding']['named'] or contract.effects or not contract.operation.startswith('scalar.'):
            failed.update(ids)
            continue
        # Enumerating the ABI domain catches a change that silently admits
        # additional qualifiers or types for an existing overload.
        vectors = set(product(*(
            tuple(f'{q} {base}' for q in QUALIFIERS[:QUALIFIERS.index(limit)+1] for base in bases)
            for bases,limit in zip(contract.parameter_types[:len(params)],
                                   contract.qualifier_limits[:len(params)],strict=True))))
        for vector,row,result in projection(rows,len(params)):
            if vector not in vectors:
                failed.add(row['entry_id'])
                continue
            vectors.remove(vector)
            rank = max(QUALIFIERS.index(read_type(t).qualifier) for t in vector)
            q = QUALIFIERS[rank]
            if q=='input' and contract.result_rule in ('scalar_const_simple','scalar_simple'):
                q='simple'
            if q=='const' and contract.result_rule=='scalar_simple':
                q='simple'
            if ValueType(contract.result_type.base,q)!=result:
                failed.add(row['entry_id'])
            witnesses.setdefault(row['entry_id'],contract.operation)
        if vectors:
            failed.update(ids)
    return {key:operation for key,operation in witnesses.items() if key not in failed}
