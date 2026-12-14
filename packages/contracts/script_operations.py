"""Bounded script-local diagnostics and explicit history requests."""
from .model import LiteralIR, LoadIR, ReferenceIR, ValueType
from .number_format import HISTORY_SUFFIX

DRAWING_CASTS = dict.fromkeys(('box','label','line','table'),4) | {'linefill':5}
LOG_LEVELS = ('error','warning','info')
LOG_OPERATIONS = tuple('diagnostic.log_'+level for level in LOG_LEVELS)
RUNTIME_ERROR = 'diagnostic.error'
HISTORY_RESERVE = 'history.reserve'
RANDOM = 'script.random'
DRAWING_NA = 'script.drawing_na'
SYMBOL_PARTS = ('ticker.prefix','ticker.ticker')
DATE_STRING = 'environment.date_string'
LOG_ARITY = 16
LOG_CHARS = 4096
LOGS_PER_BAR = 32

HISTORY_REFERENCE = 'history-reference'


def named_scalar(base, version):
    return version >= 5 and base in ('int','float','bool','color')


def reference_argument(contract, position, base):
    if contract.operation in ('context.request','context.lower_tf') and position == 2:
        from .request_results import REFERENCE
        from .objects import is_reference
        return REFERENCE in contract.parameter_types[2] and is_reference(base)
    if (contract.operation != HISTORY_RESERVE or position != 0
            or contract.parameter_types[0] != (HISTORY_REFERENCE,)):
        return False
    from .objects import is_reference
    from .enums import is_enum
    return is_reference(base) or is_enum(base) or base == 'sort_order'


def header_history(call):
    if HISTORY_SUFFIX not in getattr(call, 'overload_id', ''):
        return None
    from .history_storage import HORIZON
    from .trading import STRATEGY_DECLARATIONS
    from .number_format import core_arguments
    from .strategy_queries import MARGIN_SUFFIX, QUEUE_SUFFIX, CURRENCY_SUFFIX, calculation_size
    index = (len(core_arguments(call)) + calculation_size(call) + ('+caption' in call.overload_id) + (QUEUE_SUFFIX in call.overload_id)
             + (CURRENCY_SUFFIX in call.overload_id) + 2 * (MARGIN_SUFFIX in call.overload_id))
    value = call.arguments[index].expression
    if (call.operation not in (*STRATEGY_DECLARATIONS, 'harness.indicator') or type(value) is not LiteralIR
            or value.value_type != ValueType('int') or type(value.value) is not int or not 1 <= value.value <= HORIZON):
        raise ValueError('Declaration max_bars_back requires an integer from 1 to 100000.')
    return value.value


def history_key(source):
    if isinstance(source,ReferenceIR):
        return 'reference:'+source.contract.slot
    if isinstance(source,LoadIR):
        return source.binding_id
    raise ValueError('max_bars_back requires a named series.')


def reservation(node):
    from .history_storage import HORIZON
    src,count = (a.expression for a in node.arguments)
    if (src.value_type.qualifier!='series' and not isinstance(src,LoadIR)) or not isinstance(count,LiteralIR) or count.value_type!=ValueType('int') or not 0<=count.value<=HORIZON:
        raise ValueError('max_bars_back requires a named series and a constant size within 0..100000.')
    return history_key(src),src,count.value
