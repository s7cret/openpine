"""Bind archive requests to the existing confirmed daily snapshot evaluator."""

from packages.compiler.frontend import parser
from packages.contracts import HISTORICAL_PROFILE_ID
from packages.contracts.contexts import request_policy
from packages.contracts.legacy_data import PARAMETERS, quandl_symbol, seed_symbol, supported

from . import requests


def bind(binder, call, top_level):
    version = binder.catalog.language_version
    if not supported(call.name, version):
        binder.fail('LANGUAGE_INVALID','LEGACY_DATA_VERSION','This request is unavailable in this Pine version.',call.span)
    policy = request_policy(version)
    if policy['name'] not in binder.catalog.signatures:
        binder.fail('PROFILE_UNCOVERED','LEGACY_DATA_PROFILE',f'Select {HISTORICAL_PROFILE_ID} for local data requests.',call.span)
    parameters = PARAMETERS[call.name]
    values = {}
    named = False
    for position, argument in enumerate(call.arguments):
        if argument.name is not None:
            named = True
            key = argument.name
        elif not named and position < len(parameters):
            key = parameters[position]
        else:
            key = None
        if key not in parameters or key in values:
            binder.fail('LANGUAGE_INVALID','LEGACY_DATA_ARGUMENT','Invalid, repeated or misplaced request argument.',argument.span)
        values[key] = argument.expression

    def literal(key, kind, default=None):
        expression = requests.fixed_option(binder, values.get(key))
        if expression is None and default is not None:
            return default
        if not isinstance(expression,parser.Literal) or type(expression.value) is not kind:
            binder.fail('PROFILE_UNCOVERED','LEGACY_DATA_ARGUMENT',f'{key} requires a literal {kind.__name__}.',
                        expression.span if expression is not None else call.span)
        return expression.value

    def component(key):
        if key not in values:
            binder.fail('LANGUAGE_INVALID','LEGACY_DATA_ARGUMENT',f'Missing {key}.',call.span)
        return requests.fixed_option(binder, values[key])

    def joined(prefix, left, right):
        expr = parser.Literal(prefix,call.span)
        for part in (left,parser.Literal('/',call.span),right):
            expr = parser.Binary('+',expr,part,call.span)
        return expr

    from packages.contracts.legacy_data import SEED_PREFIX, QUANDL_PREFIX
    seed = call.name == 'request.seed'
    try:
        if seed:
            source, feed = component('source'), component('symbol')
            if isinstance(source,parser.Literal) and isinstance(feed,parser.Literal):
                symbol = parser.Literal(seed_symbol(source.value,feed.value),call.span)
            else:
                symbol = joined(SEED_PREFIX,source,feed)
            expression = values.get('expression')
            if expression is None:
                binder.fail('LANGUAGE_INVALID','LEGACY_DATA_ARGUMENT','Missing Pine Seeds expression.',call.span)
        else:
            dataset = component('ticker')
            column = component('index') if 'index' in values else parser.Literal(0,call.span)
            if isinstance(dataset,parser.Literal) and isinstance(column,parser.Literal):
                symbol = parser.Literal(quandl_symbol(dataset.value,column.value),call.span)
            else:
                if isinstance(column,parser.Literal):
                    quandl_symbol('DB/CODE',column.value)
                    text = parser.Literal(str(column.value),column.span)
                else:
                    info = binder.resolver.references.get(id(column))
                    if info is not None and info.value_type is not None and info.value_type.base != 'int':
                        binder.fail('LANGUAGE_INVALID','LEGACY_DATA_ARGUMENT','Column index must be an integer.',column.span)
                    text = parser.Call('str.tostring' if version>=5 else 'tostring',
                                       (parser.Argument(None,column,column.span),),column.span)
                symbol = joined(QUANDL_PREFIX,dataset,text)
            expression = parser.Reference('close',call.span)
    except ValueError as error:
        binder.fail('PROFILE_UNCOVERED','LEGACY_DATA_ARGUMENT',str(error),call.span)
    if seed:
        gaps = parser.Reference('barmerge.gaps_on',call.span)
    elif version == 4:
        gaps = parser.Literal(literal('gaps',bool,False),call.span)
    else:
        gaps = values.get('gaps',parser.Reference('barmerge.gaps_off',call.span))
    arguments = [
        parser.Argument(None,symbol,call.span),
        parser.Argument(None,parser.Literal('D',call.span),call.span),
        parser.Argument(None,expression,expression.span),
        parser.Argument('gaps',gaps,gaps.span),
    ]
    if 'ignore_invalid_symbol' in values or 'calc_bars_count' in values:
        ignore = (values['ignore_invalid_symbol'] if seed and 'ignore_invalid_symbol' in values else
                  parser.Literal(literal('ignore_invalid_symbol',bool,False),call.span))
        arguments.append(parser.Argument('ignore_invalid_symbol',ignore,ignore.span))
    if 'calc_bars_count' in values:
        count = values['calc_bars_count']
        arguments.append(parser.Argument('calc_bars_count',count,count.span))
    signature, contract = binder.catalog.signatures[policy['name']][0]
    return requests.bind(binder,parser.Call(policy['name'],tuple(arguments),call.span),signature,contract,top_level,seed=seed)
