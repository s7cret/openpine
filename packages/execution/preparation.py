"""Input normalization and migration policy using supplied persistence ports."""
from packages.contracts.optional_symbols import has_symbol_option
from packages.contracts.trading import STRATEGY_DECLARATIONS

import re
import time
import threading
from contextlib import contextmanager
from dataclasses import asdict

from packages.contracts import Diagnostic, OpenPineError
from packages.contracts.application import TERMINAL_STATUSES
from packages.contracts.storage import RunPlan,ResourcePolicy
from packages.contracts.wire import canonical, read_json, digest
from packages.marketdata.providers import snapshot_from_payload
from packages.execution.identity import plan_identity


def invalid(message, code="JOB_INVALID"):
    raise OpenPineError(Diagnostic("INPUT_INVALID", code, message))


def identifier(value):
    if type(value) is not str or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Invalid content identifier.")


def validate_input(content):
    if type(content) is not dict or content.keys() not in ({"source", "source_name"}, {"artifact"}, {"artifact_ref"}, {"artifact_ref", "source_ref"}):
        invalid("Job requires source/source_name or an artifact.")
    for key in ("artifact_ref", "source_ref"):
        if key in content:
            identifier(content[key])
    if "source" in content and (type(content["source"]) is not str or len(content["source"].encode("utf-8")) > 65536
            or type(content["source_name"]) is not str or len(content["source_name"]) > 4096):
        invalid("Invalid source text/name or source exceeds 64 KiB.")


def validate_request(payload):
    if type(payload) is dict and 'fx_snapshot_id' in payload:
        identifier(payload['fx_snapshot_id'])
        validate_request({k:v for k,v in payload.items() if k!='fx_snapshot_id'})
        return
    if type(payload) is dict and 'corporate_snapshot_id' in payload:
        identifier(payload['corporate_snapshot_id'])
        validate_request({k:v for k,v in payload.items() if k!='corporate_snapshot_id'})
        return
    if type(payload) is dict and 'visible_range' in payload:
        from packages.contracts.visible_range import validate_visible_range
        validate_visible_range(payload['visible_range'])
        validate_request({key: value for key, value in payload.items() if key != 'visible_range'})
        return
    if type(payload) is dict and 'execution_time_ms' in payload:
        from packages.contracts.execution_time import validate_execution_time
        validate_execution_time(payload['execution_time_ms'])
        validate_request({key: value for key, value in payload.items() if key != 'execution_time_ms'})
        return
    if type(payload) is dict and payload.get('schema_version')=='openpine.job-request.8':
        from packages.contracts.magnifier import configuration
        configuration(payload.get('magnifier'))
        base={k:v for k,v in payload.items() if k!='magnifier'}
        if base.get('settings','absent') is None and base.get('evaluation_window') is None:
            base.pop('settings');base['inputs']={}
        validate_request({**base,'schema_version':'openpine.job-request.7' if base.get('evaluation_window') is not None else 'openpine.job-request.6'})
        return
    if type(payload) is dict and payload.get('schema_version')=='openpine.job-request.7':
        from packages.contracts.optimization import evaluation_window
        evaluation_window(payload.get('evaluation_window'))
        configured={k:v for k,v in payload.items() if k!='evaluation_window'}
        if configured.get('settings','absent') is None:
            if 'inputs' in configured:invalid('Configured request requires exactly one of inputs or frozen settings.')
            configured.pop('settings');configured['inputs']={}
        validate_request({**configured,'schema_version':'openpine.job-request.6'})
        return
    if type(payload) is dict and payload.get('schema_version')=='openpine.job-request.6':
        base={'schema_version','input_ref','snapshot_id','timeout_seconds'}
        extra={'inputs','settings','primary_context','contexts','broker_settings'}
        if not base<=payload.keys()<=base|extra or ('inputs' in payload)==('settings' in payload):invalid('Configured request requires exactly one of inputs or frozen settings.')
        if 'inputs' in payload and (type(payload['inputs']) is not dict or len(payload['inputs'])>64):invalid('Inputs require at most 64 overrides.')
        if 'settings' in payload:
            from packages.contracts.inputs import validate_settings
            validate_settings(payload['settings'])
        legacy={k:payload[k] for k in base};legacy['schema_version']='openpine.job-request.2'
        if payload.get('primary_context') is not None or payload.get('contexts') or payload.get('broker_settings') is not None:
            legacy.update(schema_version='openpine.job-request.5' if payload.get('broker_settings') is not None else 'openpine.job-request.4',
                primary_context=payload.get('primary_context'),contexts=payload.get('contexts',[]))
            if payload.get('broker_settings') is not None:legacy['broker_settings']=payload['broker_settings']
        validate_request(legacy)
        return
    if type(payload) is not dict or payload.get("schema_version") not in ("openpine.job-request.1", "openpine.job-request.2","openpine.job-request.4","openpine.job-request.5"):
        invalid("Unknown job request schema.")
    timeout = payload.get("timeout_seconds")
    if type(timeout) not in (float, int) or not 0 < timeout <= 3600:
        invalid("Job timeout must be greater than zero and at most 3600 seconds.")
    if payload["schema_version"]!="openpine.job-request.1":
        extra={"primary_context","contexts"} if payload["schema_version"] in ("openpine.job-request.4","openpine.job-request.5") else set()
        if payload['schema_version']=='openpine.job-request.5':extra.add('broker_settings')
        if payload.keys() != {"schema_version", "input_ref", "snapshot_id", "timeout_seconds",*extra}:
            invalid("Unknown reference request fields.")
        identifier(payload["input_ref"]); identifier(payload["snapshot_id"])
        if extra:
            from packages.contracts.contexts import MarketContext,ContextBinding
            if payload['primary_context'] is not None:MarketContext.from_payload(payload["primary_context"])
            elif payload['schema_version']!='openpine.job-request.5' or payload['contexts']:invalid('Additional contexts require a primary context.')
            from packages.contracts.dynamic_requests import MAX_MARKETS
            if type(payload["contexts"]) is not list or len(payload["contexts"])>MAX_MARKETS:invalid("Contexts require at most 32 additional snapshot bindings.")
            for row in payload["contexts"]:ContextBinding.from_payload(row)
            if 'broker_settings' in extra:
                from packages.contracts.trading import BrokerSettings
                BrokerSettings.from_payload(payload['broker_settings'])
    else:
        if payload.keys() != {"schema_version", "input", "snapshot", "timeout_seconds"}:
            invalid("Unknown legacy request fields.")
        validate_input(payload["input"])
        snapshot_from_payload(payload["snapshot"])
        if len(canonical(payload)) > 16 * 1024 * 1024:
            invalid("Legacy job request exceeds 16 MiB.")


def make_plan(request, policy, simulation_policy=None, *, identity=None):
    execution_sha, spec_sha = identity if identity is not None else plan_identity()
    from packages.contracts.contexts import MarketContext,ContextBinding
    primary=MarketContext.from_payload(request["primary_context"]) if request.get('primary_context') is not None else None
    return RunPlan(request["input_ref"], request["snapshot_id"], request["timeout_seconds"], execution_sha, spec_sha,
        threads=policy.threads_per_worker, memory_mb=policy.memory_mb_per_worker,
        max_attempts=policy.max_attempts, heartbeat_timeout=policy.heartbeat_timeout,primary_context=primary,
        contexts=tuple(ContextBinding.from_payload(c) for c in request.get("contexts",[])),
        simulation_policy=simulation_policy,settings=request.get('settings'),evaluation_window=request.get('evaluation_window'),magnifier=request.get('magnifier'),
        execution_time_ms=request.get('execution_time_ms'),
        corporate_snapshot_id=request.get('corporate_snapshot_id'), fx_snapshot_id=request.get('fx_snapshot_id'),
        visible_range=request.get('visible_range'),
        schema_version='openpine.run-plan.7' if request.get('magnifier') else 'openpine.run-plan.6' if request.get('evaluation_window') else 'openpine.run-plan.5' if request.get('settings') else 'openpine.run-plan.4',
        output_schema='openpine.run-summary.7' if request.get('evaluation_window') else 'openpine.run-summary.6' if request.get('settings') else 'openpine.run-summary.5' if simulation_policy else "openpine.run-summary.4" if primary else "openpine.run-summary.3")


class Preparation:
    def __init__(self, objects, market, repository, pin, limiter):
        self.objects, self.market, self.repository, self.pin = objects, market, repository, pin
        self.limiter = limiter
        self._local=threading.local()

    @contextmanager
    def batch(self):
        """One finite preparation shares immutable IR, never execution state."""
        if getattr(self._local,'programs',None) is not None:
            yield;return
        self._local.programs={}
        self._local.frozen_inputs={}
        try:
            self._local.identity=plan_identity()
            yield
            if plan_identity()!=self._local.identity:invalid('Execution/specification changed during preparation.')
        finally:self._local.programs=None;self._local.identity=None;self._local.frozen_inputs=None

    def _make_plan(self,request,policy,simulation_policy=None):
        return make_plan(request,policy,simulation_policy,identity=getattr(self._local,'identity',None))

    def program(self,content):
        from packages.execution.artifacts import import_program
        ref=content['artifact_ref'];cache=getattr(self._local,'programs',None)
        path=self.objects.verify(ref)
        if cache is not None and ref in cache:return cache[ref]
        program=import_program(self.objects.get(ref))
        if cache is not None and len(cache)<16 and path.stat().st_size<=512*1024:cache[ref]=program
        return program

    def preview_program(self, content):
        """Read the program when available, preserving deferred worker diagnostics."""
        if 'source' in content:
            from packages.compiler.semantic.specification import SpecError
            from packages.contracts import HISTORICAL_PROFILE_ID
            from packages.execution.session import Session
            try:
                return Session(profile_id=HISTORICAL_PROFILE_ID).compile(content['source'], content['source_name'])
            except (OpenPineError, SpecError):
                return None
        try:
            return self.program(content)
        except (OpenPineError, ValueError, KeyError, TypeError):
            return None

    def build_plan(self,request,policy):
        from packages.execution.artifacts import import_program
        from packages.contracts.trading import BrokerSettings
        content=self.objects.get(request['input_ref'])
        if 'source' in content:
            if 'fx_snapshot_id' in request:invalid('FX requires a compiled request.','FX_UNUSED')
            if 'corporate_snapshot_id' in request:invalid('Corporate actions require a compiled corporate request.','ACTION_UNUSED')
            if 'broker_settings' in request:invalid('Broker settings require a successfully compiled strategy declaration.')
            return self._make_plan(request,policy)
        try:
            program=self.program(content)
        except (OpenPineError,ValueError,KeyError,TypeError):
            # Existing transports report source/artifact errors as worker results.
            return self._make_plan(request,policy)
        settings=BrokerSettings.from_payload(request['broker_settings']) if 'broker_settings' in request else None
        from packages.contracts.inputs import admitted_settings
        if admitted_settings(program,request.get('settings'))!=request.get('settings'):invalid('Configured programs require pinned execution settings before submission.')
        from packages.execution.environment import source_policy
        from packages.contracts.magnifier import admit
        admit(program,request.get('magnifier'))
        from packages.contracts.lower_tf import io_budget
        from packages.contracts.context_ir import request_nodes
        from .corporate import admit_snapshot, requests as action_requests
        if request.get('corporate_snapshot_id') and not action_requests(program):
            invalid('The program has no corporate-action requests.','ACTION_UNUSED')
        from packages.contracts.security_currency import target_currency, instrument_currency, pin_currency
        from packages.contracts.strategy_queries import account_currency
        strategy_fx=account_currency(program)
        security_fx=any(target_currency(n) for n in request_nodes(program))
        if request.get('fx_snapshot_id') and not (strategy_fx or security_fx or action_requests(program) or action_requests(program,rates=True)):
            invalid('The program has no currency requests.','FX_UNUSED')
        rates=None
        if strategy_fx or security_fx or action_requests(program) or action_requests(program,rates=True):
            rates=admit_snapshot(program,request,self.market.manifest(request['snapshot_id']),self.objects)
        simulation=source_policy(program,self.market.source(request['snapshot_id']),settings,inputs=request.get('settings'))
        if simulation is None and 'broker_settings' in request:invalid('Broker settings require a strategy declaration.')
        plan = self._make_plan(request,policy,simulation)
        from packages.contracts.synthetic_tickers import requires_pinned_routes
        from packages.contracts.footprint import requests as footprint_requests
        requests = request_nodes(program)
        ticker_routes = bool(requests) and requires_pinned_routes(program)
        if ticker_routes or any(has_symbol_option(n) for n in requests):
            from packages.contracts.optional_symbols import resolve_nodes, pinned_sites
            from packages.contracts.prepared_requests import resolved_requests
            from dataclasses import replace
            manifest = self.market.manifest(plan.snapshot_id)
            catalog = manifest['provenance'].get('symbol_catalog')
            pairs = {(plan.primary_context.symbol,plan.primary_context.timeframe):plan.snapshot_id,
                **{(b.context.symbol,b.context.timeframe):b.snapshot_id for b in plan.contexts}}
            nodes = resolved_requests(program,plan.settings,primary=plan.primary_context)
            rows = resolve_nodes(nodes,pairs,catalog,language_version=program.identity.language_version)
            sites=pinned_sites(rows,pairs,catalog,required=ticker_routes)
            if security_fx:
                chart=instrument_currency(manifest)
                currencies={plan.snapshot_id:chart}
                for site,node in zip(sites,nodes,strict=True):
                    if site.snapshot_id and site.snapshot_id not in currencies:
                        currencies[site.snapshot_id]=instrument_currency(self.market.manifest(site.snapshot_id))
                from packages.contracts.security_currency import conversion_inputs
                inputs=conversion_inputs(nodes,{s.call_site_id:currencies.get(s.snapshot_id) for s in sites},chart)
                sites=tuple(pin_currency(site,node,*inputs[site.call_site_id],rates)
                            for site,node in zip(sites,nodes,strict=True))
            plan = replace(plan,symbol_resolutions=sites)
        if (footprint_requests(program) or ticker_routes or len(plan.contexts)>7 or any(n.operation=='context.lower_tf' for n in requests)) and io_budget(
                program,plan.memory_mb,len(plan.contexts),bool(plan.magnifier),plan.settings,
                primary=plan.primary_context,resolutions=plan.symbol_resolutions)<8:
            invalid('Context readers require a larger worker memory budget.',
                    'RESOURCE_POLICY_INCOMPATIBLE' if len(plan.contexts)>7 else 'JOB_INVALID')
        return plan

    def freeze_input(self, content):
        with self.limiter.slot("prepare"):
            return self._freeze_input(content)

    def _freeze_input(self, content):
        validate_input(content)
        cache=getattr(self._local,'frozen_inputs',None);key=digest(content) if cache is not None else None
        if cache is not None and key in cache:
            for name in ('artifact_ref','source_ref'):
                if name in content:self.objects.verify(content[name])
            self.objects.verify(cache[key]);return cache[key]
        # A conservative routing check avoids loading the compiler for ordinary
        # indicator inputs. Candidate strategies still go through the real
        # parser, binder and IR validation; this does not accept any syntax.
        if 'source' in content and any(term in content['source'] for term in ('strategy','input','random','security','dividends','splits','earnings','financial','economic','currency_rate')):
            from packages.execution.session import Session
            from packages.execution.artifacts import export_program
            from packages.contracts import HISTORICAL_PROFILE_ID
            from packages.compiler.semantic.specification import SpecError
            try:
                session=Session(profile_id=HISTORICAL_PROFILE_ID)
                program=session.compile(content['source'],content['source_name']);session.validate_program(program)
            except (OpenPineError,SpecError):
                pass  # Preserve asynchronous worker diagnostics for invalid input.
            else:
                from packages.contracts.inputs import definitions
                from packages.contracts.context_ir import request_nodes
                from packages.contracts.prepared_requests import uses_prepared
                from packages.contracts.footprint import requests as footprint_requests
                from packages.contracts.corporate import requests as action_requests
                random_sites=[]
                if action_requests(program) or action_requests(program,rates=True) or program.statements[0].operation in STRATEGY_DECLARATIONS or definitions(program, random_sites=random_sites) or random_sites or uses_prepared(program) or footprint_requests(program) or any(n.operation=='context.lower_tf' or has_symbol_option(n) for n in request_nodes(program)):
                    content={'artifact_ref':self.objects.put(export_program(program)),'source_ref':self.objects.put(content)}
        if "artifact" in content:
            content = {"artifact_ref": self.objects.put(content["artifact"])}
        if "artifact_ref" in content:
            self.objects.verify(content["artifact_ref"])
        if "source_ref" in content:
            original = self.objects.get(content["source_ref"])
            if type(original) is not dict or original.keys() != {"source", "source_name"}:
                invalid("Invalid source reference.")
            validate_input(original)
        ref = self.objects.put(content)
        self.pin("input:" + ref, ref)
        if cache is not None and len(cache)<16:cache[key]=ref
        return ref

    def freeze(self, request):
        with self.limiter.slot("prepare"):
            return self._freeze(request)

    def _freeze(self, request):
        validate_request(request)
        if 'fx_snapshot_id' in request:
            ref = request['fx_snapshot_id']
            self.objects.verify(ref)
            return {**self._freeze({k:v for k,v in request.items() if k!='fx_snapshot_id'}), 'fx_snapshot_id':ref}
        if 'corporate_snapshot_id' in request:
            ref = request['corporate_snapshot_id']
            self.objects.verify(ref)
            return {**self._freeze({k:v for k,v in request.items() if k!='corporate_snapshot_id'}), 'corporate_snapshot_id':ref}
        if 'visible_range' in request:
            from packages.execution.driver import pin_visible_range
            frozen = self._freeze({key: value for key, value in request.items() if key != 'visible_range'})
            source = self.market.source(frozen['snapshot_id'], memory_mb=32, threads=1)
            return {**frozen, 'visible_range': pin_visible_range(source, request['visible_range'])}
        if 'execution_time_ms' in request:
            frozen = self._freeze({key: value for key, value in request.items() if key != 'execution_time_ms'})
            return {**frozen, 'execution_time_ms': request['execution_time_ms']}
        if request.get('schema_version')=='openpine.job-request.8':
            selected=request['magnifier']
            base={k:v for k,v in request.items() if k!='magnifier'}
            base['schema_version']='openpine.job-request.7' if base.get('evaluation_window') is not None else 'openpine.job-request.6'
            if base.get('settings','absent') is None and base['schema_version'].endswith('.6'):
                base.pop('settings');base['inputs']={}
            frozen=self._freeze(base)
            from packages.execution.artifacts import import_program
            from packages.contracts.magnifier import admit
            content=self.objects.get(frozen['input_ref'])
            if 'artifact_ref' not in content:invalid('Magnifier requires successfully compiled input.')
            program=self.program(content)
            admit(program,selected)
            from packages.execution.magnifier_feed import coverage
            coverage(self.market.source(frozen['snapshot_id'],memory_mb=32,threads=1),
                self.market.source(selected['snapshot_id'],memory_mb=32,threads=1),selected['missing'])
            return {**frozen,'schema_version':'openpine.job-request.8','settings':frozen.get('settings'),'magnifier':dict(selected)}
        if request.get('schema_version')=='openpine.job-request.7':
            window=request['evaluation_window']
            configured={k:v for k,v in request.items() if k!='evaluation_window'}
            if configured.get('settings','absent') is None:
                configured.pop('settings');configured['inputs']={}
            frozen=self._freeze({**configured,'schema_version':'openpine.job-request.6'})
            if request.get('settings','absent') is None and frozen.get('settings') is not None:
                invalid('Null execution settings require a program without configurable inputs.')
            frozen.setdefault('settings',None)
            identity=self.market.manifest(frozen['snapshot_id'])['identity']
            if not window['warmup_start_ms']<=identity['first_ms']<=window['score_start_ms']<=identity['last_ms']<window['end_ms']:
                invalid('Snapshot does not fit its research window or contains no scored bars.')
            return {**frozen,'schema_version':'openpine.job-request.7','evaluation_window':dict(window)}
        if request["schema_version"].endswith(".1"):
            snapshot_id = self.market.save(snapshot_from_payload(request["snapshot"]))
            content = request["input"]
        else:
            snapshot_id = request["snapshot_id"]
            self.market.manifest(snapshot_id)
            content = self.objects.get(request["input_ref"])
        normalized={"schema_version": "openpine.job-request.2", "input_ref": self.freeze_input(content),
            "snapshot_id": snapshot_id, "timeout_seconds": request["timeout_seconds"]}
        if request["schema_version"] in ("openpine.job-request.4","openpine.job-request.5","openpine.job-request.6"):
            normalized.update(schema_version=request["schema_version"],primary_context=request.get("primary_context"),contexts=request.get("contexts",[]))
            if request.get('broker_settings') is not None:normalized['broker_settings']=request['broker_settings']
            plan=self._make_plan(normalized,ResourcePolicy())
            for context,sha in ([ (plan.primary_context,snapshot_id)] if plan.primary_context else [])+[(b.context,b.snapshot_id) for b in plan.contexts]:
                manifest=self.market.manifest(sha);identity=manifest["identity"]
                if ((context.context_id,context.symbol,context.timeframe)!=(identity["context_id"],identity["symbol"],identity["timeframe"])
                        or context.source!=manifest["provenance"]["provider"]):
                    invalid("Context metadata/source differs from its pinned snapshot.","CONTEXT_INPUT")
        frozen=self.objects.get(normalized['input_ref'])
        program=None
        if 'artifact_ref' in frozen:
            from packages.execution.artifacts import import_program
            from packages.contracts.inputs import admitted_settings,settings_for
            try:
                program=self.program(frozen)
                settings=admitted_settings(program,request['settings']) if 'settings' in request else settings_for(program,request.get('inputs'))
            except (OpenPineError,ValueError,KeyError,TypeError):
                if request['schema_version']=='openpine.job-request.6':raise
                # Legacy transports keep reporting incompatible IR as worker results.
                # Only explicitly configured submissions require early input admission.
                settings=None
            if settings is not None:normalized.update(schema_version='openpine.job-request.6',settings=settings)
            elif normalized['schema_version']=='openpine.job-request.6':
                normalized['schema_version']='openpine.job-request.5' if 'broker_settings' in normalized else 'openpine.job-request.4' if normalized.get('primary_context') is not None else 'openpine.job-request.2'
                if normalized['schema_version']=='openpine.job-request.2':
                    normalized.pop('primary_context',None);normalized.pop('contexts',None)
        elif request['schema_version']=='openpine.job-request.6':
            invalid('Input overrides require a successfully compiled program.')
        from packages.contracts.dynamic_requests import additional_market_limit
        supplied = len(normalized.get('contexts',[]))
        if supplied > 7 and supplied > additional_market_limit(program):
            invalid('Snapshot catalogue exceeds the market limit for this program.','CONTEXT_INPUT')
        if program is not None:
            from packages.contracts.prepared_requests import uses_prepared
            from packages.contracts.visible_range import uses_visible_range
            from packages.contracts.context_ir import request_nodes
            from packages.contracts.footprint import requests as footprint_requests
            from packages.contracts.legacy_data import literal_service
            if uses_prepared(program) or footprint_requests(program) or any(
                    has_symbol_option(node) or literal_service(node) for node in request_nodes(program)):
                normalized=self.prepared_contexts(program,normalized)
            if uses_visible_range(program):
                from packages.execution.driver import pin_visible_range
                source = self.market.source(normalized['snapshot_id'], memory_mb=32, threads=1)
                normalized['visible_range'] = pin_visible_range(source)
        return normalized

    def prepared_contexts(self,program,request):
        """Select a per-run graph from the supplied finite snapshot catalogue."""
        from dataclasses import asdict
        from packages.contracts.prepared_requests import graph
        from packages.contracts.contexts import MarketContext
        from packages.contracts.calendar import requestable
        from packages.contracts.lower_tf import requestable as lower_requestable,options
        from packages.contracts.prepared_requests import resolved_requests
        primary=request.get('primary_context')
        if primary is None:
            manifest=self.market.manifest(request['snapshot_id']);identity=manifest['identity']
            primary=asdict(MarketContext(identity['context_id'],identity['symbol'],identity['timeframe'],manifest['provenance']['provider']))
        from packages.contracts.primary_targets import uses_primary
        if uses_primary(program):
            manifest=self.market.manifest(request['snapshot_id']);identity=manifest['identity']
            actual=asdict(MarketContext(identity['context_id'],identity['symbol'],identity['timeframe'],manifest['provenance']['provider']))
            if primary!=actual:invalid('Primary metadata differs from its pinned snapshot.','CONTEXT_INPUT')
        selected=graph(program,request.get('settings'),primary=primary);required={(r['symbol'],r['timeframe']) for r in selected['requests']}
        pair=lambda c:(c['symbol'],c['timeframe'])
        catalog=request.get('contexts',[]);pairs=[pair(primary),*(pair(b['context']) for b in catalog)]
        if len(pairs)!=len(set(pairs)):invalid('Prepared contexts have ambiguous market identities.','CONTEXT_INPUT')
        from packages.contracts.optional_symbols import resolve_nodes
        catalog_evidence = self.market.manifest(request['snapshot_id'])['provenance'].get('symbol_catalog')
        nodes = resolved_requests(program,request.get('settings'),primary=primary)
        if catalog_evidence is not None or any(n.overload_id.endswith('.dynamic') for n in nodes):
            receipts = resolve_nodes(nodes,pairs,catalog_evidence,language_version=program.identity.language_version)
            required = {(r['symbol'],r['timeframe']) for r in receipts if r['resolution'] == 'bound'}
        from packages.contracts.footprint import requests as footprint_requests, requirement
        if footprint_requests(program):
            from packages.contracts.environment import validate_instrument_envelope
            if request.get('magnifier'):
                invalid('Footprint requires a complete chart bar without Bar Magnifier.','FOOTPRINT_DATA')
            try:
                required.add(requirement(MarketContext.from_payload(primary)))
                envelope=self.market.manifest(request['snapshot_id'])['provenance'].get('environment')
                validate_instrument_envelope(envelope)
            except ValueError as error:
                invalid(f'Footprint requires valid primary timeframe and pinned mintick. {error}','FOOTPRINT_DATA')
        missing=required-set(pairs)
        if missing:invalid('Missing prepared contexts: '+', '.join(f'{s} / {tf}' for s,tf in sorted(missing)),'CONTEXT_INPUT')
        from packages.contracts.nested_requests import enclosing_intervals
        enclosing = enclosing_intervals(nodes)
        for node in nodes:
            tf=node.arguments[1].expression.value
            if node.operation=='context.lower_tf':
                if not lower_requestable(primary['timeframe'],tf) and not options(node)[0]:invalid('Lower requests require a smaller divisible interval.','CONTEXT_INPUT')
            elif not all(requestable(t,tf) for t in enclosing.get(node.call_site_id,(primary['timeframe'],))):
                invalid('security requires a same/higher context interval.','CONTEXT_INPUT')
        return {**request,'schema_version':'openpine.job-request.6' if request.get('settings') else 'openpine.job-request.5' if request.get('broker_settings') else 'openpine.job-request.4',
            'primary_context':primary,'contexts':[b for b in catalog if pair(b['context']) in required and pair(b['context'])!=pair(primary)]}

    def migrate(self, directory, policy):
        repo = self.repository
        if not repo.scanned("__legacy_scan_v1__"):
            for path in sorted(directory.glob("*/status.json")):
                job_id = path.parent.name
                if not re.fullmatch(r"[0-9a-f]{32}", job_id):
                    continue
                try:
                    state = read_json(path)
                    if state["job_id"] != job_id or state["status"] not in {*TERMINAL_STATUSES, "queued", "running"}:
                        raise ValueError("Invalid legacy state.")
                    request = self.freeze(read_json(path.parent / "request.json"))
                    state.update(attempt_id=None, attempt_count=0, result_id=None)
                    if state["status"] not in TERMINAL_STATUSES:
                        state.update(status="failed", finished_at=time.time(), result_sha256=None,
                            error={"code": "HOST_RESTARTED", "message": "Imported interrupted legacy job."})
                    elif state.get("result_sha256"):
                        result = read_json(path.parent / "result.json", max_bytes=32*1024*1024)
                        if digest(result) != state["result_sha256"]:
                            raise ValueError("Legacy result hash mismatch.")
                        state["result_id"] = self.objects.put(result)
                    repo.insert(state, request, imported_from=str(path), plan=make_plan(request, policy))
                except (OSError, ValueError, KeyError, TypeError) as error:
                    repo.record_import(str(path), error=str(error))
            repo.record_import("__legacy_scan_v1__")
        # Upgrade existing catalog v1 jobs exactly once. Interrupted plans thereafter
        # retain their submitted policy, regardless of current coordinator defaults.
        if not repo.scanned("__run_plans_v1__"):
            for state in repo.list(limit=2**63-1):
                try:
                    repo.plan(state["job_id"])
                except KeyError:
                    repo.attach_plan(state["job_id"], make_plan(repo.request(state["job_id"]), policy))
            repo.record_import("__run_plans_v1__")
