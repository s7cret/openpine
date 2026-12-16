"""Versioned calendar arguments and the numeric timestamp ABI."""

from .environment import CALENDAR
from .model import LiteralIR, ValueType


WEEK = 'weekofyear'
PARTS = (*CALENDAR, WEEK)
WEEK_SLOT = 'environment.' + WEEK
ZONED_PARTS = {name: 'environment.calendar_zone.' + name for name in PARTS}
TIMESTAMP = 'environment.timestamp_zone'
UTC_TIMESTAMP = 'environment.timestamp6'
CALENDAR_PARAMETERS = ('time', 'timezone')
TIMESTAMP_PARAMETERS = ('timezone', 'year', 'month', 'day', 'hour', 'minute', 'second')


def optional_fields(version):
    return ('second',) if version in (2, 3) else ('hour', 'minute', 'second')


def validate_arguments(call, version):
    numeric = call.operation in (TIMESTAMP, UTC_TIMESTAMP)
    signed = call.overload_id.startswith('overload.openpine.calendar-zones.')
    optional = optional_fields(version) if numeric and signed else ()
    names = TIMESTAMP_PARAMETERS if numeric else CALENDAR_PARAMETERS
    if call.operation == UTC_TIMESTAMP:
        names = names[1:]
    for name, argument in zip(names, call.arguments, strict=True):
        if (version == 2 and call.operation == TIMESTAMP and name == 'second'
                and argument.origin != 'default'):
            raise ValueError('The Pine v2 zone form has no explicit seconds.')
        if argument.origin != 'default':
            continue
        value = argument.expression
        if (name not in optional or not isinstance(value, LiteralIR)
                or value.value_type != ValueType('int') or type(value.value) is not int or value.value != 0):
            raise ValueError('Only optional clock fields may default to the constant integer zero.')
