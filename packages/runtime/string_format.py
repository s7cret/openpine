"""Pine positional templates for scalars and arrays."""

import re

from packages.contracts.scalar_functions import ScalarError, format_decimal
from packages.contracts.script_strings import length_limit
from packages.runtime.series import KernelError


SPECIAL = re.compile(r"['{}]")
MASK = re.compile(r"(?P<currency>'\$')?(?P<whole>[#0]+(?:,[#0]{3})*|,[#0]{3})(?:\.(?P<fraction>0*#*))?(?P<percent>%)?")
DEFAULT = '#,###.###'
PRESETS = {'integer': '#,###', 'currency': "'$'#,###.00", 'percent': '#,###%'}


class FormatError(ValueError):
    pass


def number(value, pattern, budget):
    pattern = PRESETS.get(pattern, pattern)
    match = MASK.fullmatch(pattern)
    if match is None or not match['whole'] or len(match['whole']) > 256:
        raise FormatError('Unsupported str.format number pattern.')
    fraction = match['fraction']
    if fraction is not None and not 1 <= len(fraction) <= 256:
        raise FormatError('Numeric masks allow one to 256 fractional placeholders.')
    fraction = fraction or ''
    if value is None:
        return 'NaN'
    if type(value) not in (int, float):
        raise FormatError('The number modifier requires an int or float value.')

    text = format_decimal(value, len(fraction), fraction.count('0'), budget, percent=bool(match['percent']))
    negative = text.startswith('-')
    whole, dot, tail = text.removeprefix('-').partition('.')
    whole = whole.zfill(match['whole'].count('0'))
    if ',' in match['whole']:
        whole = ','.join(whole[max(0,i-3):i] for i in reversed(range(len(whole),0,-3)))
    sign = '-' if negative else ''
    prefix = '$' if match['currency'] else ''
    suffix = '%' if match['percent'] else ''
    return sign + prefix + whole + dot + tail + suffix


class ArrayItems:
    """Borrowed read-only view, valid only during the enclosing kernel call."""

    def __init__(self, items):
        self.items = items


def prepare_arrays(evaluation, node, arguments):
    for i, arg in enumerate(node.arguments):
        if arg.expression.value_type.base.startswith('array.') and arguments[i] is not None:
            obj = evaluation.heap.object(arguments[i], node)
            arguments[i] = ArrayItems(obj.items)


def placeholder(text, values, budget, limit):
    index_text, *options = (item.strip() for item in text.split(',', 2))
    if not index_text.isascii() or not index_text.isdecimal():
        raise FormatError('A str.format placeholder requires a nonnegative integer index.')
    index_text = index_text.lstrip('0') or '0'
    if len(index_text) > 2 or int(index_text) >= len(values):
        return '{' + text + '}'
    value = values[int(index_text)]
    if isinstance(value, ArrayItems):
        count = len(value.items)
        size = 2 + 2 * max(0, count - 1)
        budget.output(size, limit=limit)
        parts = []
        for item in value.items:
            part = scalar(item, options, budget)
            size += len(part)
            if size > limit:
                raise ScalarError('Formatted array exceeds the string budget before allocation.')
            budget.charge(1 + len(part))
            parts.append(part)
        return '[' + ', '.join(parts) + ']'
    return scalar(value, options, budget)


def scalar(value, options, budget):
    if options:
        if options[0] in ('date','time'):
            from .time_format import render as timestamp, TimeFormatError
            if type(value) is not int:
                raise FormatError('Date and time modifiers require integer Unix milliseconds.')
            styles = ({'short':'M/d/yy','medium':'MMM d, yyyy','long':'MMMM d, yyyy','full':'EEEE, MMMM d, yyyy'}
                      if options[0]=='date' else
                      {'short':'h:mm a','medium':'h:mm:ss a','long':'h:mm:ss a z','full':'h:mm:ss a z'})
            pattern = options[1] if len(options)==2 else 'medium'
            try:
                return timestamp(value, styles.get(pattern, pattern), 'UTC', budget)
            except TimeFormatError as error:
                raise FormatError(str(error)) from error
        if options[0] != 'number':
            raise FormatError('Expected number, date or time modifier.')
        return number(value, options[1] if len(options) == 2 else DEFAULT, budget)
    if value is None:
        return 'NaN'
    if type(value) is bool:
        return 'true' if value else 'false'
    if type(value) is str:
        return value
    return number(value, DEFAULT, budget)


def render(template, values, budget, *, version=4):
    limit = length_limit(version)
    budget.charge(1 + len(values))
    for value in (template, *values):
        if type(value) is str:
            if len(value) > limit:
                raise ScalarError(f'Scalar input string exceeds {limit} code points.')
            budget.charge(len(value))
    if template is None:
        return None

    parts = []
    size = 0

    def append(piece):
        nonlocal size
        size += len(piece)
        if size > limit:
            raise ScalarError(f'Scalar string exceeds {limit} code points before allocation.')
        budget.charge(len(piece))
        parts.append(piece)

    quoted = False
    position = 0
    while match := SPECIAL.search(template, position):
        index = match.start()
        append(template[position:index])
        character = match[0]
        position = index + 1
        if character == "'":
            if template.startswith("'", position):
                append("'")
                position += 1
            else:
                quoted = not quoted
        elif quoted:
            append(character)
        elif character == '{':
            # A quoted brace inside a number/date pattern is literal.
            protected = False
            for end in range(position, len(template)):
                if template[end] == "'":
                    protected = not protected
                if not protected and template[end] in '{}':
                    break
            else:
                raise FormatError('Unbalanced braces in str.format template.')
            if template[end] == '{':
                raise FormatError('Unbalanced braces in str.format template.')
            append(placeholder(template[position:end], values, budget, limit))
            position = end + 1
        elif version >= 6:
            append('}')
        else:
            raise FormatError('Unbalanced braces in str.format template.')
    if quoted:
        raise FormatError('Unclosed apostrophe quote in str.format template.')
    append(template[position:])
    return ''.join(parts)


def kernel(arguments, context):
    try:
        return render(arguments[0], arguments[1:], context.scalar_budget,
                      version=getattr(context, 'language_version', 4))
    except ScalarError as error:
        raise KernelError('SCALAR_LIMIT', str(error), 'rule.scalar') from error
    except FormatError as error:
        raise KernelError('STRING_FORMAT', str(error), 'rule.scalar') from error
