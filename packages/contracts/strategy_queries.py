"""Broker observations and the optional denomination of a strategy account."""
from .context_ir import ir_nodes
from .model import CallIR
from .trading import STRATEGY_DECLARATIONS

QUANTITY = 'trade.default_entry_qty'
TO_ACCOUNT = 'trade.convert_to_account'
TO_SYMBOL = 'trade.convert_to_symbol'
OPERATIONS = (QUANTITY, TO_ACCOUNT, TO_SYMBOL)
CURRENCY_SUFFIX = '+account-currency'
QUEUE_SUFFIX = '+limit-queue'
QUEUE = 'backtest_fill_limits_assumption'
MARGIN_SUFFIX = '+margin'
MARGIN = ('margin_long','margin_short')
CALC_SUFFIX = '+calculation'
CALC_FIELDS = (('risk_free_rate', 'float', 2.), ('calc_bars_count', 'int', 0),
               ('calc_on_every_history_tick', 'bool', False))


def calculation_size(header):
    if CALC_SUFFIX not in header.overload_id:
        return 0
    return 3 if '.v6.' in header.overload_id else 2


def calculation(header):
    from .strategy_ir import literal, invalid
    from math import isfinite
    rate, count, ticks = 2., 0, False
    if CALC_SUFFIX in header.overload_id:
        expected = tuple(name for name, _, _ in CALC_FIELDS[:calculation_size(header)])
        fields = [a for a in header.arguments if CALC_SUFFIX in a.parameter_id and a.parameter_id.rsplit('.', 1)[-1] in expected]
        if tuple(a.parameter_id.rsplit('.', 1)[-1] for a in fields) != expected:
            invalid('Malformed strategy calculation arguments.', header, 'STRATEGY_CALCULATION')
        args = dict(zip(expected, fields, strict=True))
        rate = literal(args['risk_free_rate'].expression)
        count = literal(args['calc_bars_count'].expression)
        if 'calc_on_every_history_tick' in args:
            ticks = literal(args['calc_on_every_history_tick'].expression)
        if type(rate) not in (int, float) or not isfinite(rate) or type(ticks) is not bool:
            invalid('Use a finite annual percentage and a boolean history tick flag.', header, 'STRATEGY_CALCULATION')
        if type(count) is not int or not 0 <= count <= 10_000_000:
            invalid('Use 0..10000000 bars in a strategy declaration.', header, 'STRATEGY_CALCULATION')
    return rate, count, ticks


def margins(header):
    if MARGIN_SUFFIX not in header.overload_id:
        return None
    from .number_format import core_arguments
    from .strategy_ir import literal, invalid
    from math import isfinite
    start = len(core_arguments(header)) + (CURRENCY_SUFFIX in header.overload_id) + (QUEUE_SUFFIX in header.overload_id)
    values = tuple(literal(a.expression) for a in header.arguments[start:start+2])
    if len(values)!=2 or any(type(v) not in (int,float) or not isfinite(v) or v<0 for v in values):
        invalid('Margins must be nonnegative percentages.', header, 'STRATEGY_MARGIN')
    return values


def queue_ticks(header):
    if QUEUE_SUFFIX not in header.overload_id:
        return 0
    from .number_format import core_arguments
    from .strategy_ir import literal, invalid
    pos = len(core_arguments(header)) + (CURRENCY_SUFFIX in header.overload_id)
    value = literal(header.arguments[pos].expression)
    if type(value) is not int or not 0 <= value <= 1_000_000:
        invalid('Limit verification requires 0..1000000 ticks.',header,'STRATEGY_QUEUE')
    return value


def account_currency(program):
    header = program.statements[0] if program.statements else None
    if not isinstance(header, CallIR) or header.operation not in STRATEGY_DECLARATIONS or CURRENCY_SUFFIX not in header.overload_id:
        return None
    from .number_format import core_arguments
    from .strategy_ir import literal
    from .fx import code
    value = literal(header.arguments[len(core_arguments(header))].expression)
    if not code(value):
        from .strategy_ir import invalid
        invalid('Strategy account currency requires a literal currency code.', header, 'STRATEGY_CURRENCY')
    return value


def uses_queries(program):
    return any(isinstance(node, CallIR) and node.operation in OPERATIONS for node in ir_nodes(program.statements))
