"""Project the archived input overload's positions onto the existing settings ABI."""
from dataclasses import replace

from packages.compiler.frontend import parser
from packages.contracts.inputs import source_slots


def layout(call, version):
    args = call.arguments
    default = args[0].expression
    source = isinstance(default, parser.Reference) and default.name in source_slots(version)
    if version < 5:
        fields = ['defval', 'title', 'type']
        tag = getattr(args[2].expression, 'name', getattr(args[2].expression, 'value', None))
        tag = tag.removeprefix('input.') if isinstance(tag, str) else None
        if tag == 'source':
            if version == 4:
                fields.extend(('inline', 'group', 'tooltip'))
            return fields
        if tag in ('integer', 'float'):
            fields.extend(('minval', 'maxval', 'confirm', 'step'))
        else:
            fields.append('confirm')
        if version >= 3 and tag in ('integer', 'float', 'session', 'string'):
            fields.append('options')
        if version == 4:
            fields.extend(('tooltip', 'inline', 'group'))
        return fields

    fields = ['defval', 'title']
    if call.name in ('input.int', 'input.float'):
        if isinstance(args[2].expression, parser.InputOptions):
            fields.append('options')
        else:
            fields.extend(('minval', 'maxval', 'step'))
    if call.name in ('input.enum', 'input.session', 'input.string', 'input.timeframe'):
        fields.append('options')
    if call.name == 'input' and source:
        fields.extend(('inline', 'group', 'tooltip'))
    elif call.name == 'input.text_area':
        fields.extend(('tooltip', 'group'))
    else:
        fields.extend(('tooltip', 'inline', 'group'))
    if call.name not in ('input', 'input.source'):
        fields.append('confirm')
    fields.append('display')
    if version == 6:
        fields.append('active')
    if call.name == 'input.source':
        fields.append('confirm')
    return fields


def normalize(binder, node):
    call = node.expression
    version = binder.catalog.language_version
    positional = 3 if version < 5 else 2
    if len(call.arguments) <= positional or call.arguments[positional].name is not None:
        return node
    fields = layout(call, version)
    named = False
    args = []
    for i, arg in enumerate(call.arguments):
        if arg.name is not None:
            named = True
        elif named or i >= len(fields):
            binder.fail('LANGUAGE_INVALID', 'INPUT_DECLARATION', 'Unexpected positional input argument.', arg.span)
        else:
            arg = replace(arg, name=fields[i])
        args.append(arg)
    return replace(node, expression=replace(call, arguments=tuple(args)))
