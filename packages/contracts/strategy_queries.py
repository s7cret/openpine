"""Broker observations and the optional denomination of a strategy account."""
from .context_ir import ir_nodes
from .model import CallIR
from .trading import STRATEGY_DECLARATIONS

QUANTITY = 'trade.default_entry_qty'
TO_ACCOUNT = 'trade.convert_to_account'
TO_SYMBOL = 'trade.convert_to_symbol'
OPERATIONS = (QUANTITY, TO_ACCOUNT, TO_SYMBOL)
CURRENCY_SUFFIX = '+account-currency'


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
