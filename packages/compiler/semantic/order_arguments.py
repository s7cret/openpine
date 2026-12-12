"""Bind pinned positional order arguments and retain the original literal ABI."""
from dataclasses import replace

from packages.compiler.frontend import parser
from packages.contracts.wire import digest

LIMITS = dict.fromkeys(('id', 'from_entry', 'long', 'direction', 'oca_name'), 'series')
LIMITS['oca_type'] = 'input'


def install(catalog):
    catalog.order_positions = {}
    catalog.dynamic_orders = {}
    version = catalog.language_version
    for row in catalog.snapshot.references[version]['entries']:
        name = row['name']
        if row['category'] != 'functions' or name not in (
                'strategy.entry', 'strategy.order', 'strategy.close', 'strategy.close_all',
                'strategy.exit', 'strategy.cancel', 'strategy.cancel_all'):
            continue
        if version >= 3:
            names = tuple(p['name'] for p in row['parameters'] if version != 5 or p['name'] != 'when')
            if len(names) >= len(catalog.order_positions.get(name, ())):
                catalog.order_positions[name] = names
    for base in tuple(catalog.contracts.values()):
        if 'emits_order' not in base.effects:
            continue
        limits = tuple(LIMITS.get(pid.rsplit('.', 1)[1], limit)
                       for pid, limit in zip(base.parameter_ids, base.qualifier_limits, strict=True))
        if limits == base.qualifier_limits:
            continue
        # Keep alert suffixes at the end for the fill-time evaluator.
        oid = base.overload_id.replace('overload.', 'overload.dynamic-orders.', 1)
        variant = replace(base, overload_id=oid, assertion_id=base.assertion_id+'+dynamic-orders',
                          qualifier_limits=limits,
                          signature_sha256=digest({'base': base.signature_sha256, 'limits': limits}))
        catalog.contracts[oid] = variant
        catalog.dynamic_orders[base.overload_id] = variant


def normalize(binder, call):
    names = binder.catalog.order_positions.get(call.name)
    if names is None:
        return call
    args = []
    named = False
    for index, arg in enumerate(call.arguments):
        if arg.name is not None:
            named = True
        elif named:
            binder.fail('LANGUAGE_INVALID', 'POSITIONAL_AFTER_NAMED', 'Expected a named argument.', arg.span)
        elif index >= len(names):
            binder.fail('LANGUAGE_INVALID', 'TOO_MANY_ARGUMENTS', 'Too many order arguments.', arg.span)
        else:
            arg = replace(arg, name=names[index])
        args.append(arg)
    return replace(call, arguments=tuple(args))


def direction_expression(expr):
    if isinstance(expr, parser.Conditional):
        return direction_expression(expr.when_true) and direction_expression(expr.when_false)
    return isinstance(expr, parser.Reference) and expr.name in ('strategy.long', 'strategy.short')


def select(binder, call, signature, contract):
    variant = binder.catalog.dynamic_orders.get(contract.overload_id)
    if variant is None:
        return contract
    for index, arg in enumerate(call.arguments):
        if arg.name is None and index >= len(signature['parameters']):
            break
        name = arg.name or signature['parameters'][index]['name']
        expr = arg.expression
        if name in LIMITS and not isinstance(expr, parser.Literal):
            if isinstance(expr, parser.Reference) and expr.name in binder.catalog.constants:
                continue
            return variant
    return contract
