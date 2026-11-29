"""Reconcile Pine reference overloads with the compact numerical calling ABI."""

from collections import defaultdict
from itertools import product

from packages.contracts.numeric_functions import result_type
from packages.contracts.scopes import QUALIFIERS
from packages.contracts.model import ValueType


NAMES = tuple('math.' + name for name in (
    'abs','ceil','floor','round','sign','pow','exp','log','log10','sqrt',
    'acos','asin','atan','sin','cos','tan','todegrees','toradians',
))
ARGUMENT_TYPES = tuple(f'{q} {base}' for q in QUALIFIERS for base in ('int','float'))


def read_type(spelling):
    qualifier, base = spelling.split()
    return ValueType(base,qualifier)


def source_forms(entries):
    groups = defaultdict(list)
    for row in entries:
        if row['category'] == 'functions' and row['name'] in NAMES:
            groups[row['name'],tuple(p['name'] for p in row['parameters'])].append(row)
    return groups


def projection(rows):
    """Select the narrowest documented result for each admitted type vector."""
    for vector in product(ARGUMENT_TYPES,repeat=len(rows[0]['parameters'])):
        arguments = tuple(map(read_type,vector))
        rank = max(QUALIFIERS.index(typ.qualifier) for typ in arguments)
        applicable = []
        for row in rows:
            if any(typ not in p['type_spellings'] for typ,p in zip(vector,row['parameters'],strict=True)):
                continue
            spelling, = row['result_type_spellings']
            result = read_type(spelling)
            if (row['name'] == 'math.abs' and result.base != arguments[0].base
                    or QUALIFIERS.index(result.qualifier) < rank):
                continue
            applicable.append((QUALIFIERS.index(result.qualifier),row,result))
        if applicable:
            weakest = min(option[0] for option in applicable)
            (_,row,result), = (option for option in applicable if option[0] == weakest)
            yield vector,row,result
        else:
            yield vector,None,None


def checked_entries(entries, signatures):
    """Admit a row only when every applicable vector has the same ABI result."""
    qualified = {}
    for (name,parameters),rows in source_forms(entries).items():
        contracts = [(sig,contract) for sig,contract in signatures.get(name,())
                     if contract and tuple(p['name'] for p in sig['parameters']) == parameters]
        # There is one execution representation per argument layout.
        unique = {contract.overload_id:(sig,contract) for sig,contract in contracts}
        if len(unique) != 1:
            continue
        signature,contract = next(iter(unique.values()))
        if (contract.operation != name.replace('math.','numeric.',1)
                or not signature['binding']['named'] or contract.effects
                or any(p['requiredness']['state'] != 'required' for p in signature['parameters'])):
            continue
        witnesses = set()
        for vector,row,expected in projection(rows):
            actual_types = tuple(map(read_type,vector))
            accepted = all(t.base in bases and QUALIFIERS.index(t.qualifier) <= QUALIFIERS.index(limit)
                           for t,bases,limit in zip(actual_types,contract.parameter_types,
                                                    contract.qualifier_limits,strict=True))
            if accepted != (row is not None) or accepted and result_type(contract,actual_types) != expected:
                break
            if row is not None:
                witnesses.add(row['entry_id'])
        else:
            qualified.update((key,contract.operation) for key in witnesses)
    return qualified
