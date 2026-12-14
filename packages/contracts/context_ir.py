"""Closed request shapes shared by compiler admission and historical scheduling."""

from packages.contracts.optional_symbols import has_symbol_option
from dataclasses import fields,is_dataclass,replace
from .model import (CallIR,ReferenceIR,ValueType,LiteralIR,ConditionalIR,BinaryIR,IfIR,UserCallIR,StoreIR,
    Diagnostic,OpenPineError,LoadIR,InputIR,ConvertIR,UnaryIR,NAIR,HistoryIR,BlockIR,UnpackIR,EvaluateIR)
from .model import TupleIR,TupleType,ForIR,WhileIR,ForInIR,ArrayIR,MapIR,MatrixIR,ObjectIR,LoopControlIR
from .composite import COMPOSITE_OPERATIONS
from .contexts import request_policy
from .calendar import timeframe as validate_timeframe


REQUEST_OPERATIONS=frozenset(('numeric.abs','numeric.nz','numeric.int','numeric.float','numeric.round',
    'numeric.min','numeric.max','series.ema','series.ema.sma_seed','series.sma','series.change',
    'series.rma','series.tr','series.atr','series.rsi','series.highest','series.lowest')) | COMPOSITE_OPERATIONS
from .signals import OPERATIONS as SIGNAL_OPERATIONS
from .numeric_functions import NEW_OPERATIONS as NEW_NUMERIC_OPERATIONS
from .dynamic_windows import OPERATIONS as DYNAMIC_WINDOW_OPERATIONS
REQUEST_OPERATIONS |= NEW_NUMERIC_OPERATIONS | DYNAMIC_WINDOW_OPERATIONS
from .window_indicators import OPERATIONS as INDICATOR_WINDOWS, LENGTH_INDEX as INDICATOR_LENGTH_INDEX
REQUEST_OPERATIONS |= INDICATOR_WINDOWS
from .channel_indicators import OPERATIONS as CHANNEL_OPERATIONS, BOLLINGER
REQUEST_OPERATIONS |= CHANNEL_OPERATIONS
from .trend_indicators import OPERATIONS as TREND_OPERATIONS
REQUEST_OPERATIONS |= frozenset(TREND_OPERATIONS)
from .momentum import OPERATIONS as MOMENTUM_OPERATIONS, LENGTH_INDEX as MOMENTUM_LENGTH_INDEX
REQUEST_OPERATIONS |= MOMENTUM_OPERATIONS
from .volume_indicators import ANCHOR, BANDS as VWAP_BANDS, ANCHOR_INDEX, LENGTH_INDEX as VOLUME_LENGTH_INDEX, OPERATIONS as VOLUME_OPERATIONS
REQUEST_OPERATIONS |= VOLUME_OPERATIONS
from .window_statistics import OPERATIONS as STATISTICS_OPERATIONS
REQUEST_OPERATIONS |= STATISTICS_OPERATIONS
from .pivots import OPERATIONS as PIVOT_OPERATIONS
REQUEST_OPERATIONS |= PIVOT_OPERATIONS
from .correlation import LENGTH_INDEX as CORRELATION_LENGTH, OPERATIONS as CORRELATION_OPERATIONS
REQUEST_OPERATIONS |= CORRELATION_OPERATIONS
from .weighted_indicators import OPERATIONS as WEIGHTED_OPERATIONS
REQUEST_OPERATIONS |= WEIGHTED_OPERATIONS
from .extrema import OPERATIONS as EXTREMA_OPERATIONS, SPREAD
REQUEST_OPERATIONS |= EXTREMA_OPERATIONS
from .dynamic_signals import OPERATIONS as DYNAMIC_SIGNAL_OPERATIONS
REQUEST_OPERATIONS |= DYNAMIC_SIGNAL_OPERATIONS
REQUEST_OPERATIONS |= SIGNAL_OPERATIONS | frozenset(('series.cross','series.crossover','series.crossunder'))
from .calendar_zones import PARTS, TIMESTAMP as ZONED_TIMESTAMP, ZONED_PARTS
from .chart_clock import SLOTS as CHART_CLOCK_SLOTS
from .execution_time import SLOT as EXECUTION_TIME_SLOT
from .session_flags import SLOTS as SESSION_FLAG_SLOTS
from .tick_price import ROUND as ROUND_TO_TICK
REQUEST_OPERATIONS |= frozenset('environment.'+n for n in (*PARTS,'timestamp5','timestamp6'))
REQUEST_OPERATIONS |= {*ZONED_PARTS.values(), ZONED_TIMESTAMP}
REQUEST_OPERATIONS |= {ROUND_TO_TICK}
REQUEST_OPERATIONS |= frozenset('colors.'+kind for kind in ('is_na','cast','new','rgb','gradient','r','g','b','t'))
from .scalar_functions import OPERATIONS as SCALAR_OPERATIONS
from .script_operations import RANDOM
REQUEST_OPERATIONS |= SCALAR_OPERATIONS | {RANDOM}
REQUEST_SLOTS=frozenset(('bar_index','open','high','low','close','volume',*(('environment.'+n) for n in ('time','time_close',*PARTS,'syminfo.mintick','syminfo.pointvalue','timeframe.multiplier'))))
REQUEST_SLOTS |= frozenset(CHART_CLOCK_SLOTS.values()) | frozenset(SESSION_FLAG_SLOTS.values()) | {EXECUTION_TIME_SLOT}


def ir_nodes(value):
    """Visit IR only; contracts and source metadata are not executable nodes."""
    if hasattr(value,'kind'):
        yield value
        for field in fields(value):yield from ir_nodes(getattr(value,field.name))
    elif type(value) is tuple:
        for child in value:yield from ir_nodes(child)
    elif hasattr(value,'expression'):
        yield from ir_nodes(value.expression)


def request_expression(program,root):
    """Resolve a bounded dependency closure, preserving the already-bound IR.

    Each selected declaration runs once per requested bar, in source order.
    Its written call sites/locals retain their identities in a private runtime.
    This is dependency admission, never another source-name binding pass.
    """
    policy=request_policy(program.identity.language_version)
    def fail(message,node):
        raise OpenPineError(Diagnostic('PROFILE_UNCOVERED','REQUEST_SCOPE',message,node.span,
            'rule.context.request',program.identity.language_version))
    from .request_results import supported, graph
    version=program.identity.language_version
    scalar=tuple(base for base in ('int','float','bool','string','color') if supported(base,version))
    exporting=graph(root.value_type)
    flat_types={t.type_id for t in getattr(program,'object_types',()) if all(
        f.base in scalar or exporting and supported(f.base,version) for f in t.fields)}
    dynamic_selector = getattr(root,'operation',None)=='context.request' and root.overload_id.endswith('.dynamic')
    captured_types = (*scalar,'string') if dynamic_selector else scalar
    from .primary_targets import TARGET_SLOTS
    slots = REQUEST_SLOTS | TARGET_SLOTS.keys() if dynamic_selector or program.identity.language_version>=5 else REQUEST_SLOTS
    def result_type(typ):
        return (all(supported(e.base,version) for e in typ.elements) and 2<=len(typ.elements)<=16
            if isinstance(typ,TupleType) else supported(typ.base,version))
    if not result_type(root.value_type):fail('Unsupported requested result type in this language version.',root)
    declarations={}
    for node in program.statements:
        if isinstance(node,StoreIR) and node.declaration:declarations[node.binding.binding_id]=node
        elif isinstance(node,UnpackIR):
            declarations.update((b.binding_id,node) for b in node.bindings if b is not None)
    modified={n.binding.binding_id for n in ir_nodes(program.statements) if isinstance(n,StoreIR) and not n.declaration}
    functions={f.function_id:f for f in program.functions}
    chosen=set();active=set();heights={};local=set();used_functions=set();count=0
    def fresh_reference(binding):
        # Replay a fresh global constructor only when it could not have escaped
        # to another alias or mutator before this expression. Never copy chart IDs.
        from .objects import is_reference
        base = binding.value_type.base
        return (exporting and is_reference(base) and supported(base,version)
                and not any(isinstance(n,LoadIR) and n.binding_id==binding.binding_id
                            and n.span.start<root.span.start for n in ir_nodes(program.statements)))

    def dependency(key,node,allow_bar_index=False):
        declaration=declarations.get(key)
        binding=next((b for b in program.bindings if b.binding_id==key),None)
        if (declaration is None or binding is None or binding.scope_id!='scope:root'
                or binding.namespace or binding.mode!='bar' or key in modified
                or binding.value_type.base not in captured_types and not fresh_reference(binding)):
            fail('Requested captures require immutable global values or fresh constructors.',node)
        identity=id(declaration);cache_key=(identity,allow_bar_index)
        if identity in active:fail('Requested dependencies contain a cycle.',node)
        if cache_key in heights:return heights[cache_key]
        active.add(identity)
        height=admit(declaration.expression,allow_input=isinstance(declaration,StoreIR) and declaration in request_input_declarations(program),allow_bar_index=allow_bar_index)
        active.remove(identity);chosen.add(identity);heights[cache_key]=height+1
        return height+1
    def admit(node,allow_input=False,allow_bar_index=False,private_function=False):
        nonlocal count
        count+=1
        if count>policy['max_expression_nodes']:fail('Requested expression exceeds its bounded size/depth.',node)
        children=[];height=1;index_children=()
        if isinstance(node,TupleIR):
            if not result_type(node.value_type):fail('Unsupported requested tuple member in this language version.',node)
            children=list(node.elements)
        elif isinstance(node,(LiteralIR,NAIR)):
            if node.value_type.base not in captured_types:fail('Requested literal has an unsupported type.',node)
        elif isinstance(node,InputIR):
            if not allow_input or node.value_type.base not in captured_types:fail('Requested inputs must come from frozen declarations.',node)
        elif isinstance(node,ReferenceIR):
            if node.contract.slot not in slots and not (allow_bar_index and node.contract.slot=='bar_index'):fail('Requested references must belong to the requested market context.',node)
        elif isinstance(node,LoadIR):
            if node.binding_id not in local:height+=dependency(node.binding_id,node,allow_bar_index)
        elif isinstance(node,ConvertIR):
            if not result_type(node.value_type):fail('Unsupported requested conversion result.',node)
            children=[node.operand]
        elif isinstance(node,UnaryIR):
            if node.operator not in ('+','-','not'):fail('Unsupported requested unary operator.',node)
            children=[node.operand]
        elif isinstance(node,BinaryIR):
            if node.operator not in ('+','-','*','/','%','>','>=','<','<=','==','!=','and','or'):fail('Unsupported requested binary operator.',node)
            children=[node.left,node.right]
        elif isinstance(node,ConditionalIR):children=[node.condition,node.when_true,node.when_false]
        elif isinstance(node,HistoryIR):
            if (not isinstance(node.offset,LiteralIR) or type(node.offset.value) is not int
                    or not 0<=node.offset.value<=policy['max_history_offset'] or node.operand.value_type.base not in scalar):
                fail('Requested history needs a scalar expression and a bounded literal offset.',node)
            children=[node.operand,node.offset]
        elif isinstance(node,CallIR):
            # Its own expression owner has already validated the dependencies.
            if node is root and node.operation == 'context.request':
                if not dynamic_selector:
                    return height
                return 1+max(admit(a.expression,allow_bar_index=True) for a in node.arguments[:2])
            if node.operation not in REQUEST_OPERATIONS or not result_type(node.value_type):
                fail('Requested calls require registered private kernels.',node)
            children=[a.expression for a in node.arguments]
            if node.operation in DYNAMIC_WINDOW_OPERATIONS|BOLLINGER|{'series.sma'}:index_children=(1,)
            if node.operation in DYNAMIC_SIGNAL_OPERATIONS:index_children=(len(node.arguments)-1,)
            if node.operation in INDICATOR_LENGTH_INDEX:index_children=(INDICATOR_LENGTH_INDEX[node.operation],)
            if node.operation in MOMENTUM_LENGTH_INDEX:index_children=(MOMENTUM_LENGTH_INDEX[node.operation],)
            if node.operation in VOLUME_LENGTH_INDEX:index_children=(VOLUME_LENGTH_INDEX[node.operation],)
            if node.operation in (ANCHOR, VWAP_BANDS):index_children=(ANCHOR_INDEX,)
            if node.operation in STATISTICS_OPERATIONS:index_children=(1,)
            if node.operation in PIVOT_OPERATIONS:index_children=(1,2)
            if node.operation in CORRELATION_LENGTH:index_children=(CORRELATION_LENGTH[node.operation],)
            if node.operation in WEIGHTED_OPERATIONS or node.operation == SPREAD:index_children=(1,)
        elif isinstance(node,UserCallIR):
            function=functions.get(node.function_id)
            if function is None:fail('Requested function is missing its definition.',node)
            used_functions.add(node.function_id)
            # Function contracts list every global visible at definition, not
            # just globals read by this specialization. Actual LoadIR nodes
            # determine dependencies; unused globals must not create effects.
            local.update(p.binding_id for p in node.parameters)
            argument_heights=[admit(a.expression,allow_bar_index=allow_bar_index,private_function=private_function)
                              for a in node.arguments]
            height=max([height,*(1+h for h in argument_heights)])
            children=[*node.statements,node.result]
            private_function=True
        elif isinstance(node,BlockIR):children=[*node.statements,node.result]
        elif private_function and isinstance(node,(ForIR,WhileIR,ForInIR)):
            if isinstance(node,ForIR):
                local.add(node.counter.binding_id)
                children=[node.initial,node.final,node.step]
            elif isinstance(node,ForInIR):
                local.update(t.binding_id for t in node.targets if t)
                children=[node.collection]
            else:
                children=[node.condition]
            children.extend(node.statements)
            if node.result is not None:children.append(node.result)
        elif private_function and isinstance(node,LoopControlIR):
            pass
        elif isinstance(node,StoreIR):
            private_array=private_function and supported(node.binding.value_type.base,version)
            private_object=private_function and node.binding.value_type.base in flat_types
            if node.binding.scope_id=='scope:root' or not (private_array or private_object or node.binding.value_type.base in captured_types):
                fail('Requested functions can write only supported private locals.',node)
            local.add(node.binding.binding_id);children=[node.expression]
        elif (isinstance(node,(ArrayIR,MatrixIR,MapIR)) and (private_function or exporting)
                and (node.element in scalar or node.element in flat_types)):
            children=[a.expression for a in node.arguments]
        elif isinstance(node,ObjectIR) and (private_function or exporting) and node.type_id in flat_types:
            children=[a.expression for a in node.arguments]
        elif isinstance(node,UnpackIR):
            local.update(b.binding_id for b in node.bindings if b is not None)
            children=[node.expression]
        elif isinstance(node,IfIR):children=[node.condition,*node.body,*node.otherwise]
        elif isinstance(node,EvaluateIR):children=[node.expression]
        else:fail('Unsupported dependency or external effect in a requested expression.',node)
        if children:height=max(height,1+max(admit(child,allow_input=allow_input and isinstance(node,ConvertIR),allow_bar_index=allow_bar_index or i in index_children,private_function=private_function) for i,child in enumerate(children)))
        if height>policy['max_expression_depth']:fail('Requested expression exceeds its bounded size/depth.',node)
        return height
    admit(root)
    inputs={id(n) for n in request_input_declarations(program)}
    dependencies=tuple(n for n in program.statements if id(n) in chosen|inputs)
    selected=(*dependencies,root)
    binding_ids=set()
    for node in ir_nodes(selected):
        if isinstance(node,StoreIR):binding_ids.add(node.binding.binding_id)
        elif isinstance(node,UnpackIR):binding_ids.update(b.binding_id for b in node.bindings if b is not None)
        elif isinstance(node,UserCallIR):binding_ids.update(p.binding_id for p in node.parameters)
        elif isinstance(node,ForIR):binding_ids.add(node.counter.binding_id)
        elif isinstance(node,ForInIR):binding_ids.update(t.binding_id for t in node.targets if t)
    return dependencies,tuple(b for b in program.bindings if b.binding_id in binding_ids),tuple(
        replace(f,captures=tuple(key for key in f.captures if key in binding_ids))
        for f in program.functions if f.function_id in used_functions)


def request_input_declarations(program):
    """Keep the complete frozen settings schema in each private evaluation."""
    result=[]
    for node in program.statements:
        if not isinstance(node,StoreIR) or not node.declaration:continue
        expression=node.expression
        while isinstance(expression,ConvertIR):expression=expression.operand
        if isinstance(expression,InputIR):result.append(node)
    return tuple(result)


def request_nodes(program, *, local_sites=None, nested_sites=None, settings=None):
    from .heikin_ashi import TICKER_PREFIX, transforms
    from .synthetic_tickers import PREFIX as SYNTHETIC_PREFIX
    result=[];policy=request_policy(program.identity.language_version)
    def fail(message,node):
        raise OpenPineError(Diagnostic("PROFILE_UNCOVERED","REQUEST_SCOPE",message,node.span,
            "rule.context.request",program.identity.language_version))
    written = 0
    def walk(value,forbidden=False,local=False,depth=1,parent_axes=None,root_site=None):
        nonlocal written
        if isinstance(value,CallIR) and value.operation.startswith('corporate.'):
            from .corporate import validate_call
            if forbidden or local:fail('Corporate requests require an unconditional global expression.',value)
            validate_call(program,value)
            return
        if isinstance(value,CallIR) and value.operation in ("context.request","context.lower_tf"):
            if forbidden or (local and not program.identity.dynamic_requests_enabled):
                fail("This request profile requires unconditional global requests.",value)
            if local and local_sites is not None:
                local_sites.add(value.call_site_id)
            if value.overload_id.startswith('overload.launch-ignore.'):
                from .computed_targets import evaluate
                if len(value.arguments) < 6 or value.operation != 'context.request':
                    fail('Missing frozen symbol option.', value)
                arg = value.arguments[5]
                flag, _ = evaluate(program, arg.expression, settings, allow_value=True)
                if type(flag) is not bool:
                    fail('ignore_invalid_symbol must be boolean at launch.', value)
                literal = LiteralIR(flag, ValueType('bool'), arg.expression.span)
                value = replace(value, arguments=(*value.arguments[:5], replace(arg, expression=literal),
                                                   *value.arguments[6:]))
            if 'launch-count' in value.overload_id.split('.'):
                from .computed_targets import evaluate
                if not value.arguments:
                    fail('Missing frozen request count.', value)
                arg = value.arguments[-1]
                count, _ = evaluate(program, arg.expression, settings, allow_value=True)
                if type(count) is not int or not 1 <= count <= 10_000_000:
                    fail('calc_bars_count must be in 1..10000000 at launch.', value)
                literal = LiteralIR(count, ValueType('int'), arg.expression.span)
                value = replace(value, arguments=(*value.arguments[:-1], replace(arg, expression=literal)))
            args=value.arguments
            written += 1
            if written > policy['max_requests']:fail("At most 16 written requests are supported.",value)
            lower=value.operation=='context.lower_tf'
            if lower:
                from .lower_tf import PARAMETERS,options,result_type
                if program.identity.language_version<5:fail('Lower-timeframe requests require v5/v6.',value)
                try:
                    options(value)
                    if result_type(args[2].expression.value_type)!=value.value_type:raise ValueError('Lower-timeframe result type differs.')
                except (ValueError,IndexError) as error:fail(str(error),value)
            optional = not lower and has_symbol_option(value)
            counted = not lower and "counted" in value.overload_id.split(".")
            fx = not lower and "fx" in value.overload_id.split(".")
            if fx or lower and "fx" in value.overload_id.split("."):
                index=4 if lower else 6
                from .fx import code
                from .security_currency import result_units
                if program.identity.language_version < 5 or len(args) <= index or not isinstance(args[index].expression, LiteralIR):
                    fail("Invalid security currency profile.",value)
                target = args[index].expression.value
                if target not in ("","@chart") and not code(target):
                    fail("Invalid security currency.",value)
                if target and "unknown" in result_units(args[2].expression):
                    raise OpenPineError(Diagnostic("PROFILE_UNCOVERED","REQUEST_CURRENCY_UNIT","Requested expression has an unverified currency unit.",args[2].expression.span,language_version=program.identity.language_version))
            if counted and (program.identity.language_version<5 or len(args)!=8 or
                    not isinstance(args[6].expression,LiteralIR) or (not fx and args[6].expression.value!="") or
                    not isinstance(args[7].expression,LiteralIR) or type(args[7].expression.value) is not int or
                    not 1<=args[7].expression.value<=10_000_000):
                fail("Invalid counted security profile.",value)
            if optional and (lower or program.identity.language_version < 4 or len(args) != (8 if counted else 7 if fx else 6)
                    or not isinstance(args[5].expression,LiteralIR) or type(args[5].expression.value) is not bool):
                fail("Invalid ignore_invalid_symbol profile.",value)
            if len(args)!=(len(PARAMETERS) if lower else len(policy["parameters"])+int(optional)+int(counted or fx)+int(counted)):fail("Request parameter count differs from its version profile.",value)
            primary_target=value.overload_id.endswith('.primary.prepared')
            dynamic_target=value.overload_id.endswith('.dynamic')
            if dynamic_target:
                from .dynamic_requests import expand
                try:expand(program,value,shape_only=True)
                except ValueError as error:fail(str(error),value)
            elif primary_target:
                from .primary_targets import PrimaryRequired
                from .prepared_requests import primary_target as check_target
                for i in (0,1):
                    check_target(program,value,i,shape_only=True)
                    try:check_target(program,value,i)
                    except PrimaryRequired:pass
                    except ValueError as error:fail(str(error),value)
            elif value.overload_id.endswith('.prepared'):
                from .prepared_requests import target
                symbol,timeframe=(target(program,args[i].expression,computed=value.overload_id.endswith('.computed.prepared'))[0] for i in (0,1))
                if value.overload_id.endswith('.computed.prepared'):
                    from .computed_targets import validate_text
                    try:validate_text('symbol',symbol);validate_text('timeframe',timeframe)
                    except ValueError as error:fail(str(error),value)
            else:
                if any(not isinstance(args[i].expression,LiteralIR) or type(args[i].expression.value) is not str for i in (0,1)):
                    fail("Request symbol/timeframe must be string literals.",value)
                symbol,timeframe=(args[i].expression.value for i in (0,1))
            if not primary_target and not dynamic_target:
                if not symbol or ":" not in symbol or len(symbol)>256 or symbol.startswith((TICKER_PREFIX,SYNTHETIC_PREFIX)):fail("Use an explicit qualified request symbol.",value)
                try:validate_timeframe(timeframe)
                except ValueError as error:fail(str(error),value)
            expression=args[2].expression
            if isinstance(expression,CallIR) and expression.operation in ('context.request','context.lower_tf'):
                if not program.identity.dynamic_requests_enabled or depth >= 3:
                    fail('Nested requests require dynamic mode and at most three market levels.',expression)
                from .nested_requests import AXES, inherits, market_axes, same_clock
                axes=market_axes(value,parent_axes)
                shared = same_clock(value,expression,axes)
                if lower and any(isinstance(n,(CallIR,HistoryIR,UserCallIR,LoadIR))
                                 for n in ir_nodes(expression.arguments[2].expression)):
                    shared = False
                inherited = [axis for axis,arg in zip(AXES,expression.arguments[:2],strict=True)
                             if inherits(arg.expression,axis)]
                child_axes = market_axes(expression,axes)
                clocks = {key:axis.value for key,axis in zip(AXES,child_axes,strict=True)
                          if isinstance(axis,LiteralIR) and axis.value}
                if not shared:
                    if (expression.operation != 'context.request' or
                            transforms(value) or transforms(expression) or
                            request_flags(value,program.identity.language_version)[1] != 'off' or
                            not expression.overload_id.endswith(('.prepared','.dynamic')) and
                            any((not isinstance(axis,LiteralIR) or not axis.value) and key not in inherited
                                for key,axis in zip(AXES,child_axes,strict=True))):
                        fail('The independent nested market requires pinned axes and a confirmed outer candle.',expression)
                    from .calendar import requestable
                    if (isinstance(axes[1],LiteralIR) and isinstance(child_axes[1],LiteralIR)
                            and not requestable(axes[1].value,child_axes[1].value)):
                        fail('Nested security requires a compatible enclosing interval.',expression)
                    inherited_args = tuple(replace(a,expression=axis) if isinstance(axis,LiteralIR) else a
                                           for a,axis in zip(expression.arguments[:2],child_axes,strict=True))
                    expression = replace(expression,arguments=(*inherited_args,*expression.arguments[2:]))
                root_site=root_site or value.call_site_id
                if nested_sites is not None:
                    nested_sites.setdefault(root_site,[]).append(dict(call_site_id=expression.call_site_id,
                        inherited=inherited, **clocks))
                child=walk(expression,depth=depth+1,parent_axes=axes,root_site=root_site)
                if not shared:
                    result.append(child)
                    leaf = child
                else:
                    leaf=child.arguments[2].expression
                args=(*args[:2],replace(args[2],expression=leaf),*args[3:])
                value=replace(value,arguments=args)
            else:
                request_expression(program,expression)
            for argument in (() if lower else args[3:5]):
                flag=argument.expression
                if not isinstance(flag,LiteralIR) or (type(flag.value) is not bool if policy["flags"]=="bool" else type(flag.value) is not str or flag.value not in ("off","on")):
                    fail("Request flags differ from their version profile.",value)
            if depth==1:result.append(value)
            return value
        forbidden=forbidden or isinstance(value,(ArrayIR,MapIR,MatrixIR)) or (
            isinstance(value,StoreIR) and value.binding.mode in ('var','varip'))
        local=local or isinstance(value,(ConditionalIR,IfIR,UserCallIR,ForIR,WhileIR,ForInIR)) or (
            isinstance(value,BinaryIR) and value.operator in ("and","or"))
        if is_dataclass(value):
            for f in fields(value):walk(getattr(value,f.name),forbidden,local)
        elif type(value) is tuple:
            for child in value:walk(child,forbidden,local)
    walk(program.statements)
    return tuple(result)


def security_count(node):
    if node.operation=="context.request" and "counted" in node.overload_id.split("."):
        return node.arguments[7].expression.value
    return None


def request_flags(node,version):
    if node.operation=='context.lower_tf':return 'off','off'
    values=[a.expression.value for a in node.arguments[3:5]]
    flags=[("on" if v else "off") if type(v) is bool else v for v in values]
    return flags[0],flags[1] if len(flags)>1 else request_policy(version)["lookahead_default"]


def missing_request(typ,version):
    """No visible sample: numeric NA; v6 bool false, component by component."""
    if isinstance(typ,TupleType):return tuple(missing_request(t,version) for t in typ.elements)
    return False if typ.base=="bool" and version==6 else None
