"""Version and expression boundaries for local strategy fill alerts."""
from dataclasses import replace

from .alerts import valid_message
from .numeric_functions import NEW_OPERATIONS
from .context_ir import ir_nodes, REQUEST_OPERATIONS
from .model import HistoryIR, UserCallIR
from .model import BinaryIR, CallIR, ConditionalIR, ConvertIR, InputIR, LiteralIR, LoadIR, NAIR, ReferenceIR, StoreIR, UnaryIR
from .trading import STRATEGY_DECLARATIONS


PROFILE = 'openpine.strategy-fill-alerts.1'
EXTENDED_PROFILE = 'openpine.strategy-fill-alerts.2'
BINDINGS_PROFILE = 'openpine.strategy-fill-alerts.3'
MESSAGE = 'alert_message'
DISABLE = 'disable_alert'
EXIT_MESSAGES = {'limit': 'alert_profit', 'stop': 'alert_loss', 'trailing_stop': 'alert_trailing'}
OPTIONAL_MESSAGES = frozenset(EXIT_MESSAGES.values())
DEFAULTS = {MESSAGE: '', DISABLE: False, **dict.fromkeys(EXIT_MESSAGES.values())}
BASE_FIELDS = (MESSAGE, DISABLE)
EXIT_FIELDS = (*BASE_FIELDS, *EXIT_MESSAGES.values())
SUFFIXES = {(MESSAGE,): '+fill-message', BASE_FIELDS: '+fill-alerts', EXIT_FIELDS: '+exit-fill-alerts'}
EXIT_OPERATIONS = ('simulation.exit', 'simulation.exit_partial', 'simulation.exit_group', 'simulation.exit_extended')
EXTENDED_OPERATIONS = ('simulation.order', 'simulation.close_all', *EXIT_OPERATIONS)
OPERATIONS = ('simulation.entry', 'simulation.entry_pending', 'simulation.entry_group',
              'simulation.close', 'simulation.close_partial', *EXTENDED_OPERATIONS)
FRAME_SLOTS = frozenset(('open', 'high', 'low', 'close', 'volume', 'bar_index', 'time'))
CONVERSIONS = ('scalar.tostring', 'scalar.tostring.format', 'strings.format', 'strings.format_time',
               'scalar.trim', 'scalar.substring', 'scalar.substring.end', 'scalar.replace_all',
               'scalar.lower', 'scalar.upper', 'scalar.length', 'scalar.tonumber',
               'numeric.abs', 'numeric.floor', 'numeric.ceil', 'numeric.round', 'numeric.sqrt',
               'numeric.min', 'numeric.max', 'numeric.pow', 'numeric.sign')
CONVERSIONS = frozenset(CONVERSIONS) | NEW_OPERATIONS
CLOSE_OPERATIONS = ('simulation.close', 'simulation.close_partial', 'simulation.close_all')


def sampled(expression):
    """A close message using history needs a private view of the calculation."""
    return any(isinstance(n,(HistoryIR,UserCallIR)) or isinstance(n,CallIR) and n.operation not in CONVERSIONS
               for n in ir_nodes(expression))


SCALARS = frozenset(('int', 'float', 'bool', 'string'))


def available(version, operation):
    if version < 4:
        return ()
    if version == 4:
        return (MESSAGE,)
    return EXIT_FIELDS if operation in EXIT_OPERATIONS else BASE_FIELDS


def fields(node):
    return next((names for names, suffix in SUFFIXES.items() if node.overload_id.endswith(suffix)), ())


def argument(node, name):
    names = fields(node)
    if name in names:
        return node.arguments[names.index(name) - len(names)].expression


def configuration(program, requested):
    if type(requested) is not bool:
        raise ValueError('order_fill_alerts requires a boolean.')
    if requested and (not program.statements or program.statements[0].operation not in STRATEGY_DECLARATIONS):
        raise ValueError('Order fill alerts require a strategy.')
    return requested or any(isinstance(node, CallIR) and node.operation in OPERATIONS and fields(node)
                            for node in ir_nodes(program.statements))


def validate(node, version, bindings):
    names = fields(node)
    if not names:
        return
    legacy_close_all = node.operation == 'simulation.close_all' and version == 5 and names == (MESSAGE,)
    if node.operation not in OPERATIONS or names != available(version, node.operation) and not legacy_close_all:
        raise ValueError('Order fill alert arguments differ from their version profile.')
    for name, argument in zip(names, node.arguments[-len(names):], strict=True):
        expr = argument.expression
        if argument.origin == 'default':
            expected = DEFAULTS[name]
            matches = (isinstance(expr, NAIR) if expected is None else isinstance(expr, LiteralIR)
                       and type(expr.value) is type(expected) and expr.value == expected)
            if not matches:
                raise ValueError('Order fill alert default differs from its contract.')
        if name != DISABLE:
            bindings.resolve(expr, close=node.operation in CLOSE_OPERATIONS)


class MessageBindings:
    """Inline pure aliases and keep only persistent scalar loads for replay."""

    def __init__(self, program):
        self.program = program
        self.declarations = None
        self.persistent = {}
        self.used = False

    def declaration(self, key):
        if self.declarations is None:
            self.declarations = {node.binding.binding_id: node for node in self.program.statements
                                 if isinstance(node, StoreIR) and node.declaration}
            self.modified = {node.binding.binding_id for node in ir_nodes(self.program.statements)
                             if isinstance(node, StoreIR) and not node.declaration}
        store = self.declarations.get(key)
        if store is None or store.binding.scope_id != 'scope:root' or store.binding.namespace:
            raise ValueError('Order fill messages require unconditional global scalar bindings.')
        binding = store.binding
        if (binding.value_type.base not in SCALARS or binding.mode not in ('bar', 'var')
                or binding.mode == 'bar' and key in self.modified):
            raise ValueError('Order fill messages require immutable scalar declarations or global scalar var bindings.')
        self.used = True
        return store

    def resolve(self, expression, *, close=False):
        remaining = 256
        local = set()

        def expand(node, depth=1, active=()):
            nonlocal remaining
            remaining -= 1
            if remaining < 0 or depth > 32:
                raise ValueError('Order fill message exceeds its expression budget.')
            deeper = depth + 1
            match node:
                case LiteralIR(value=value) if type(value) is not str or valid_message(value, dynamic=True):
                    return node
                case NAIR():
                    return node
                case ReferenceIR(contract=contract) if (contract.slot in FRAME_SLOTS or
                        contract.slot.startswith(('environment.syminfo.', 'environment.timeframe.'))):
                    return node
                case InputIR(definition=definition) if definition.input_type in SCALARS or definition.input_type in ('time', 'session'):
                    return node
                case HistoryIR(operand=source, offset=offset) if close and node.value_type.base in SCALARS:
                    return replace(node,operand=expand(source,deeper,active),offset=expand(offset,deeper,active))
                case UserCallIR() if close and node.value_type.base in SCALARS:
                    args = tuple(replace(a,expression=expand(a.expression,deeper,active)) for a in node.arguments)
                    added = {p.binding_id for p in node.parameters}
                    local.update(added)
                    body = []
                    for stmt in node.statements:
                        if (not isinstance(stmt,StoreIR) or not stmt.declaration or stmt.binding.mode!='bar'
                                or stmt.binding.value_type.base not in SCALARS):
                            raise ValueError('Fill function requires local scalar calculations.')
                        body.append(replace(stmt,expression=expand(stmt.expression,deeper,active)))
                        local.add(stmt.binding.binding_id)
                        added.add(stmt.binding.binding_id)
                    result=expand(node.result,deeper,active)
                    local.difference_update(added)
                    return replace(node,arguments=args,statements=tuple(body),result=result)
                case LoadIR(binding_id=key) if key in local:
                    return node
                case LoadIR(binding_id=key):
                    store = self.declaration(key)
                    if store.binding.mode == 'var':
                        self.persistent[key] = (False if store.binding.value_type.base == 'bool'
                                               and self.program.identity.language_version == 6 else None)
                        return node
                    if key in active:
                        raise ValueError('Order fill message dependencies contain a cycle.')
                    return expand(store.expression, deeper, (*active, key))
                case BinaryIR(left=left, right=right):
                    return replace(node, left=expand(left, deeper, active), right=expand(right, deeper, active))
                case ConditionalIR(condition=condition, when_true=yes, when_false=no):
                    return replace(node, condition=expand(condition, deeper, active),
                                   when_true=expand(yes, deeper, active), when_false=expand(no, deeper, active))
                case ConvertIR(operand=operand) | UnaryIR(operand=operand):
                    return replace(node, operand=expand(operand, deeper, active))
                case CallIR(operation=operation, arguments=args) if operation in CONVERSIONS or (
                        close and operation in REQUEST_OPERATIONS and node.value_type.base in SCALARS):
                    return replace(node, arguments=tuple(replace(arg, expression=expand(arg.expression, deeper, active))
                                                         for arg in args))
                case _:
                    raise ValueError('Order fill messages require pure scalar expressions over bar fields, inputs or admitted globals.')

        return expand(expression)
