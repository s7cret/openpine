"""Contracts for a confirmed, candle-derived Pine v6 volume footprint."""

from dataclasses import fields, is_dataclass

from .model import NAIR, ObjectFieldContract, ObjectTypeContract, ParameterContract, SourceSpan, ValueType
from .wire import digest

PROFILE = 'openpine.footprint.confirmed.1'
FOOTPRINT = 'footprint'
ROW = 'volume_row'
ROW_ARRAY = 'array.volume_row'
TYPES = (FOOTPRINT, ROW)
REQUEST = 'request.footprint'
SOURCE_INTERVAL = '1'
REQUEST_KEY = '@openpine/footprint'
MAX_ROWS = 4096

REQUEST_PARAMETERS = (('ticks_per_row', 'int'), ('va_percent', 'float'), ('imbalance_percent', 'float'))
DEFAULTS = {'va_percent': 70.0, 'imbalance_percent': 300.0}
TOTALS = ('buy_volume', 'sell_volume', 'total_volume', 'delta')
BOUNDARIES = ('poc', 'vah', 'val')
ROW_FIELDS = (*TOTALS, 'down_price', 'up_price', 'has_buy_imbalance', 'has_sell_imbalance')
ROW_LAYOUT = tuple((name, 'bool' if name.startswith('has_') else 'float') for name in ROW_FIELDS)
FOOTPRINT_LAYOUT = (*((name,'float') for name in TOTALS), ('rows',ROW_ARRAY),
                    *((name,'int') for name in BOUNDARIES), ('tick','string'), ('row_ticks','int'), ('first_row','int'))
SIGNATURES = {
    REQUEST: (REQUEST_PARAMETERS, FOOTPRINT),
    **{f'footprint.{metric}': ((('id', FOOTPRINT),), 'float') for metric in TOTALS},
    **{f'footprint.{metric}': ((('id', FOOTPRINT),), ROW) for metric in BOUNDARIES},
    'footprint.rows': ((('id',FOOTPRINT),),ROW_ARRAY),
    'footprint.get_row_by_price': ((('id',FOOTPRINT),('price','float')),ROW),
    **{f'volume_row.{field}': ((('id',ROW),),typ) for field,typ in ROW_LAYOUT},
}


def layouts():
    span = SourceSpan('<footprint>', 0, 0, 1, 1, 1, 1)
    return tuple(ObjectTypeContract(name, name, tuple(
        ObjectFieldContract(key, base, False, NAIR(ValueType(base), span), span)
        for key,base in entries), span) for name,entries in (
        (FOOTPRINT,FOOTPRINT_LAYOUT), (ROW,ROW_LAYOUT)))


def uses_footprint(value):
    if getattr(value, 'operation', None) in SIGNATURES:
        return True
    if isinstance(value, (ValueType, ParameterContract)):
        from .maps import parts
        base = value.base if isinstance(value, ValueType) else value.annotation
        pair = parts(base)
        return base in (*TYPES, ROW_ARRAY, 'array.' + FOOTPRINT, 'matrix.' + FOOTPRINT, 'matrix.' + ROW) or (pair is not None and pair[1] in TYPES)
    if is_dataclass(value):
        return any(uses_footprint(getattr(value,field.name)) for field in fields(value))
    return type(value) is tuple and any(map(uses_footprint,value))


def requests(program):
    from .context_ir import ir_nodes
    from .model import CallIR
    return tuple(node for node in ir_nodes(program.statements)
                 if isinstance(node,CallIR) and node.operation == REQUEST)


def validate(program):
    from .context_ir import ir_nodes
    from .model import CallIR, Diagnostic, HISTORICAL_PROFILE_ID, OpenPineError
    if not uses_footprint(program):
        return
    version = program.identity.language_version

    def reject(code, message, span=None):
        raise OpenPineError(Diagnostic('PROFILE_UNCOVERED',code,message,span,language_version=version))

    if version != 6 or program.identity.implementation_profile_id != HISTORICAL_PROFILE_ID:
        reject('FOOTPRINT_VERSION','Footprint objects require Pine v6 historical execution.')
    occurrences = requests(program)
    if len(occurrences) > 1:
        reject('FOOTPRINT_REQUEST_LIMIT','This profile permits one footprint request per script.',occurrences[1].span)
    for node in ir_nodes(program.statements):
        if isinstance(node,CallIR) and node.operation in ('context.request','context.lower_tf') and uses_footprint(node):
            reject('FOOTPRINT_SCOPE','Footprint requests and objects belong to the primary market.',node.span)


def requirement(primary):
    from .lower_tf import requestable
    if primary.timeframe != 'D' and not requestable(primary.timeframe,SOURCE_INTERVAL):
        raise ValueError('Footprint requires a chart timeframe greater than one minute and no longer than one day.')
    return primary.symbol, SOURCE_INTERVAL


def signature_digest(reference):
    return digest({'profile':PROFILE,'reference':reference,'source_interval':SOURCE_INTERVAL,
                   'quantization':'global_ticks_close_bin','history':'confirmed','row_limit':MAX_ROWS})
