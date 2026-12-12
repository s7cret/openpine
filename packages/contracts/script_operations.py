"""Bounded script-local diagnostics and explicit history requests."""
from .model import LiteralIR, LoadIR, ReferenceIR, ValueType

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


def history_key(source):
    if isinstance(source,ReferenceIR):
        return 'reference:'+source.contract.slot
    if isinstance(source,LoadIR):
        return source.binding_id
    raise ValueError('max_bars_back requires a named series.')


def reservation(node):
    from .history_storage import HORIZON
    src,count = (a.expression for a in node.arguments)
    if src.value_type.qualifier!='series' or not isinstance(count,LiteralIR) or count.value_type!=ValueType('int') or not 0<=count.value<=HORIZON:
        raise ValueError('max_bars_back requires a named series and a constant size within 0..100000.')
    return history_key(src),src,count.value
