"""Bind pinned positional order arguments and retain the original literal ABI."""
from dataclasses import replace

from packages.compiler.frontend import parser
from packages.contracts.wire import digest

LIMITS = dict.fromkeys(('id', 'from_entry', 'long', 'direction', 'oca_name'), 'series')
LIMITS['oca_type'] = 'input'

# June 2015 client registrations. The trailing condition maps onto the
# broker's existing when slot. The two spellings cannot be combined.
ARCHIVE_SHA256 = '0af755bdb1db4ff2c9c62486b0c860ec5ee54e22309f6c56935dbb65e82b7c0c'
ENTRY = ('id', 'long', 'qty', 'limit', 'stop', 'oca_name', 'oca_type', 'comment', 'condition')
ARCHIVE_POSITIONS = {
    'strategy.entry': ENTRY,
    'strategy.order': ENTRY,
    'strategy.exit': ('id', 'from_entry', 'qty', 'qty_percent', 'profit', 'limit', 'loss', 'stop',
                      'trail_price', 'trail_points', 'trail_offset', 'oca_name', 'comment', 'condition'),
    'strategy.close': ('id', 'condition'),
    'strategy.cancel': ('id', 'condition'),
    'strategy.close_all': ('condition',),
    'strategy.cancel_all': ('condition',),
}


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
    if version in (1, 2):
        from .trade_comments import add_comments
        # Desktop v2 reports nine slots. The comment precedes the final
        # predicate, as in the early registration, but the name is when.
        positions_by_name = ARCHIVE_POSITIONS if version == 1 else {
            name: (*ARCHIVE_POSITIONS[name][:-1], 'when')
            for name in ('strategy.entry', 'strategy.order', 'strategy.exit')}
        catalog.order_positions.update(positions_by_name)
        for name, positions in positions_by_name.items():
            if 'comment' not in positions:
                continue
            evidence = dict(archive_sha256=ARCHIVE_SHA256, name=name,
                            parameters=[dict(name=field) for field in positions])
            variants = {contract.overload_id: (signature, contract) for signature, contract in (
                *catalog.signatures[name], *(mapping[name] for mapping in
                    (catalog.pending_entries, catalog.partial_exits, catalog.order_groups, catalog.trailing)
                    if name in mapping))}
            for signature, base in variants.values():
                add_comments(catalog, name, signature, base, evidence)
    if version in (1, 2):
        catalog.order_positions['strategy'] = ('title', 'shorttitle', 'overlay', 'precision', 'scale', 'pyramiding')
    if version == 2:
        # In v2 the trailing predicate is named when. Keep the existing
        # default and IR slot, including for the two commands without IDs.
        for command in ('cancel', 'close'):
            catalog.order_positions['strategy.' + command] = ('id', 'when')
            catalog.order_positions['strategy.' + command + '_all'] = ('when',)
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
        if binder.catalog.language_version == 1 and arg.name == 'condition':
            arg = replace(arg, name='when')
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
