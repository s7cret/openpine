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
    # Use the archived declaration order before removing the period arguments.
    # Later positional parameters (e.g. max_boxes_count) must keep their names.
    first = 9 if version==4 else 7
    if len(header.arguments)>first and header.arguments[first].name is None:
        row, = (r for r in binder.catalog.snapshot.references[version]['entries']
                if r['category']=='functions' and r['name']==header.name)
        normalized=[]
        for i,arg in enumerate(header.arguments):
            if arg.name is None and i>=first:
                if any(a.name for a in header.arguments[:i]):
                    binder.fail('LANGUAGE_INVALID','POSITIONAL_AFTER_NAMED','Positional arguments must precede named arguments.',arg.span)
                if i>=len(row['parameters']):
                    binder.fail('LANGUAGE_INVALID','TOO_MANY_ARGUMENTS','Too many declaration arguments.',arg.span)
                arg=replace(arg,name=row['parameters'][i]['name'])
            normalized.append(arg)
        header=replace(header,arguments=tuple(normalized))
    named=False
    for arg in header.arguments:
        if arg.name is not None:
            named=True
        elif named:
            binder.fail('LANGUAGE_INVALID','POSITIONAL_AFTER_NAMED','Positional arguments must precede named arguments.',arg.span)
        if arg.name not in names:
            continue
        if arg.name in values:
            binder.fail('LANGUAGE_INVALID','DUPLICATE_ARGUMENT',f'Duplicate {arg.name}.',arg.span)
        value = arg.expression
        if arg.name=='timeframe' and isinstance(value,parser.Reference) and value.name=='timeframe.period':
            values[arg.name]=''
            continue
        kind = str if arg.name == period else bool if arg.name == gaps else int
        if not isinstance(value,parser.Literal) or type(value.value) is not kind:
            reject(arg,'The declaration period, gap flag and count require literals.')
        if arg.name == count and not 0 <= value.value <= 10000000:
            reject(arg,'Use 0..10000000 bars in an indicator declaration.')
        values[arg.name] = value.value
    if not values:
        return statements
    declaration = replace(header, arguments=tuple(a for a in header.arguments if a.name not in names))
    occupied = set()
    if period in values or values.get(count):
        pending = list(statements[1:])
        while pending:
            node = pending.pop()
            if isinstance(getattr(node,'name',None), str):
                occupied.add(node.name.split('.')[0])
            if isinstance(node,parser.Call) and (
                    node.name.split('.')[0] in ('label','line','box','linefill','polyline','table')
                    or node.name in ('alert','alertcondition','log.info','log.warning','log.error')):
                reject(node,'A declaration period cannot include drawings or side effects.')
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

    from .inputs import is_input
    def unique(prefix):
        while prefix in occupied:
            prefix += '_'
        occupied.add(prefix)
        return prefix

    # One private computation per period bar, including var state, controls,
    # and dynamic paint. Capture each plotted value where its call was written
    # so a later assignment cannot retroactively affect it.
    outer, body, visuals, samples, targets = [declaration], [], [], [], []
    positions = {
        'plot': (0,2), 'plotshape': (0,4,7), 'plotchar': (0,4,7),
        'fill': (2,), 'plotarrow': (0,2,3), 'barcolor': (0,), 'bgcolor': (0,),
        'plotbar': (0,1,2,3,5), 'plotcandle': (0,1,2,3,5,6,9),
    }
    dynamic = {'series','open','high','low','close','color','textcolor','colorup','colordown','wickcolor','bordercolor'}
    for statement in statements[1:]:
        if isinstance(statement,(parser.Function,parser.ObjectType,parser.EnumType)):
            outer.append(statement)
            continue
        bind = isinstance(statement,parser.Declaration)
        node = statement.expression if bind else statement
        if bind and isinstance(node,parser.Call) and is_input(node.name):
            outer.append(statement)
            continue
        if not isinstance(node,parser.Call) or node.name not in positions:
            if isinstance(node,parser.Call) and node.name == 'hline':
                visuals.append(statement)
            else:
                body.append(statement)
            continue
        arguments = []
        for i,arg in enumerate(node.arguments):
            selected = arg.name in dynamic if arg.name is not None else i in positions[node.name]
            if selected and (arg.name in ('color','wickcolor','textcolor','bordercolor','colorup','colordown')
                             or i > (3 if node.name in ('plotbar','plotcandle') else 0)):
                if isinstance(arg.expression,parser.Reference) and arg.expression.name in binder.catalog.color_constants:
                    selected = False
            if selected:
                span = arg.expression.span
                local = unique(f'_period_local_{span.start}')
                output = unique(f'_period_value_{span.start}')
                body.append(parser.Declaration(local,None,'bar',arg.expression,span))
                samples.append(parser.Reference(local,span))
                targets.append(parser.Declaration(output,None,'bar',arg.expression,span))
                arg = replace(arg,expression=parser.Reference(output,span))
            arguments.append(arg)
        call = replace(node,arguments=tuple(arguments))
        visuals.append(replace(statement,expression=call) if bind else call)
    if not 1 <= len(samples) <= 16:
        reject(header,'A declaration period requires one to sixteen returned plot components.')
    span = header.span
    name = unique('_period_calculation')
    tail = samples[0] if len(samples)==1 else parser.TupleExpression(tuple(samples),span)
    function = parser.Function(name,(),(*body,parser.ExpressionStatement(tail,span)),span)
    sample = parser.Call(name,(),span)
    request = wrap(sample,header)
    # Give the generated request a distinct span from the header and UDF call.
    request = replace(request,span=replace(span,end=span.end-1,end_column=span.end_column-1))
    output = (replace(targets[0],expression=request) if len(targets)==1 else
              parser.TupleDeclaration(tuple(targets),request,span))
    return (*outer,function,output,*visuals)
