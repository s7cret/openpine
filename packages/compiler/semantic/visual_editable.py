"""Bind the source-only editable position before selecting existing render kernels."""
from dataclasses import replace
from packages.compiler.frontend import parser
from packages.contracts.visual_display import MINIMUM_VERSION
from .visual_display import boolean_condition


OFFSET_PREFIX = 'overload.computed-offset.'


def install_offsets(catalog):
    """Preserve the old input-offset ABI for all unchanged calls."""
    from packages.contracts.wire import digest

    if catalog.language_version < 5:
        return
    qualifier = 'series' if catalog.language_version == 5 else 'simple'
    for contract in tuple(catalog.contracts.values()):
        if 'emits_plot' not in contract.effects:
            continue
        for i, pid in enumerate(contract.parameter_ids):
            if not pid.endswith('.offset') or contract.qualifier_limits[i] != 'input':
                continue
            limits = list(contract.qualifier_limits)
            limits[i] = qualifier
            variant = replace(contract, qualifier_limits=tuple(limits),
                              overload_id=OFFSET_PREFIX + contract.overload_id,
                              assertion_id=contract.assertion_id + '.computed-offset',
                              signature_sha256=digest({'base': contract.signature_sha256, 'offset': qualifier}))
            catalog.contracts[variant.overload_id] = variant
            break


def positions(binder, call, version):
    name = call.name
    if name == 'fill':
        args = call.arguments

        def base(i):
            expr = args[i].expression
            if isinstance(expr, parser.ColorLiteral):
                return 'color'
            if isinstance(expr, parser.Literal):
                return 'bool' if type(expr.value) is bool else 'literal'
            if isinstance(expr, parser.Reference):
                binding = binder.resolver.references.get(id(expr))
                return getattr(getattr(binding, 'value_type', None), 'base', None)
            if isinstance(expr, parser.Unary) and expr.operator == 'not':
                return 'bool'
            return None

        hline = args and base(0) == 'hline_id'
        if version <= 4:
            # Gradient colors occupy the legacy title and editable slots.
            # Leave them positional for the binder's version diagnostic.
            if len(args) >= 6 and args[5].name is None and base(4) == base(5) == 'color':
                return 6, ()
            return 5, ('editable',) + (() if hline else ('show_last',)) + (('fillgaps',) if version == 4 else ())
        if len(args) >= 6 and args[5].name is None and base(4) != 'bool':
            return 7, ('display', 'fillgaps', 'editable')
        return 4, ('editable',) + (() if hline else ('show_last',)) + ('fillgaps', 'display')
    # The public August 2015 signature goes directly from join to editable.
    # The extra dataoffset column belongs to the chart client.
    start = {'plot': 10 if version <= 4 else 9,
             'plotbar': 6, 'plotcandle': 7, 'plotchar': 9 if version <= 4 else 8,
             'plotshape': 9 if version <= 4 else 8, 'plotarrow': 8 if version <= 4 else 7,
             'barcolor': 2, 'bgcolor': 3 if version <= 4 else 2, 'hline': 5}[name]
    tail = ['editable']
    if version >= 3 and name != 'hline':
        if name in ('plotchar', 'plotshape'):
            tail.append('size')
        tail.append('show_last')
        if name == 'plotcandle':
            tail.append('bordercolor')
        if name in ('barcolor', 'bgcolor'):
            tail.append('title')
    if version >= MINIMUM_VERSION[name]:
        tail.append('display')
    if version >= 5 and name.startswith('plot'):
        tail.extend(('format', 'precision'))
    if version >= 5 and (name.startswith('plot') or name == 'bgcolor'):
        tail.append('force_overlay')
    if version == 6 and name == 'plot':
        tail.append('linestyle')
    return start, tail


def extract(binder, call):
    if call.name not in MINIMUM_VERSION:
        return call, None
    version = binder.catalog.language_version
    start, tail = positions(binder, call, version)
    available = (version >= 3 or call.name in ('plotbar', 'plotcandle', 'plot', 'fill', 'bgcolor')
                 or version == 1 and call.name in ('hline', 'barcolor'))
    editable, args, named = None, [], False
    for i, arg in enumerate(call.arguments):
        if arg.name is not None:
            named = True
        elif named:
            binder.fail('LANGUAGE_INVALID', 'POSITIONAL_AFTER_NAMED', 'Positional argument after named argument.', arg.span)
        elif i >= start and i - start < len(tail) and available:
            arg = replace(arg, name=tail[i-start])
        if arg.name != 'editable':
            args.append(arg)
            continue
        if editable is not None or not available:
            binder.fail('LANGUAGE_INVALID', 'VISUAL_EDITABLE_ARGUMENT', 'Duplicate or unavailable editable argument.', arg.span)
        editable = binder.expression(arg.expression)
        if not boolean_condition(binder, editable) or version < 6 and editable.value_type.qualifier != 'const':
            binder.fail('LANGUAGE_INVALID', 'VISUAL_EDITABLE_VALUE',
                        'Use a constant bool or, in Pine v6, a boolean input.', arg.span)
    return replace(call, arguments=tuple(args)), editable
