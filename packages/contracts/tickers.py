"""Fixed market identifiers constructed by Pine programs."""
from .heikin_ashi import OPERATION as HA, TICKER_PREFIX
from .synthetic_tickers import OPERATIONS, PREFIX, invoke as invoke_synthetic, market_and_view

NEW = 'ticker.new'
STANDARD = 'ticker.standard'
MODIFY = 'ticker.modify'
INHERIT = 'ticker.inherit'
SUFFIX = '.fixed-ticker.primary.prepared'
PARAMETERS = {NEW: ('prefix', 'ticker'), STANDARD: ('symbol',), MODIFY: ('tickerid',),
              INHERIT: ('from_tickerid', 'symbol')}


MODIFIERS = ('session','adjustment','backadjustment','settlement_as_close')
OPTIONS = (('regular','extended'),('none','splits','dividends'),('on','off','inherit'),('on','off','inherit'))
SEPARATOR = '~pine~'


def unpack(symbol):
    base,sep,tail = symbol.partition(SEPARATOR)
    fields = tail.split('.') if sep else ['']*4
    if not base or len(fields)!=4 or any(value and value not in allowed for value,allowed in zip(fields,OPTIONS)):
        raise ValueError('Invalid modified instrument identifier.')
    return base, fields


def modified(symbol, values):
    base,view=market_and_view(symbol)
    base,options=unpack(base)
    for i,value in enumerate(values):
        if value not in ('','inherit'):
            if value not in OPTIONS[i]:
                raise ValueError('Invalid ticker modifier '+MODIFIERS[i])
            options[i]=value
    result=base+SEPARATOR+'.'.join(options) if any(options) else base
    if len(result)>256:
        raise ValueError('Market identifier exceeds 256 characters.')
    if isinstance(view,str):
        return TICKER_PREFIX+result
    return view.ticker(result) if view else result


def names(version):
    if version >= 5:
        return {name: name for name in PARAMETERS}
    return {'tickerid': NEW} if version >= 1 else {}


def invoke(operation, arguments):
    if operation in OPERATIONS:
        return invoke_synthetic(operation, arguments)
    if any(type(value) is not str for value in arguments):
        raise ValueError('Ticker components must be defined strings.')
    if operation == NEW:
        if any(not value or ':' in value or any(ch.isspace() for ch in value) for value in arguments[:2]) or any(SEPARATOR in v for v in arguments[:2]):
            raise ValueError('Expected a nonempty exchange prefix and instrument name.')
        # The three-argument historical form has no adjustment slot.
        modifiers = arguments[2:]
        if len(modifiers) == 1:
            if modifiers[0] == '24x7':
                modifiers = ()  # syminfo.session in the historical profile
            elif modifiers[0] not in OPTIONS[0]:
                raise ValueError('Invalid historical session.')
        result = modified(':'.join(arguments[:2]), modifiers)
    elif operation == MODIFY:
        return modified(arguments[0],arguments[1:])
    elif operation == INHERIT:
        template, target = arguments
        if target.startswith((TICKER_PREFIX, PREFIX)):
            raise ValueError('Inheritance requires an ordinary destination symbol.')
        base, view = market_and_view(template)
        target=modified(target,unpack(base)[1])
        return view.ticker(target) if view is not None and not isinstance(view, str) else (
            invoke(HA, (target,)) if view else target)
    elif operation == STANDARD:
        base, _ = market_and_view(arguments[0])
        result, _ = unpack(base)
    elif operation == HA:
        if arguments[0].startswith(PREFIX):
            from dataclasses import astuple
            from .synthetic_tickers import LayeredView
            base, view = market_and_view(arguments[0])
            if isinstance(view, LayeredView):
                raise ValueError('Only one Heikin Ashi layer is supported.')
            return LayeredView(*astuple(view), 'after').ticker(base)
        if arguments[0].startswith(TICKER_PREFIX) or len(arguments[0]) > 256:
            raise ValueError('Expected one underlying market symbol.')
        return TICKER_PREFIX + arguments[0]
    else:
        raise ValueError('Unknown ticker constructor.')
    if len(result) > 256:
        raise ValueError('Market identifier exceeds 256 characters.')
    return result
