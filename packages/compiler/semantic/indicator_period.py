"""Lower a declarative indicator timeframe through the pinned context scheduler."""

from dataclasses import fields, is_dataclass, replace
from packages.compiler.frontend import parser


def lower_period(binder, statements):
    version = binder.catalog.language_version
    if version < 4 or not statements or not isinstance(statements[0], parser.Call):
        return statements
    header = statements[0]
    if header.name != ('study' if version == 4 else 'indicator'):
        return statements
    period = 'resolution' if version == 4 else 'timeframe'
    gaps = period + '_gaps'
    count = 'calc_bars_count'
    names = (period,gaps,count) if version >= 5 else (period,gaps)
    values = {}
    def reject(node, text):
        binder.fail('PROFILE_UNCOVERED','INDICATOR_PERIOD',text,node.span)
    for arg in header.arguments:
        if arg.name not in names:
            continue
        if arg.name in values:
            binder.fail('LANGUAGE_INVALID','DUPLICATE_ARGUMENT',f'Duplicate {arg.name}.',arg.span)
        value = arg.expression
        kind = str if arg.name == period else bool if arg.name == gaps else int
        if not isinstance(value,parser.Literal) or type(value.value) is not kind:
            reject(arg,'The declaration period, gap flag and count require literals.')
        if arg.name == count and not 0 <= value.value <= 10000000:
            reject(arg,'Use 0..10000000 bars in an indicator declaration.')
        values[arg.name] = value.value
    if not values:
        return statements
    declaration = replace(header, arguments=tuple(a for a in header.arguments if a.name not in names))
    if period in values or values.get(count):
        pending = list(statements[1:])
        while pending:
            node = pending.pop()
            if isinstance(node,parser.Call) and (
                    node.name.split('.')[0] in ('label','line','box','linefill','polyline','table','array','map','matrix')
                    or node.name in ('alert','alertcondition','log.info','log.warning','log.error')):
                reject(node,'A declaration period cannot include drawings, shared mutable collections or side effects.')
            if isinstance(node,tuple):
                pending.extend(node)
            elif is_dataclass(node):
                pending.extend(getattr(node,f.name) for f in fields(node) if f.name != 'span')
    if not values.get(period) and not values.get(count):
        return (declaration, *statements[1:])
    # Let security specialize dependencies in their requested clock, including
    # stateful rolling calculations. Do not shift chart outputs after computing.
    def wrap(node, outer):
        # A wrapper must not share a call-site ID with either the series or plot.
        span = replace(node.span, start=outer.span.start, line=outer.span.line, column=outer.span.column)
        args = [parser.Argument(None,parser.Literal('',span),span),
                parser.Argument(None,parser.Literal(values.get(period,''),span),span),
                parser.Argument(None,node,span)]
        flag = 'barmerge.gaps_on' if values.get(gaps,True) else 'barmerge.gaps_off'
        args.append(parser.Argument('gaps',parser.Reference(flag,span),span))
        if values.get(count):
            args.append(parser.Argument(count,parser.Literal(values[count],span),span))
        return parser.Call('security' if version == 4 else 'request.security',tuple(args),span)

    bound = [declaration]
    for node in statements[1:]:
        if isinstance(node,parser.Function):
            bound.append(node)
            continue
        if isinstance(node,parser.Declaration) and node.mode == 'bar':
            from .inputs import is_input
            if isinstance(node.expression,parser.Call) and is_input(node.expression.name):
                bound.append(node)
                continue
            if isinstance(node.expression,parser.Call) and node.expression.name in ('plot','hline'):
                reject(node,'A timeframe declaration requires direct plot calls.')
            bound.append(node)
            continue
        if not isinstance(node,parser.Call) or node.name != 'plot':
            reject(node,'This indicator period requires a pure plot script.')
        arguments = []
        for i,arg in enumerate(node.arguments):
            if arg.name == 'series' or i == 0 and arg.name is None:
                arg = replace(arg,expression=wrap(arg.expression,node))
            elif not isinstance(arg.expression,parser.Literal) and not (
                    isinstance(arg.expression,parser.Reference) and arg.expression.name in binder.catalog.color_constants):
                reject(arg,'The indicator period currently requires fixed plot metadata.')
            arguments.append(arg)
        bound.append(replace(node,arguments=tuple(arguments)))
    return tuple(bound)
