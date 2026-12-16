"""Canonical ticker settings shared by compilation, planning and historical execution."""

import json
import math
from dataclasses import astuple, dataclass, replace

PREFIX = '@openpine/synthetic '
PROFILE = 'openpine.synthetic-ticker.1'
KINDS = ('renko', 'linebreak', 'kagi', 'pointfigure')
SOURCES = ('open', 'high', 'low', 'close', 'hl2', 'hlc3', 'ohlc4', 'hl', 'ohlc')


@dataclass(frozen=True)
class CandleView:
    kind: str
    source: str
    style: str
    size: float
    reversal: int
    wicks: bool

    def __post_init__(self):
        if (self.kind not in KINDS or self.source not in SOURCES
                or self.style not in ('Traditional', 'ATR', 'PercentageLTP')
                or type(self.size) not in (int, float) or not math.isfinite(self.size) or self.size <= 0
                or type(self.reversal) is not int or not 1 <= self.reversal <= 100000
                or type(self.wicks) is not bool):
            raise ValueError('Invalid synthetic ticker settings.')
        if self.style == 'ATR' and (self.size != int(self.size) or self.size > 5000):
            raise ValueError('Synthetic ATR requires an integer length between 1 and 5000.')

    def ticker(self, symbol):
        return PREFIX + json.dumps([symbol, *astuple(self)], separators=(',', ':'), ensure_ascii=False)


@dataclass(frozen=True)
class LayeredView(CandleView):
    ha: str

    def __post_init__(self):
        super().__post_init__()
        if self.ha not in ('before', 'after'):
            raise ValueError('Invalid Heikin Ashi layer.')


def decode(settings):
    return LayeredView(*settings) if len(settings) == 7 else CandleView(*settings)


def split_ticker(symbol):
    if not symbol.startswith(PREFIX):
        return symbol, None
    try:
        base, *settings = json.loads(symbol.removeprefix(PREFIX))
        view = decode(settings)
        if type(base) is not str or view.ticker(base) != symbol:
            raise ValueError
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError('Invalid synthetic ticker identifier.') from error
    return base, view


MARKER = '.resolved-view-'


def resolved_view(node):
    _, separator, payload = node.overload_id.rpartition(MARKER)
    if not separator:
        return None
    settings = json.loads(bytes.fromhex(payload.split('.', 1)[0]))
    return 'heikin_ashi' if settings == 'heikin_ashi' else decode(settings)


def with_view(node, view):
    tag = json.dumps(astuple(view) if isinstance(view, CandleView) else view, separators=(',', ':'))
    marker = MARKER + tag.encode('ascii').hex()
    suffix = '.dynamic' if node.overload_id.endswith('.dynamic') else ''
    return replace(node, overload_id=node.overload_id.removesuffix(suffix) + marker + suffix)


def market_and_view(symbol):
    from .heikin_ashi import CANDLE_TYPE, TICKER_PREFIX
    if symbol.startswith(TICKER_PREFIX):
        return symbol.removeprefix(TICKER_PREFIX), CANDLE_TYPE
    return split_ticker(symbol)


def requestable(parent, source):
    from .calendar import requestable as same_or_higher
    from .lower_tf import requestable as lower
    return same_or_higher(parent, source) or lower(parent, source)


def requires_pinned_routes(program):
    from .computed_targets import TICKER_OPERATIONS
    from .context_ir import ir_nodes
    from .model import CallIR
    return any(isinstance(node, CallIR) and node.operation in TICKER_OPERATIONS
               and (node.operation in OPERATIONS or node.value_type.qualifier == 'series')
               for node in ir_nodes(program.statements))


# Each kernel signature has its own identity, including archived positional forms.
# The two names in a pair are the documented parameter and its internal role.
FORMS = {
    'renko': (('symbol', 'style', 'param'), ('symbol', 'source', 'style', 'param'),
              ('symbol', 'style', 'param', 'request_wicks', 'source')),
    'linebreak': (('symbol', 'number_of_lines'), ('symbol', 'source', 'number_of_lines')),
    'kagi': (('symbol', 'reversal'), ('symbol', 'source', 'reversal'), ('symbol', 'param', 'style')),
    'pointfigure': (('symbol', 'source', 'style', 'param', 'reversal'),),
}
OPERATIONS = {
    f'synthetic.{kind}.{mode}.{index}': keys
    for kind, forms in FORMS.items() for index, keys in enumerate(forms) for mode in ('archive', 'modern')
}
TYPES = {
    'symbol': ('string',), 'source': ('string',), 'style': ('string',),
    'param': ('int', 'float'), 'reversal': ('int', 'float'), 'number_of_lines': ('int',),
    'request_wicks': ('bool',),
}
DEFAULTS = {'request_wicks': False, 'source': 'Close'}


def invoke(operation, arguments):
    _, kind, mode, index = operation.split('.')
    values = dict(zip(OPERATIONS[operation], arguments, strict=True))
    from .heikin_ashi import TICKER_PREFIX
    base = values['symbol']
    layered = isinstance(base, str) and base.startswith(TICKER_PREFIX)
    if layered:
        base = base.removeprefix(TICKER_PREFIX)
    if type(base) is not str or not base or len(base) > 256 or '@' in base or any(c.isspace() for c in base):
        raise ValueError('Synthetic tickers require an ordinary, explicit market symbol.')
    if any(value is None for value in values.values()):
        raise ValueError('Synthetic ticker arguments must be defined.')
    source = values.get('source', 'close').lower()
    if mode == 'archive':
        # Pine v1/v2 registered different price lists for P&F and scalar charts.
        # The later OHLC path and PercentageLTP are not early constructor inputs.
        allowed = (('hl', 'open', 'high', 'low', 'close') if kind == 'pointfigure' else
                   ('open', 'high', 'low', 'close', 'hl2', 'hlc3', 'ohlc4', 'ohcl4'))
        if source not in allowed:
            raise ValueError('Unknown archived synthetic price source.')
        if 'style' in values and values['style'] not in ('Traditional', 'ATR'):
            raise ValueError('Archived box sizing requires Traditional or ATR.')
        if source == 'ohcl4':
            source = 'ohlc4'
    elif kind == 'pointfigure':
        source = 'close' if source in ('open', 'high', 'low') else source
        if source not in ('hl', 'close'):
            raise ValueError('Point & Figure source must be hl or close.')
    elif kind == 'renko' and index == '2':
        if source not in ('close', 'ohlc'):
            raise ValueError('Renko source must be Close or OHLC.')
    else:
        source = 'close'
    style = values.get('style', 'Traditional')
    size = values.get('param', values.get('reversal', 1) if kind == 'kagi' else 1)
    reverse = values.get('reversal', 3) if kind == 'pointfigure' else values.get('number_of_lines', 1)
    if style not in ('Traditional', 'ATR', 'PercentageLTP'):
        raise ValueError('Unknown synthetic sizing style.')
    view = CandleView(kind, source, style, float(size), reverse, values.get('request_wicks', False))
    return (LayeredView(*astuple(view), 'before') if layered else view).ticker(base)
