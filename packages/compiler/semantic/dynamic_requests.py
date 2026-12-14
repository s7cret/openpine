"""Bind the versioned request mode without changing runtime declaration arguments."""
from dataclasses import replace

from packages.compiler.frontend import parser
from packages.contracts import ValueType
from packages.contracts.model import default_dynamic_requests


def normalize_declaration(binder, call):
    """Bind positional and named mode declarations to the same pinned fields."""
    version = binder.catalog.language_version
    if version < 5 and call.name != 'study' and not (version == 4 and call.name == 'strategy') or version >= 5 and call.name == 'study':
        return call
    indicator = call.name in ('study', 'indicator')
    first = (5 if version < 4 else 6) if indicator else 1
    positional = len(call.arguments) > first and call.arguments[first].name is None
    options = {'dynamic_requests'}
    if not indicator and version >= 5:
        options.update(('risk_free_rate','calc_bars_count','fill_orders_on_standard_ohlc'))
    if indicator:
        options.add('max_bars_back')
        if version in (3,4):
            options.add('linktoseries')
        if version == 4:
            options.update(('resolution', 'resolution_gaps'))
        if version >= 5:
            options.update(('timeframe', 'timeframe_gaps', 'calc_bars_count'))
    if not positional and not any(arg.name in options for arg in call.arguments):
        return call
    row, = (r for r in binder.catalog.snapshot.references[version]['entries']
            if r['category'] == 'functions' and r['name'] == call.name)
    parameters = row['parameters']
    if version >= 5 and parameters[15 if indicator else 31]['name'] != 'dynamic_requests':
        binder.fail('SPEC_UNRESOLVED', 'DYNAMIC_REQUESTS_SIGNATURE', 'Unexpected declaration layout.', call.span)
    # These options currently have only their omitted behavior in the engine.
    # Project a literal default only; a non-default must reach a diagnostic.
    defaults = {'max_bars_back': 0}
    if version >= 5 and indicator:
        defaults['calc_bars_count'] = 0
    if indicator:
        if version == 4:
            defaults.update(resolution='', resolution_gaps=True)
        if version >= 5:
            defaults.update(timeframe='', timeframe_gaps=True)
    elif version >= 5:
        defaults.update(fill_orders_on_standard_ohlc=False)
    args = []
    seen = set()
    named = False
    linked = None
    for index, arg in enumerate(call.arguments):
        name = arg.name
        if name is None:
            if named:
                binder.fail('LANGUAGE_INVALID', 'POSITIONAL_AFTER_NAMED', 'Positional arguments must precede named arguments.', arg.span)
            if index >= len(parameters):
                binder.fail('LANGUAGE_INVALID', 'TOO_MANY_ARGUMENTS', 'Too many declaration arguments.', arg.span)
            name = parameters[index]['name']
            if name == 'calc_on_every_history_tick':
                binder.fail('LANGUAGE_INVALID', 'HISTORY_TICK_NAMED', 'calc_on_every_history_tick requires a named argument.', arg.span)
        else:
            named = True
        if name in seen:
            binder.fail('LANGUAGE_INVALID', 'DUPLICATE_ARGUMENT', 'Argument supplied more than once.', arg.span)
        seen.add(name)
        node = arg.expression
        if name == 'linktoseries' and name in options:
            if not isinstance(node,parser.Literal) or type(node.value) is not bool:
                binder.fail('LANGUAGE_INVALID','CHART_LINK_VALUE','linktoseries requires a literal bool.',arg.span)
            if node.value:
                linked = arg
            continue
        if name in defaults:
            default = defaults[name]
            if (name == 'max_bars_back' and isinstance(node, parser.Literal)
                    and type(node.value) is int and 1 <= node.value <= 100000):
                args.append(replace(arg, name=name))
                continue
            if name == 'timeframe' and isinstance(node, parser.Reference) and node.name == 'timeframe.period':
                continue
            if (isinstance(node, parser.Literal) and node.value == default
                    and (type(node.value) is type(default) or name in ('margin_long', 'margin_short')
                         and type(node.value) is float)):
                continue
            if not indicator and name in ('margin_long','margin_short','backtest_fill_limits_assumption'):
                args.append(replace(arg, name=name))
                continue
            binder.fail('PROFILE_UNCOVERED', 'DECLARATION_OPTION', f'Only the default {name} is supported here.', arg.span)
        if (name == 'currency' and call.name == 'strategy' and isinstance(node, parser.Reference)
                and node.name == ('syminfo.currency' if version == 6 else 'currency.NONE')):
            continue
        args.append(replace(arg, name=name) if arg.name is None else arg)
    if linked is not None:
        # In this renderer scale.none shares the chart price domain and requires overlay.
        scale = next((arg for arg in args if arg.name == 'scale'), None)
        if scale is None:
            args.append(replace(linked, name='scale', expression=parser.Reference('scale.none', linked.span)))
        elif not isinstance(scale.expression,parser.Reference) or scale.expression.name != 'scale.none':
            binder.fail('LANGUAGE_INVALID','CHART_LINK_SCALE','linktoseries cannot use an independent scale.',scale.span)
    return replace(call, arguments=tuple(args))


def check_target_mode(binder, call, expressions):
    version = binder.catalog.language_version
    if version < 5 or binder.shared.get('dynamic_requests', default_dynamic_requests(version)):
        return
    for index, (arg, expression) in enumerate(zip(call.arguments, expressions, strict=True)):
        target = arg.name in ('symbol', 'timeframe') if arg.name is not None else index < 2
        if target and expression.value_type == ValueType('string', 'series'):
            binder.fail('LANGUAGE_INVALID', 'ARGUMENT_QUALIFIER',
                        'A series symbol or timeframe requires dynamic_requests=true.', arg.span)


def bind_declaration(binder, call, expressions):
    matches = [i for i, arg in enumerate(call.arguments) if arg.name == 'dynamic_requests']
    index = matches[0]
    span = call.arguments[index].span
    if binder.catalog.language_version < 5:
        binder.fail('LANGUAGE_INVALID', 'DYNAMIC_REQUESTS_VERSION',
                    'dynamic_requests is available in Pine v5 and v6.', span)
    if len(matches) > 1:
        binder.fail('LANGUAGE_INVALID', 'DUPLICATE_ARGUMENT', 'Argument supplied more than once.', call.arguments[matches[1]].span)
    for arg in call.arguments[index+1:]:
        if arg.name is None:
            binder.fail('LANGUAGE_INVALID', 'POSITIONAL_AFTER_NAMED', 'Positional arguments must precede named arguments.', arg.span)
    node = expressions[index]
    if node.value_type != ValueType('bool'):
        binder.fail('LANGUAGE_INVALID', 'DYNAMIC_REQUESTS_TYPE', 'dynamic_requests requires a const bool.', span)
    try:
        mode = constant_bool(binder, node)
    except (ValueError, ArithmeticError):
        binder.fail('PROFILE_UNCOVERED', 'DYNAMIC_REQUESTS_CONST', 'Unsupported constant expression for dynamic_requests.', span)
    if type(mode) is not bool:
        binder.fail('LANGUAGE_INVALID', 'DYNAMIC_REQUESTS_TYPE', 'dynamic_requests requires a const bool.', span)
    binder.shared['dynamic_requests'] = mode
    return replace(call, arguments=call.arguments[:index] + call.arguments[index+1:]), expressions[:index] + expressions[index+1:]


def constant_bool(binder, node):
    from .array_order import constant
    from .binder import BoundBinary, BoundConditional, BoundLoad, BoundUnary

    if isinstance(node, BoundUnary) and node.operator == 'not':
        return not constant_bool(binder, node.operand)
    if isinstance(node, BoundBinary) and node.operator in ('and', 'or'):
        left = constant_bool(binder, node.left)
        if binder.catalog.policy.logical_evaluation == 'lazy':
            if node.operator == 'and' and not left or node.operator == 'or' and left:
                return left
        right = constant_bool(binder, node.right)
        return left and right if node.operator == 'and' else left or right
    if isinstance(node, BoundConditional):
        branch = node.when_true if constant_bool(binder, node.condition) else node.when_false
        return constant_bool(binder, branch)
    if isinstance(node, BoundLoad):
        stored = binder.shared.get('constant_bindings', {}).get(node.binding.binding_id)
        if stored is not None:
            return constant_bool(binder, stored)
    return constant(binder, node)
