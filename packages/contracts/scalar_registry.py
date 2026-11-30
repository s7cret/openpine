"""Shared dispatch/admission facade; older string-only admission stays closed."""
from types import MappingProxyType
from . import scalar_functions as strings,numeric_functions as numbers

OPERATIONS=strings.OPERATIONS|numbers.OPERATIONS

def contracts(version):
    return MappingProxyType({**{c.overload_id:c for c in strings.contracts(version).values()},**numbers.contracts(version)})

def invoke(operation,arguments,budget=None,version=6,*,script=False):
    if operation in numbers.OPERATIONS:
        return numbers.invoke(operation,arguments,budget,version)
    return strings.invoke(operation,arguments,budget,version,script=script)

def validate_call(node,version,*,allow_numeric=False):
    if node.operation in strings.RUNTIME_STRING_OPERATIONS:
        raise strings.ScalarError('This string operation is outside the frozen request-target profile.')
    if allow_numeric and node.operation in numbers.OPERATIONS:return numbers.validate_call(node,version)
    return strings.validate_call(node,version)
