"""Project archived presentation arguments without changing legacy input records."""
from dataclasses import replace
from packages.compiler.frontend import parser
from packages.contracts.inputs import INPUT_DESTINATIONS, active_value, validate_definition
from packages.contracts.model import (EnumInputDefinition, PresentedInputDefinition,
                                      PresentedEnumInputDefinition)


def scalar_constant(binder, expression, fail):
    """Fold pure input metadata, without invoking runtime functions or series."""
    from packages.contracts.inputs import scalar
    from packages.contracts.scalar_ops import binary
    from .binder import BoundLiteral, BoundUnary, BoundBinary, BoundLoad, BoundConditional, BoundConversion

    cache = {}
    bindings = binder.shared.get('constant_bindings', {})

    def visit(value, depth=0):
        base = value.value_type.base
        if depth > 32 or base not in ('bool', 'int', 'float', 'string') or value.value_type.qualifier != 'const':
            fail('Expected a bounded scalar constant.')
        if isinstance(value, BoundLiteral):
            result = value.value
        elif isinstance(value, BoundLoad) and value.binding.binding_id in bindings:
            key = value.binding.binding_id
            if key not in cache:
                cache[key] = visit(bindings[key], depth + 1)
            result = cache[key]
        elif isinstance(value, BoundUnary):
            operand = visit(value.operand, depth + 1)
            result = not operand if value.operator == 'not' else -operand if value.operator == '-' else operand
        elif isinstance(value, BoundBinary):
            result = binary(value.operator, visit(value.left, depth + 1), visit(value.right, depth + 1),
                            base, binder.catalog.policy)
        elif isinstance(value, BoundConversion) and base == 'float':
            result = float(visit(value.operand, depth + 1))
        elif isinstance(value, BoundConditional):
            result = visit(value.when_true if visit(value.condition, depth + 1) else value.when_false, depth + 1)
        else:
            fail('Unsupported scalar constant expression.')
        return scalar(base, result, version=binder.catalog.language_version)

    return visit(binder.expression(expression))


def present(binder, node, bind_base):
    version = binder.catalog.language_version
    call = node.expression

    def fail(message):
        binder.fail('PROFILE_UNCOVERED', 'INPUT_DECLARATION', message, call.span, 'rule.inputs')

    options, rest = {}, []
    named = False
    for argument in call.arguments:
        key = argument.name
        if key is not None:
            named = True
        elif named:
            fail('Positional input arguments must precede named arguments.')
        if key not in ('active', 'display', 'confirm'):
            rest.append(argument)
            continue
        if key in options:
            fail('Duplicate input argument: ' + key)
        options[key] = argument.expression

    def destinations(expr):
        if isinstance(expr, parser.Reference):
            if expr.name == 'display.all':
                return set(INPUT_DESTINATIONS)
            if expr.name == 'display.none':
                return set()
            if expr.name in ('display.status_line', 'display.data_window'):
                return {expr.name.split('.')[1]}
        if isinstance(expr, parser.Binary) and expr.operator in ('+', '-'):
            left, right = destinations(expr.left), destinations(expr.right)
            return left | right if expr.operator == '+' else left - right
        fail('Input display supports all, none, status_line and data_window.')

    earlier = binder.shared.setdefault('activation_input_defaults', {})

    def predicate(expr):
        if isinstance(expr, parser.Literal) and type(expr.value) is bool:
            return ('true' if expr.value else 'false',)
        if isinstance(expr, parser.Reference) and 'input:' + expr.name in earlier:
            value = binder.expression(expr)
            if value.value_type.qualifier == 'input' and value.value_type.base == 'bool':
                return ('input:' + expr.name,)
        if isinstance(expr, parser.Call) and expr.name == 'bool' and len(expr.arguments) == 1:
            ref = expr.arguments[0].expression
            if isinstance(ref, parser.Reference) and type(earlier.get('input:' + ref.name)) in (int,float):
                binder.expression(expr)  # Validate the cast and argument name.
                return ('bool:input:' + ref.name,)
        if isinstance(expr, parser.Unary) and expr.operator == 'not':
            return (*predicate(expr.operand), 'not')
        if isinstance(expr, parser.Binary) and expr.operator in ('and', 'or', '==', '!='):
            return (*predicate(expr.left), *predicate(expr.right), expr.operator)
        fail('active requires a boolean literal or earlier boolean inputs.')

    bound = bind_base(binder, replace(node, expression=replace(call, arguments=tuple(rest))))
    definition = bound.definition
    confirm = False
    if 'confirm' in options:
        value = options['confirm']
        confirm = scalar_constant(binder, value, fail)
        if type(confirm) is not bool:
            fail('confirm requires a constant boolean.')
        if version >= 5 and call.name == 'input':
            fail('Use a typed input for confirmation.')
    display = set()
    if 'display' in options:
        if version < 5:
            fail('Input display requires Pine v5 or later.')
        display = destinations(options['display'])
    elif version >= 5 and definition.input_type not in ('bool', 'color'):
        display = set(INPUT_DESTINATIONS)
    tokens = ()
    if 'active' in options:
        if version != 6:
            fail('Input active requires Pine v6.')
        tokens = predicate(options['active'])
        if len(tokens) > 64:
            fail('Input activation supports up to 64 tokens.')
        definition = replace(definition, active=active_value(tokens, earlier))
        if isinstance(options['active'], parser.Literal):
            tokens = ()
    if confirm or 'display' in options or tokens:
        record = PresentedEnumInputDefinition if isinstance(definition, EnumInputDefinition) else PresentedInputDefinition
        definition = record(**vars(definition), display=tuple(k for k in INPUT_DESTINATIONS if k in display),
                            confirm=confirm, active_when=tokens)
    validate_definition(definition, version)
    if definition.input_type in ('int','float','bool'):
        earlier[definition.input_id] = definition.default
    return replace(bound, definition=definition)
