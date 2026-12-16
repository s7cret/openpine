"""Install only the separately reviewed historical market strategy signatures."""

from packages.contracts import CallContract,ReferenceContract,ValueType
from packages.contracts.trading import strategy_policy
from .specification import SpecError,value_sha
from packages.compiler.frontend import parser
from dataclasses import replace


def install(catalog):
    if not catalog.snapshot.strategies or 'close' not in catalog.references:return
    version=catalog.language_version;row=catalog.snapshot.strategies['versions'][str(version)]
    policy=strategy_policy(version)
    if row['policy']!=policy:raise SpecError('IMPLEMENTATION_MISSING','Strategy policy is not implemented.')
    catalog.constants.update({'strategy.fixed':'fixed','strategy.commission.percent':'percent'})
    if version>=2:catalog.constants.update({'strategy.long':True if version<5 else 'long','strategy.short':False if version<5 else 'short'})
    for name in ('position_size','position_avg_price','equity'):
        identity=f'openpine.strategy.v{version}.{name}'
        catalog.references['strategy.'+name]=ReferenceContract('symbol.'+identity,'assertion.'+identity,value_sha(row),
            'strategy.'+name,ValueType('float','series'))
    # Header optional values are named-only; their original Pine positional
    # offsets differ between versions and unsupported parameters are not aliases.
    apis=[('strategy','simulation.strategy',[
        ('title','string','const',None),('overlay','bool','const',False),('pyramiding','int','const',0),
        ('default_qty_type','string','const','fixed' if version<6 else 'percent_of_equity'),
        ('default_qty_value','float','const',1.0),('initial_capital','float','const',float(policy['initial_capital'])),
        ('slippage','int','const',0),('commission_type','string','const','percent'),('commission_value','float','const',0.0)],('declaration',)),
        ('strategy.entry','simulation.entry',[('id','string','const',None),
            (policy['direction_parameter'],'bool' if version<5 else 'string','const',None),('qty','float','series',{'kind':'na'})]
            +([('when','bool','series',True)] if version<6 else []),('emits_order',)),
        ('strategy.close','simulation.close',[('id','string','const',None)]
            +([('when','bool','series',True)] if version<6 else []),('emits_order',))]
    for name,operation,parameters,effects in apis:
        oid=f'overload.openpine.strategy.v{version}.{name}'
        params=[{'name':n,'parameter_id':f'parameter.{oid}.{n}','requiredness':{'state':'required' if d is None else 'optional'},
            'default':{'kind':'none'} if d is None else d if type(d) is dict else {'kind':'literal','value':d}} for n,_,_,d in parameters]
        signature={'parameters':params,'binding':{'named':True},'effects':list(effects)}
        contract=CallContract('symbol.'+oid,oid,'assertion.'+oid,value_sha(row),operation,
            tuple(p['parameter_id'] for p in params),tuple((t,) for _,t,_,_ in parameters),tuple(q for _,_,q,_ in parameters),
            None,effects,ValueType('void'),'fixed')
        catalog.contracts[oid]=contract;catalog.signatures[name]=[(signature,contract)]
    from .exits import install as install_exits
    install_exits(catalog)
    from .partial_exits import install as install_partial
    install_partial(catalog)
    from .pending_entries import install as install_pending
    install_pending(catalog)
    from .lots import install as install_lots
    install_lots(catalog)
    from .order_groups import install as install_order_groups
    install_order_groups(catalog)
    from .trailing import install as install_trailing
    install_trailing(catalog)
    from .economics import install as install_economics
    install_economics(catalog)
    from .risk import install as install_risk
    install_risk(catalog)
    from .performance import install as install_performance
    install_performance(catalog)
    from .intrabar import install as install_intrabar
    install_intrabar(catalog)
    from .strategy_cycle import install as install_cycle
    install_cycle(catalog)
    from .magnifier import install as install_magnifier
    install_magnifier(catalog)
    from .fill_alerts import install as install_fill_alerts
    install_fill_alerts(catalog)
    from .strategy_queries import install as install_queries
    install_queries(catalog)
    from .strategy_queries import install_queue
    install_queue(catalog)
    from .order_arguments import install as install_order_arguments
    install_order_arguments(catalog)
    # A separate overload keeps the deferred activation of already serialized IR.
    for base in tuple(catalog.contracts.values()):
        if base.operation not in ('simulation.entry_pending','simulation.entry_group','simulation.order'):
            continue
        oid = base.overload_id.replace('openpine.', 'openpine.ohlc-stop.', 1)
        if oid == base.overload_id:
            raise ValueError('Unexpected stop-limit ABI.')
        catalog.contracts[oid] = replace(base, overload_id=oid, assertion_id=base.assertion_id+'+ohlc-stop',
            signature_sha256=value_sha({'base':base.signature_sha256,'path':'stop-limit-remainder.1'}))
    if version>=3:
        from packages.contracts.trailing import OPERATION
        for base in tuple(catalog.contracts.values()):
            if base.operation != OPERATION:
                continue
            oid=base.overload_id.replace('.openpine.trailing.', '.openpine.path-trailing.')
            if oid == base.overload_id:
                raise ValueError('Unexpected trailing ABI.')
            catalog.contracts[oid]=replace(base,overload_id=oid,assertion_id=base.assertion_id+'.path',
                signature_sha256=value_sha({'base':base.signature_sha256,'path':'ordered-extrema.1'}))


def _early_constants(binder, call, fields):
    # The historical header and risk ABI stores literal settings. Fold only
    # const expressions, rejecting input and series before evaluation.
    from .binder import BoundLiteral
    from .constant_values import constant

    args = []
    for arg in call.arguments:
        if arg.name in fields and not isinstance(arg.expression, parser.Literal):
            expr = binder.expression(arg.expression)
            if expr.value_type.qualifier != 'const':
                binder.fail("LANGUAGE_INVALID", "ARGUMENT_QUALIFIER", "Invalid argument qualifier.",
                            call.span, "rule.types")
            if not isinstance(expr, BoundLiteral):
                try:
                    value = constant(binder, expr)
                except (ArithmeticError, ValueError):
                    binder.fail('LANGUAGE_INVALID', 'STRATEGY_CONSTANT',
                                'Expected a finite constant strategy setting.', arg.span)
                # All early numeric header settings are nonnegative. Preserve
                # the profile diagnostic before a folded literal reaches IR.
                if call.name == 'strategy' and type(value) in (int, float) and value < 0:
                    binder.fail('PROFILE_UNCOVERED', 'STRATEGY_PROFILE',
                                'Negative strategy settings are outside this profile.', arg.expression.span)
                arg = replace(arg, expression=parser.Literal(value, arg.expression.span))
        args.append(arg)
    return replace(call, arguments=tuple(args))


def bind(binder,call,signature,contract,top_level):
    if call.name.startswith("strategy.risk."):
        if binder.catalog.language_version in (3,4) and call.name in ('strategy.risk.max_cons_loss_days','strategy.risk.max_intraday_filled_orders'):
            arguments=list(call.arguments)
            for i,a in enumerate(arguments):
                if a.name == 'count' or i==0 and a.name is None:
                    value=a.expression
                    if isinstance(value,parser.Literal) and type(value.value) is float and value.value.is_integer():
                        arguments[i]=replace(a,expression=replace(value,value=int(value.value)))
            call=replace(call,arguments=tuple(arguments))
        if not top_level:binder.fail('PROFILE_UNCOVERED','RISK_POSITION','Risk rules require global statements.',call.span)
        early_count = binder.catalog.language_version == 2 and call.name in (
            'strategy.risk.max_position_size', 'strategy.risk.max_cons_loss_days')
        if binder.catalog.language_version == 2 and call.name in (
                'strategy.risk.max_drawdown', 'strategy.risk.max_intraday_loss'):
            call = _early_constants(binder, call, {None, 'value', 'type', 'contracts', 'count'})
        args=tuple(binder.expression(a.expression) for a in call.arguments)
        # Keep the existing risk IR readable. The v2 source compiler accepts
        # only integer arguments for these two declarations, even for 2.0.
        if early_count:
            for arg, expr in zip(call.arguments, args, strict=True):
                if arg.name in ('contracts','count') or arg is call.arguments[0] and arg.name is None:
                    if expr.value_type.base != 'int':
                        binder.fail('LANGUAGE_INVALID','ARGUMENT_TYPE','Expected integer in Pine v2.',arg.span)
        if (early_count or binder.catalog.language_version>=3) and any(
                not isinstance(a.expression,parser.Literal) for a in call.arguments):
            contract=binder.catalog.contracts[contract.overload_id+'+settings']
        return binder.call(call,args,signature,contract,top_level)
    from .order_arguments import normalize, select, direction_expression
    version=binder.catalog.language_version
    call=normalize(binder,call)
    if call.name == 'strategy' and version in (1, 2):
        call = _early_constants(binder, call, {'pyramiding', 'initial_capital', 'default_qty_value'})
    if call.name=='strategy.exit' and not any(
            a.name=='from_entry' or (i==1 and a.name is None) for i,a in enumerate(call.arguments)):
        all_lots=parser.Argument('from_entry',parser.Literal('',call.span),call.span)
        call=replace(call,arguments=(*call.arguments,all_lots))
    if call.name == 'strategy' and version >= 5:
        from .constant_values import constant
        from packages.contracts.strategy_queries import CALC_FIELDS
        options = {name for name, _, _ in (CALC_FIELDS if version == 6 else CALC_FIELDS[:2])}
        arguments = []
        for arg in call.arguments:
            if arg.name in options and not isinstance(arg.expression, parser.Literal):
                expression = binder.expression(arg.expression)
                try:
                    value = constant(binder, expression)
                except (ValueError, ArithmeticError):
                    binder.fail('LANGUAGE_INVALID', 'STRATEGY_CALCULATION',
                                f'{arg.name} requires a constant value.', arg.span)
                arg = replace(arg, expression=parser.Literal(value, arg.expression.span))
            arguments.append(arg)
        call = replace(call, arguments=tuple(arguments))
    if call.name=='strategy' and version==6 and not any(a.name=='default_qty_type' for a in call.arguments):
        args=[parser.Argument('default_qty_type',parser.Reference('strategy.percent_of_equity',call.span),call.span)]
        if not any(a.name=='default_qty_value' for a in call.arguments):
            args.append(parser.Argument('default_qty_value',parser.Literal(100.,call.span),call.span))
        call=replace(call,arguments=(*call.arguments,*args))
    if call.name=='strategy' and binder.catalog.lot_header:
        pyramiding=next((a.expression for a in call.arguments if a.name=='pyramiding'),None)
        if any(a.name=='close_entries_rule' for a in call.arguments) or isinstance(pyramiding,parser.Literal) and type(pyramiding.value) is int and pyramiding.value>0:
            signature,contract=binder.catalog.lot_header
    if call.name=='strategy' and binder.catalog.economics_header:
        for argument in call.arguments:
            expression=argument.expression
            value=expression.name.rsplit('.',1)[-1] if isinstance(expression,parser.Reference) else expression.value if isinstance(expression,parser.Literal) else None
            if (argument.name in ('margin_long','margin_short','shorttitle') and version>=4
                    or argument.name=='default_qty_type' and value in ('cash','percent_of_equity') or argument.name=='commission_type' and value in ('cash_per_contract','cash_per_order')):
                signature,contract=binder.catalog.economics_header;break
    if call.name=='strategy' and any(a.name=='calc_on_every_tick' for a in call.arguments):
        from .intrabar import header
        signature,contract=header(binder,call)
    if call.name=='strategy' and any(a.name in ('calc_on_order_fills','process_orders_on_close')
                                       or version == 6 and a.name == 'calc_on_every_history_tick'
                                       and getattr(a.expression, 'value', None) is True for a in call.arguments):
        from .strategy_cycle import header
        signature,contract=header(binder,call)
    if call.name=='strategy' and any(a.name=='use_bar_magnifier' for a in call.arguments):
        from .magnifier import header
        signature,contract=header(binder,call)
    if call.name in binder.catalog.pending_entries and any(a.name in ('stop','limit') for a in call.arguments):
        signature,contract=binder.catalog.pending_entries[call.name]
    if call.name in binder.catalog.partial_exits and any(a.name in ('qty','qty_percent') for a in call.arguments):
        signature,contract=binder.catalog.partial_exits[call.name]
    if call.name in binder.catalog.order_groups and any(a.name in ('oca_name','oca_type') for a in call.arguments):
        signature,contract=binder.catalog.order_groups[call.name]
    if call.name in binder.catalog.trailing and any(a.name in ('profit','loss','trail_price','trail_points','trail_offset') for a in call.arguments):
        signature,contract=binder.catalog.trailing[call.name]
    from .strategy_queries import select as select_account_currency
    call,signature,contract=select_account_currency(binder,call,signature,contract)
    from .fill_alerts import select as fill_alert_signature
    signature,contract=fill_alert_signature(binder,call,signature,contract)
    contract=select(binder,call,signature,contract)
    if call.name in ('strategy.entry','strategy.order') and {'limit','stop'} <= {a.name for a in call.arguments}:
        oid = contract.overload_id.replace('openpine.', 'openpine.ohlc-stop.', 1)
        contract = binder.catalog.contracts[oid]
    if version>=3 and call.name=='strategy.exit' and any(a.name in ('trail_price','trail_points','trail_offset')
                                                         for a in call.arguments):
        contract=binder.catalog.contracts[contract.overload_id.replace('.openpine.trailing.', '.openpine.path-trailing.')]
    max_positional=3 if call.name in ('strategy.entry','strategy.order') else 2 if call.name=='strategy.exit' else 0 if call.name in ('strategy.cancel_all','strategy.close_all') else 1
    if sum(a.name is None for a in call.arguments)>max_positional:
        binder.fail('PROFILE_UNCOVERED','STRATEGY_POSITIONAL','Optional strategy arguments require their version-specific names.',call.span)
    if call.name in ('strategy.entry','strategy.order') and version>=5:
        direction=next((a.expression for i,a in enumerate(call.arguments) if a.name=='direction' or a.name is None and i==1),None)
        if not direction_expression(direction):
            binder.fail('PROFILE_UNCOVERED','STRATEGY_DIRECTION','Use strategy.long or strategy.short for this Pine version.',call.span)
    expressions = tuple(binder.expression(a.expression) for a in call.arguments)
    if version == 1 and call.name in binder.catalog.order_positions:
        expressions = tuple(binder.condition(expr) if arg.name == 'when' else expr
                            for arg, expr in zip(call.arguments, expressions, strict=True))
    return binder.call(call,expressions,signature,contract,top_level)
