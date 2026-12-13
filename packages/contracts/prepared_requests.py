"""Typed request targets resolved from frozen input settings before any data I/O."""
from dataclasses import dataclass,replace
from .model import LiteralIR,LoadIR,InputIR,StoreIR,ValueType,Diagnostic,OpenPineError
from .heikin_ashi import CANDLE_TYPE, TICKER_PREFIX, symbol_operand, transforms
from .synthetic_tickers import PREFIX as SYNTHETIC_PREFIX, resolved_view, split_ticker, with_view
from .wire import digest

PROFILE='openpine.prepared-requests.1'

def policy(version):
    return {'profile_id':PROFILE,'language_version':version,'security':True,'lower_tf':version>=5,
        'targets':'qualified_symbol_and_canonical_timeframe','dependencies':'immutable_global_string_literals_and_inputs',
        'resolution':'frozen_settings_before_data_acquisition','mutation':'new_run_required',
        'max_contexts':8,'max_requests':16,'external_equivalence':False}

def prepared_contract(contract,version):
    return replace(contract,overload_id=contract.overload_id+'.prepared',assertion_id=contract.assertion_id+'.prepared',
        signature_sha256=digest({'base':contract.signature_sha256,'policy':policy(version)}),
        qualifier_limits=('input','input',*contract.qualifier_limits[2:]))

def uses_prepared(program):
    from .context_ir import ir_nodes
    return any(getattr(n,'operation',None) in ('context.request','context.lower_tf') and n.overload_id.endswith(('.prepared','.dynamic')) for n in ir_nodes(program.statements))

def base_schema(program):
    from .objects import uses_objects
    from .inputs import definitions
    from .composite import uses_composite
    from .loops import uses_loops
    from .arrays import uses_arrays
    from .environment import uses_environment
    return ('openpine.typed-ir.10' if uses_environment(program) else 'openpine.typed-ir.9' if uses_arrays(program) or uses_objects(program)
        else 'openpine.typed-ir.8' if uses_loops(program) else 'openpine.typed-ir.7' if uses_composite(program)
        else 'openpine.typed-ir.6' if definitions(program) else 'openpine.typed-ir.5')

@dataclass(frozen=True)
class TargetTemplate:
    expression: object
    dependencies: tuple[str,...]
    computed: bool = False

    def resolve(self,program,settings):
        return target(program,self.expression,settings,resolve=True,computed=self.computed)[0]

def target(program,expression,settings=None,*,resolve=False,computed=False):
    if computed:
        from .computed_targets import evaluate
        value,dependencies=evaluate(program,expression,settings if resolve else None)
        return value,TargetTemplate(expression,dependencies,True)
    from .context_ir import ir_nodes
    from .inputs import admitted_settings
    def fail(message):raise OpenPineError(Diagnostic('PROFILE_UNCOVERED','REQUEST_TARGET',message,expression.span,language_version=program.identity.language_version))
    declarations={n.binding.binding_id:n for n in program.statements if isinstance(n,StoreIR) and n.declaration}
    modified={n.binding.binding_id for n in ir_nodes(program.statements) if isinstance(n,StoreIR) and not n.declaration}
    bindings={b.binding_id:b for b in program.bindings};active=set();dependencies=set();seen=0
    selected=admitted_settings(program,settings) if resolve else None
    def visit(node):
        nonlocal seen
        seen+=1
        if seen>64:fail('Request target dependency limit exceeded.')
        if node.value_type.base!='string' or node.value_type.qualifier not in ('const','input'):fail('Request targets require a frozen string input or literal.')
        if isinstance(node,LiteralIR):
            if type(node.value) is not str:fail('Request target literal must be a string.')
            return node.value
        if isinstance(node,InputIR):
            if node.definition.input_type!='string':fail('Request targets require string inputs.')
            dependencies.add(node.definition.input_id)
            return selected['values'][node.definition.input_id] if selected else node.definition.default
        if not isinstance(node,LoadIR):fail('Request targets exclude per-bar expressions, calls and mutable state.')
        binding=bindings.get(node.binding_id);decl=declarations.get(node.binding_id)
        if (binding is None or decl is None or binding.scope_id!='scope:root' or binding.mode!='bar' or binding.namespace
                or binding.binding_id in modified or binding.value_type!=node.value_type):fail('Request targets require immutable global string declarations.')
        if node.binding_id in active:fail('Request target dependencies contain a cycle.')
        active.add(node.binding_id);value=visit(decl.expression);active.remove(node.binding_id);return value
    value=visit(expression)
    return value,TargetTemplate(expression,tuple(sorted(dependencies)))

def primary_target(program, node, index, settings=None, *, primary=None, shape_only=False):
    from .primary_targets import resolve, shape
    expression = node.arguments[index].expression
    if index == 0 and transforms(node):
        expression = symbol_operand(program, expression)
    options = {'allow_functions': node.overload_id.endswith('.function.primary.prepared'),
               'allow_scalars': node.overload_id.endswith('.scalar.function.primary.prepared'),
               'allow_numeric': node.overload_id.endswith('.numeric.scalar.function.primary.prepared')}
    if shape_only:
        return shape(program, expression, **options)
    from .tickers import SUFFIX as fixed_suffix
    options['fixed_ticker'] = index == 0 and (node.overload_id.endswith(fixed_suffix) or transforms(node))
    return resolve(program, expression, ('symbol', 'timeframe')[index], settings, primary=primary, **options)


def resolve_prepared(program,node,settings,primary):
    from .primary_targets import PrimaryRequired
    args=list(node.arguments);missing=set()
    from .tickers import SUFFIX as fixed_suffix
    from .heikin_ashi import SUFFIX as ha_suffix
    resolved_id=node.overload_id
    view = None
    for i in (0,1):
        if node.overload_id.endswith('.primary.prepared'):
            try:
                value, _, raw = primary_target(program,node,i,settings,primary=primary)
                if i == 0 and node.overload_id.endswith(fixed_suffix) and raw.startswith(TICKER_PREFIX):
                    resolved_id = node.overload_id.removesuffix(fixed_suffix) + ha_suffix
                if i == 0 and raw.startswith(SYNTHETIC_PREFIX):
                    _, view = split_ticker(raw)
                    if transforms(node):
                        from .tickers import invoke, HA
                        _, view = split_ticker(invoke(HA, (raw,)))
            except PrimaryRequired as error:missing.update(error.fields);continue
        else:value=target(program,args[i].expression,settings,resolve=True,computed=node.overload_id.endswith('.computed.prepared'))[0]
        args[i]=replace(args[i],expression=LiteralIR(value,ValueType('string'),args[i].expression.span))
    if missing:raise PrimaryRequired(missing)
    selected=replace(node,arguments=tuple(args),overload_id=resolved_id)
    if view is not None:
        selected = with_view(selected, view)
    if node.overload_id.endswith('.computed.prepared'):
        from .computed_targets import validate_text
        for kind,arg in zip(('symbol','timeframe'),args[:2],strict=True):
            try:validate_text(kind,arg.expression.value)
            except ValueError as error:raise ValueError(f'Resolved request {kind} {arg.expression.value!r}: {error}') from error
    validate_pair(selected)
    return selected


def resolved_requests(program,settings=None,*,primary=None,local_sites=None,origins=None):
    from .context_ir import request_nodes
    from .primary_targets import PrimaryRequired
    result=[];missing=set()
    nodes = request_nodes(program,local_sites=local_sites,settings=settings)
    nested = {n.arguments[2].expression.call_site_id for n in nodes
              if getattr(n.arguments[2].expression,'operation',None)=='context.request'}
    from .nested_requests import specialize_tree
    for node in nodes:
        if node.call_site_id in nested:
            continue
        if node.overload_id.endswith('.dynamic'):
            from .dynamic_requests import expand
            try:
                for route in expand(program,node,settings,primary=primary):
                    specialize_tree(route,result,origins,node,program,settings)
            except PrimaryRequired as error:missing.update(error.fields)
            continue
        if not node.overload_id.endswith('.prepared'):
            specialize_tree(node,result,origins,node,program,settings)
            continue
        try:selected=resolve_prepared(program,node,settings,primary)
        except PrimaryRequired as error:missing.update(error.fields);continue
        specialize_tree(selected,result,origins,node,program,settings)
    if missing:raise PrimaryRequired(missing)
    from .legacy_data import validate_key
    for route in result:
        validate_key(route.arguments[0].expression.value)
    from .dynamic_requests import check_market_count
    if any(n.overload_id.endswith('.dynamic') for n in result):
        check_market_count(len({tuple(a.expression.value for a in n.arguments[:2]) for n in result}), program)
    from .synthetic_tickers import CandleView
    if any(isinstance(resolved_view(node), CandleView) for node in result):
        from .context_ir import security_count
        from .nested_requests import child_routes
        children = child_routes(result)
        child_ids = {child.call_site_id for alternatives in children.values() for child in alternatives}
        for node in result:
            if isinstance(resolved_view(node), CandleView) and (node.operation != 'context.request'
                    or security_count(node) is not None or node.call_site_id in children or node.call_site_id in child_ids):
                raise ValueError('Synthetic tickers use uncounted, non-nested security requests on confirmed candles.')
    return tuple(result)

def validate_pair(node):
    from .calendar import timeframe
    symbol,tf=(a.expression.value for a in node.arguments[:2])
    if type(symbol) is not str or not symbol or ':' not in symbol or len(symbol)>256 or symbol.startswith((TICKER_PREFIX,SYNTHETIC_PREFIX)):raise ValueError('Use an explicit qualified request symbol.')
    timeframe(tf)

def graph(program,settings=None,*,primary=None):
    from .inputs import admitted_settings
    from .context_ir import request_nodes
    selected=admitted_settings(program,settings)
    raw = {}
    routes = resolved_requests(program,selected,primary=primary,origins=raw)
    rows=[{'call_site_id':n.call_site_id,'operation':n.operation,**({'candle_type':CANDLE_TYPE} if transforms(n) else {}),'symbol':n.arguments[0].expression.value,'timeframe':n.arguments[1].expression.value} for n in routes]
    from dataclasses import asdict
    for row, route in zip(rows, routes, strict=True):
        view = resolved_view(route)
        if view is not None and not isinstance(view, str):
            row['candle_type'] = view.kind
            row['synthetic_settings'] = asdict(view)
    nested_sites={}
    request_nodes(program,nested_sites=nested_sites)
    from .nested_requests import caller_market,child_routes
    children = child_routes(routes)
    parents = {child.call_site_id:r for r in routes for child in children.get(r.call_site_id,())}
    for row,route in zip(rows,routes,strict=True):
        node=raw[row['call_site_id']]
        if node.call_site_id in nested_sites:
            current = {k:row[k] for k in ('symbol','timeframe')}
            child_route = route.arguments[2].expression
            enclosing_site = route.call_site_id
            details = []
            for child in nested_sites[node.call_site_id]:
                detail = {**current,**child}
                if (getattr(child_route,'operation',None)=='context.request'
                        and child_route.overload_id.endswith('.dynamic') and child_route.call_site_id not in raw
                        and raw[children[enclosing_site][0].call_site_id].call_site_id==child['call_site_id']):
                    alternatives = children[enclosing_site]
                    details.append({**child,'routes':[{'symbol':c.arguments[0].expression.value,
                        'timeframe':c.arguments[1].expression.value,'execution_site_id':c.call_site_id} for c in alternatives]})
                    break
                if (getattr(child_route,'operation',None)=='context.request'
                        and child_route.call_site_id in raw
                        and raw[child_route.call_site_id].call_site_id == child['call_site_id']):
                    detail['symbol'],detail['timeframe'] = (a.expression.value for a in child_route.arguments[:2])
                    if child_route.call_site_id != child['call_site_id']:
                        detail['execution_site_id'] = child_route.call_site_id
                    enclosing_site = child_route.call_site_id
                    child_route = child_route.arguments[2].expression
                details.append(detail)
                current = {k:detail[k] for k in ('symbol','timeframe')}
            row['nested_requests'] = details
        from .context_ir import security_count
        from .security_currency import target_currency
        if currency := target_currency(node):
            row['currency'] = currency
        if (count:=security_count(node)) is not None:
            row['calc_bars_count']=count
        elif node.operation=='context.lower_tf' and 'launch-count' in node.overload_id.split('.'):
            row['calc_bars_count']=node.arguments[-1].expression.value
        if node.overload_id.endswith('.primary.prepared'):
            if transforms(node):
                row['candle_type'] = CANDLE_TYPE
            parent = parents.get(route.call_site_id)
            caller = caller_market(parent) if parent is not None else primary
            values={name:primary_target(program,node,i,selected,primary=caller) for i,name in enumerate(('symbol','timeframe'))}
            row['dependencies']={name:list(value[1]) for name,value in values.items()}
            row['raw_targets']={name:value[2] for name,value in values.items()}
            if node.overload_id.endswith('.function.primary.prepared'):
                from .function_targets import trace as function_trace
                from .scalar_targets import trace as scalar_trace
                from .numeric_targets import trace as numeric_trace
                trace=numeric_trace if node.overload_id.endswith('.numeric.scalar.function.primary.prepared') else scalar_trace if node.overload_id.endswith('.scalar.function.primary.prepared') else function_trace
                row['function_dependencies']={name:trace(program,node.arguments[i].expression)['functions'] for i,name in enumerate(('symbol','timeframe'))}
        elif node.overload_id.endswith('.prepared'):
            row['dependencies']={name:list(target(program,node.arguments[i].expression,computed=node.overload_id.endswith('.computed.prepared'))[1].dependencies) for i,name in enumerate(('symbol','timeframe'))}
    if not any(n.overload_id.endswith('.dynamic') for n in raw.values()) and len({(r['symbol'],r['timeframe']) for r in rows})>8:
        raise ValueError('Prepared requests exceed the eight-context budget.')
    body={'schema_version':PROFILE,'settings_sha256':selected['sha256'] if selected else None,'requests':rows}
    from .primary_targets import uses_primary,metadata,PROFILE as PRIMARY_PROFILE
    if uses_primary(program):
        main=metadata(primary)
        if main is not None:
            from .calendar import requestable
            from .lower_tf import requestable as lower_requestable,options
            from .synthetic_tickers import CandleView, requestable as synthetic_requestable
            from .nested_requests import enclosing_intervals
            nodes=resolved_requests(program,selected,primary=primary)
            enclosing=enclosing_intervals(nodes)
            for node in nodes:
                tf=node.arguments[1].expression.value
                if node.operation=='context.lower_tf':
                    if not lower_requestable(main['timeframe'],tf) and not options(node)[0]:raise ValueError('Lower requests require a smaller divisible primary interval.')
                elif not all((synthetic_requestable if isinstance(resolved_view(node), CandleView) else requestable)(t,tf)
                             for t in enclosing.get(node.call_site_id,(main['timeframe'],))):
                    raise ValueError('security requires a same/higher enclosing interval.')
        body.update(schema_version=PRIMARY_PROFILE,primary=main)
    from .function_targets import SUFFIX,PROFILE as FUNCTION_PROFILE
    if any(n.overload_id.endswith(SUFFIX) for n in raw.values()):
        from dataclasses import asdict
        body.update(schema_version=FUNCTION_PROFILE,program_sha256=digest(asdict(program)))
    from .scalar_targets import SUFFIX as SCALAR_SUFFIX,PROFILE as SCALAR_PROFILE,trace as scalar_trace
    if any(n.overload_id.endswith(SCALAR_SUFFIX) for n in raw.values()):
        body.update(schema_version=SCALAR_PROFILE)
        for row in rows:
            n=raw[row['call_site_id']]
            if n.overload_id.endswith(SCALAR_SUFFIX):
                from .numeric_targets import trace as numeric_trace
                trace=numeric_trace if n.overload_id.endswith('.numeric.scalar.function.primary.prepared') else scalar_trace
                row['scalar_dependencies']={name:trace(program,n.arguments[i].expression)['kernels'] for i,name in enumerate(('symbol','timeframe'))}
    from .numeric_targets import SUFFIX as NUMERIC_SUFFIX,PROFILE as NUMERIC_PROFILE
    if any(n.overload_id.endswith(NUMERIC_SUFFIX) for n in raw.values()):body.update(schema_version=NUMERIC_PROFILE)
    return {**body,'sha256':digest(body)}
