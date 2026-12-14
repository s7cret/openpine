"""Durable preparation over the existing history service, snapshots and job scheduler."""
from dataclasses import asdict,replace
import threading

from packages.contracts import HISTORICAL_PROFILE_ID,OpenPineError
from packages.contracts.launch import validate_launch,hex_id
from packages.contracts.contexts import MarketContext
from packages.contracts.context_ir import request_nodes,request_flags
from packages.contracts.calendar import requestable
from packages.contracts.inputs import settings_for,transport_values
from packages.contracts.market import HistoryRequest
from packages.contracts.marketdata import DataQuery
from packages.contracts.market_schedule import MarketSchedule
from packages.contracts.wire import digest,loads,canonical
from packages.execution.artifacts import import_program
from packages.execution.session import Session
from packages.contracts.calendar import floor_open,next_open
from packages.marketdata.coverage import coverage_report
from packages.storage.launch import LaunchRepository


class Launches:
    def __init__(self,manager,history):
        self.manager,self.history=manager,history
        self.repository=LaunchRepository(manager.db)
        self.lock=threading.RLock();self.session=None

    def program(self,input_ref):
        hex_id(input_ref);frozen=self.manager.objects.get(input_ref)
        if 'artifact_ref' not in frozen:raise ValueError('Prepare a successfully compiled program first.')
        program=import_program(self.manager.objects.get(frozen['artifact_ref']))
        self.session=self.session or Session(profile_id=HISTORICAL_PROFILE_ID)
        self.session.validate_program(program)
        return program

    def requirements(self,input_ref,inputs=None,*,settings=None,primary_context=None,explain=False,mode_options=None,random_seed=None):
        program=self.program(input_ref)
        if not explain:return requirements_for(program,input_ref,inputs,settings=settings,primary_context=primary_context)
        from apps.openpine.passport import explain as passport
        if settings is not None:raise ValueError('Passport accepts explicit input overrides, not internal settings.')
        report=passport(program,session=self.session,inputs=inputs,primary_context=primary_context,options=mode_options,random_seed=random_seed)
        if report['status']=='rejected':
            return {'schema_version':'openpine.launch-requirements.3','status':'rejected','input_ref':input_ref,'contexts':[],'passport':report,'passport_json':canonical(report).decode('utf-8')}
        return {**report['requirements'],'input_ref':input_ref,'passport':report,'passport_json':canonical(report).decode('utf-8')}

    def inspection(self,key):
        """Read the saved preparation without advancing it or acquiring history."""
        with self.lock,self.manager.limiter.slot('read'):
            row=self.repository.get(key);config,state=row['config'],row['state']
            primary=self.primary_metadata(config['primary'])
            options={'execution_mode':'magnifier' if config.get('magnifier') else 'history'}
            if config.get('broker_settings') is not None:options['broker_settings']=config['broker_settings']
            if config.get('magnifier'):
                child=self.manager.market.manifest(config['magnifier']['snapshot_id'])
                d=child['identity'];options.update(magnifier=config['magnifier'],lower_context=asdict(MarketContext(d['context_id'],d['symbol'],d['timeframe'],child['provenance']['provider'])))
            prepared=self.manager.objects.get(state['prepared_ref']) if state.get('prepared_ref') else None
            frozen=(prepared['plan'].get('settings') or {}) if prepared else {}
            report=self.requirements(config['input_ref'],config['inputs'],primary_context=primary,explain=True,
                                     mode_options=options,random_seed=frozen.get('random_seed'))['passport']
            from packages.execution.identity import plan_identity
            bound={'launch_id':key,'status':state['status'],'data_validation_recorded':False,'data_checked_now':False,'resources_reserved':False}
            if state.get('prepared_ref'):
                plan=prepared['plan'];execution,spec=plan_identity()
                compatible=plan['execution_sha256']==execution and plan['spec_lock_sha256']==spec
                bound.update(data_validation_recorded=True,plan_compatible=compatible,
                    validation_scope='saved_preparation_coverage_and_plan; live resources and worker admission remain unchecked',
                    datasets=[{'snapshot_id':d['snapshot_id'],'context':d['context'],'coverage':d['coverage']} for d in prepared['datasets']])
                if report['status']=='described':report['readiness']['status']='saved_plan_compatible' if compatible else 'blocked_incompatible_plan'
            report['saved_preparation']=bound
            if state.get('prepared_ref'):
                from .bound_passport import binding
                report['binding']=binding(self,key)[0]
            return {'passport':report,'passport_json':canonical(report).decode('utf-8')}

    def validation(self,key,expected=None):
        from .bound_passport import validate
        with self.lock,self.manager.limiter.slot('prepare'):
            result=validate(self,key,expected)
            try:report=self.inspection(key)['passport']
            except (OpenPineError,ValueError,OSError,KeyError,TypeError) as error:
                from .passport import rejected
                report=rejected(error,'bound_inputs')
            report['validation']=result
            report['readiness']['status']='inputs_validated' if result['status']=='validated' else 'blocked_inputs'
            if result['status']=='validated':
                report['instrument_metadata_checked']=True
                if report.get('saved_preparation') is not None:report['saved_preparation'].update(data_checked_now=True,validation_receipt_sha256=result['receipt_sha256'])
                if report.get('selection') is not None:report['selection'].update(status='inputs_validated',data_checked=True,issues=[],execution_profiles=result['execution_profiles'])
            return {'validation':result,'passport':report,'passport_json':canonical(report).decode('utf-8')}

    def execution(self,key):
        from .bound_passport import execution
        with self.lock,self.manager.limiter.slot('read'):
            report=self.inspection(key)['passport'];result=execution(self,key)
            report['execution']=result
            if report.get('evidence') is not None:report['evidence']['whole_program_execution_verified']=result['whole_program_execution_verified']
            return {'execution':result,'passport':report,'passport_json':canonical(report).decode('utf-8')}

    def history_spec(self,payload):
        names={'input_ref','snapshot_id','symbol','timeframe','window','gap_policy','source'}
        if type(payload) is not dict or not names<=payload.keys()<=names|{'inputs'}:raise ValueError('Invalid context acquisition proposal.')
        primary=self.primary_metadata({'kind':'snapshot','snapshot_id':payload['snapshot_id']})
        requirements=self.requirements(payload['input_ref'],payload.get('inputs'),primary_context=primary)
        required={(r['symbol'],r['timeframe']) for r in requirements['contexts']}
        if (payload['symbol'],payload['timeframe']) not in required:raise ValueError('Context does not belong to this program.')
        primary=self.manager.market.manifest(payload['snapshot_id'])['identity'];window=payload['window']
        if window is not None:
            from packages.contracts.optimization import evaluation_window
            evaluation_window(window)
        start=window['warmup_start_ms'] if window else primary['first_ms']
        end=window['end_ms'] if window else next_open(primary['last_ms'],primary['timeframe'])
        from packages.contracts.market import InstrumentKey
        row=next(r for r in requirements['contexts'] if (r['symbol'],r['timeframe'])==(payload['symbol'],payload['timeframe']))
        stop=next_open(end-1,payload['timeframe']) if any(r['historical_future'] for r in row['requests']) else floor_open(end,payload['timeframe'])
        if floor_open(start,payload['timeframe'])>=stop:raise ValueError('Select enough warmup history to include a closed requested bar, or bind an existing snapshot.')
        request=HistoryRequest(InstrumentKey.from_pine(payload['symbol']),payload['timeframe'],
            floor_open(start,payload['timeframe']),stop,
            payload['gap_policy'],source=payload['source'])
        from packages.marketdata.timeframes import check
        check(request.timeframe)
        return {'kind':'history','request':request.payload()}

    def _source_pair(self,spec):
        if spec['kind']=='snapshot':
            identity=self.manager.market.manifest(spec['snapshot_id'])['identity']
            return identity['symbol'],identity['timeframe']
        request=HistoryRequest.from_payload(spec['request'])
        return request.instrument.pine_symbol,request.timeframe

    def primary_metadata(self,spec):
        symbol,tf=self._source_pair(spec)
        return MarketContext('primary',symbol,tf,'launch-metadata.1')

    def _check_graph(self,config):
        from packages.marketdata.timeframes import check
        for spec in [config['primary'],*config['contexts']]:
            if spec['kind']=='history':
                history=HistoryRequest.from_payload(spec['request']);check(history.timeframe)
                if (history.instrument.exchange,history.instrument.market,history.instrument.price_kind)!=('binance','spot','trade'):
                    raise ValueError('The configured provider serves Binance Spot trade candles.')
        requirements=self.requirements(config['input_ref'],config['inputs'],primary_context=self.primary_metadata(config['primary']));primary=self._source_pair(config['primary'])
        from packages.contracts.fx import Rates
        from packages.contracts.corporate import fail
        rates = Rates(self.manager.objects.get(config['fx_snapshot_id'])) if config.get('fx_snapshot_id') else None
        for req in requirements.get('fx_rates', ()):
            if rates is None:fail('FX_SNAPSHOT','Select a pinned FX snapshot.')
            rates.bind(req['base'],req['quote'],req['ignore_invalid_currency'])
        if requirements.get('corporate_actions'):
            from packages.contracts.corporate import ActionIndex, fail
            if 'corporate_snapshot_id' not in config:
                fail('ACTION_SNAPSHOT','Select a pinned corporate-action snapshot.')
            index = ActionIndex(self.manager.objects.get(config['corporate_snapshot_id']))
            for req in requirements['corporate_actions']:
                index.select_request(req, req['currency'], rates)
        pairs=[primary,*[self._source_pair(spec) for spec in config['contexts']]]
        if len(set(pairs))!=len(pairs):raise ValueError('Ambiguous symbol/timeframe sources.')
        required={(r['symbol'],r['timeframe']) for r in requirements['contexts']}
        from packages.contracts.optional_symbols import resolutions
        catalog = (self.manager.market.manifest(config['primary']['snapshot_id'])['provenance'].get('symbol_catalog')
                   if config['primary']['kind'] == 'snapshot' else None)
        rows = [{**site,'symbol':row['symbol'],'timeframe':row['timeframe']}
                for row in requirements['contexts'] for site in row['requests']]
        dynamic_sites = {row['call_site_id'] for row in rows if row.get('dynamic')}
        if not dynamic_sites and len(config['contexts']) > 7:
            raise ValueError('At most seven additional contexts for a static program.')
        if catalog is not None or dynamic_sites:
            resolutions(rows,pairs,catalog,dynamic_sites=dynamic_sites,language_version=requirements["language_version"])
        elif not required<=set(pairs):raise ValueError('Missing contexts: '+', '.join(f'{s} / {tf}' for s,tf in sorted(required-set(pairs))))
        if set(pairs[1:])-required:raise ValueError('Additional sources must belong to a written request.')
        from packages.contracts.lower_tf import requestable as lower_requestable
        from packages.contracts.synthetic_tickers import requestable as synthetic_requestable
        for row in requirements['contexts']:
            for request in row['requests']:
                if request.get('kind')=='lower_tf':
                    if not lower_requestable(primary[1],row['timeframe']) and not request['ignore_invalid_timeframe']:
                        raise ValueError('Lower requests require a smaller divisible UTC minute interval.')
                elif request.get('kind')!='footprint' and not all((synthetic_requestable if 'synthetic_settings' in request else requestable)(t,row['timeframe'])
                             for t in request.get('enclosing_intervals',(primary[1],))):
                    raise ValueError('security requires a supported same/higher context interval.')
        settings_for(self.program(config['input_ref']),config['inputs'])
        return requirements

    def create(self,config):
        validate_launch(config)
        with self.lock,self.manager.lock,self.manager.limiter.slot('prepare'):
            self._check_graph(config);self.repository.create(config)
        return self.status(config['request_id'])

    def _prepare(self,config,state):
        manager=self.manager;ids=[s['snapshot_id'] for s in state['sources']]
        window=config.get('window')
        if window:
            ids[0]=manager.market.slice(ids[0],window['warmup_start_ms'],window['end_ms'])
        primary=manager.market.manifest(ids[0]);p=primary['identity']
        start=window['warmup_start_ms'] if window else p['first_ms']
        end=window['end_ms'] if window else next_open(p['last_ms'],p['timeframe'])
        if window and (not p['first_ms']<=window['score_start_ms']<=p['last_ms'] or next_open(p['last_ms'],p['timeframe'])>end):
            raise ValueError('The primary snapshot has no bars in its evaluation interval.')
        reqs=self.requirements(config['input_ref'],config['inputs'],primary_context=self.primary_metadata({'kind':'snapshot','snapshot_id':ids[0]}));modes={(r['symbol'],r['timeframe']):{n['lookahead'] for n in r['requests']} for r in reqs['contexts']}
        reports=[];contexts=[]
        for index,sha in enumerate(ids):
            manifest=manager.market.manifest(sha);identity=manifest['identity'];tf=identity['timeframe']
            a=start if index==0 else floor_open(start,tf)
            b=end if index==0 or 'on' not in modes.get((identity['symbol'],tf),()) else next_open(end-1,tf)
            if index:b=floor_open(b,tf)
            if window and index:
                lo=floor_open(window['warmup_start_ms'],tf)
                hi=next_open(window['end_ms']-1,tf)
                pinned=manifest['provenance'].get('market_schedule')
                # A closed secondary market has no slice to store. Keep its pinned
                # history so gaps_off can still return the last confirmed value.
                if pinned is None or not MarketSchedule.from_payload(pinned,tf).closed_throughout(lo,hi):
                    ids[index]=manager.market.slice(sha,lo,hi)
                    manifest=manager.market.manifest(ids[index]);identity=manifest['identity']
            context=MarketContext(identity['context_id'],identity['symbol'],tf,manifest['provenance']['provider'])
            if index:contexts.append({'context':asdict(context),'snapshot_id':ids[index]})
            else:primary_context=asdict(context)
            report=None
            if a<b:
                query=DataQuery(identity['symbol'],tf,a,b)
                report=coverage_report(query,manager.market.source(ids[index]).rows(a,b),as_of=b,
                                       market_schedule=manifest['provenance'].get('market_schedule'))
                if not report['requested_complete'] and config['gap_policy']=='fail':
                    raise ValueError(f'Incomplete data for {identity["symbol"]} / {tf}: {report["counts"]}. Choose an explicit gap policy.')
            reports.append({'context':asdict(context),'snapshot_id':ids[index],'identity':identity,'coverage':report,
                'loaded_start_ms':identity['first_ms'],'loaded_end_ms':next_open(identity['last_ms'],tf),
                'required_start_ms':a,'required_end_ms':b})
        if len({r['context']['context_id'] for r in reports})!=len(reports):raise ValueError('Context ids must be unique across snapshots.')
        request={'schema_version':'openpine.job-request.6','input_ref':config['input_ref'],'snapshot_id':ids[0],
            'timeout_seconds':config['timeout_seconds'],'inputs':config['inputs'],'primary_context':primary_context,'contexts':contexts}
        if config.get('broker_settings') is not None:request['broker_settings']=config['broker_settings']
        if window and window['score_start_ms']>window['warmup_start_ms']:
            request.update(schema_version='openpine.job-request.7',evaluation_window=window)
        if config.get('magnifier') is not None:request.update(schema_version='openpine.job-request.8',magnifier=config['magnifier'])
        if 'execution_time_ms' in config:request['execution_time_ms']=config['execution_time_ms']
        if 'fx_snapshot_id' in config:request['fx_snapshot_id']=config['fx_snapshot_id']
        if 'corporate_snapshot_id' in config:request['corporate_snapshot_id']=config['corporate_snapshot_id']
        if 'visible_range' in config:request['visible_range']=config['visible_range']
        if reqs.get('corporate_actions'):
            reqs = {**reqs, 'corporate_actions':[{**row,'start_ms':start,'end_ms':end,
                    'snapshot_id':config['corporate_snapshot_id']} for row in reqs['corporate_actions']]}
        frozen=manager.preparation.freeze(request)
        plan=replace(manager.preparation.build_plan(frozen,manager.policy),checkpoint_interval_bars=config.get('checkpoint_interval_bars',100000))
        if plan.fx_snapshot_id:
            from packages.execution.corporate import planned_rates
            from packages.contracts.corporate import ActionIndex
            program = manager.preparation.program(manager.objects.get(plan.input_ref))
            actions = ActionIndex(manager.objects.get(plan.corporate_snapshot_id)) if plan.corporate_snapshot_id else None
            currency = manager.market.manifest(plan.snapshot_id)['provenance'].get('environment',{}).get('instrument',{}).get('currency')
            reqs = {**reqs, 'fx_rates':planned_rates(program,plan.settings,primary_context,actions,currency,plan.fx_snapshot_id,start,end,plan.symbol_resolutions)}
            fx=manager.objects.get(plan.fx_snapshot_id)
            reqs['fx_snapshot']={'snapshot_id':plan.fx_snapshot_id,'source':fx['source'],
                'pairs':[{k:pair[k] for k in ('base','quote','start_ms','end_ms')} for pair in fx['pairs']]}
        pause=config.get('pause_after_bars')
        if pause is not None and pause>p['count']:raise ValueError('Pause boundary exceeds the prepared input.')
        return {'schema_version':'openpine.prepared-launch.1','request':frozen,'plan':plan.payload(),
            'requirements':reqs,'datasets':reports,'window':window,'gap_policy':config['gap_policy']}

    def status(self,key):
        with self.lock,self.manager.lock:
            row=self.repository.get(key);config,state=row['config'],row['state']
            if state['status']=='preparing':
                try:
                    for spec,selected in zip([config['primary'],*config['contexts']],state['sources'],strict=True):
                        if selected['snapshot_id']:continue
                        if selected['task_id'] is None:
                            selected['task_id']=self.history.submit(spec['request'])['task_id'];self.repository.save(state)
                        task=self.history.status(selected['task_id'])
                        if task['status'] in ('failed','cancelled','empty'):raise ValueError('History preparation stopped: '+str(task.get('error') or task['status']))
                        if task['status']=='interrupted':self.history.resume(selected['task_id'])
                        if task['status']=='succeeded':selected['snapshot_id']=task['snapshot_id'];self.repository.save(state)
                    if all(s['snapshot_id'] for s in state['sources']):
                        with self.manager.limiter.slot('prepare'):prepared=self._prepare(config,state)
                        state.update(prepared_ref=self.manager.objects.put(prepared),status='ready',error=None)
                        self.repository.save(state)
                except (ValueError,KeyError) as error:
                    state.update(status='failed',error=str(error));self.repository.save(state)
                except OpenPineError as error:
                    if error.diagnostic.code!='COORDINATOR_BUSY':
                        state.update(status='failed',error=error.diagnostic.message);self.repository.save(state)
            result={**state,'config':config}
            if state['prepared_ref']:
                prepared=self.manager.objects.get(state['prepared_ref'])
                result.update(prepared=prepared,base=self._base(prepared))
            return result

    @staticmethod
    def _base(prepared):
        request=prepared['request'];settings=request.get('settings')
        base={k:request[k] for k in ('input_ref','snapshot_id','timeout_seconds','primary_context','contexts','broker_settings','magnifier') if k in request}
        base['inputs']=transport_values(settings['values']) if settings else {}
        return base

    def research_base(self,key,snapshots):
        if type(snapshots) is not list or len(snapshots)>7 or any(type(s) is not str for s in snapshots) or len(set(snapshots))!=len(snapshots):raise ValueError('Choose at most seven distinct catalogue snapshots.')
        state=self.repository.get(key)['state']
        if state['status'] not in ('ready','submitted') or not state['prepared_ref']:raise ValueError('Prepare the launch before choosing research datasets.')
        base=self._base(self.manager.objects.get(state['prepared_ref']));contexts=list(base.get('contexts',[]));primary=base['primary_context']
        known={(primary['symbol'],primary['timeframe']),*((b['context']['symbol'],b['context']['timeframe']) for b in contexts)}
        selected={b['snapshot_id'] for b in contexts}|{base['snapshot_id']}
        for sha in snapshots:
            hex_id(sha)
            if sha in selected:continue
            manifest=self.manager.market.manifest(sha);identity=manifest['identity'];pair=identity['symbol'],identity['timeframe']
            if pair in known:raise ValueError('Research catalogue contains multiple revisions of one market context.')
            context=MarketContext(identity['context_id'],*pair,manifest['provenance']['provider'])
            contexts.append({'context':asdict(context),'snapshot_id':sha});known.add(pair);selected.add(sha)
        if len(contexts)>7 or len({primary['context_id'],*(b['context']['context_id'] for b in contexts)})!=1+len(contexts):raise ValueError('Research catalogue exceeds the context budget or repeats context ids.')
        return {**base,'contexts':contexts}

    def start(self,key,expected=None):
        with self.lock:
            state=self.status(key)
            if state['status'] not in ('ready','submitted'):raise ValueError('Preparation is not ready.')
            prepared=state['prepared'];request=prepared['request']
            self.program(request['input_ref'])
            from packages.contracts.storage import RunPlan
            plan=RunPlan.from_payload(prepared['plan'])
            # A stable job id recovers a crash after INSERT and before linking the UI preparation.
            from .bound_passport import binding,validate
            if expected is not None and binding(self,key)[0]['sha256']!=expected:raise ValueError('Launch binding changed; prepare the selected configuration again.')
            if not self.manager.db.execute('SELECT 1 FROM jobs WHERE job_id=?',(key,)):
                with self.manager.limiter.slot('prepare'):checked=validate(self,key,expected)
                if checked['status']!='validated':raise ValueError(checked['issues'][0]['diagnostic']['message'])
            with self.manager.lock:
                try:job=self.manager.repository.get(key)
                except KeyError:
                    if len(self.manager.repository.active())>=self.manager.capacity:raise ValueError('Job queue is full.')
                    job=self.manager.enqueue_prepared(request,plan,job_id=key,pause_after=state['config'].get('pause_after_bars'))
                else:
                    if self.manager.request(key)!=request or self.manager.plan(key)!=plan:raise ValueError('Preparation job identity conflict.')
                row=self.repository.get(key)['state'];row.update(status='submitted',job_id=key);self.repository.save(row)
                return job

    def cancel(self,key):
        with self.lock,self.manager.lock:
            row=self.repository.get(key);state=row['state']
            if state['status']=='submitted':return self.manager.cancel(key)
            # History tasks are shared; stopping one preparation must not cancel another consumer.
            state.update(status='cancelled');self.repository.save(state)
        return self.status(key)

    def resume(self,key):
        with self.lock,self.manager.lock:
            row=self.repository.get(key);state=row['state']
            if state['status'] not in ('cancelled','failed'):raise ValueError('Preparation is not resumable.')
            for selected in state['sources']:
                if selected['task_id'] and not selected['snapshot_id']:
                    task=self.history.status(selected['task_id'])
                    if task['status'] in ('failed','cancelled','interrupted'):self.history.resume(selected['task_id'])
            state.update(status='ready' if state['prepared_ref'] else 'preparing',error=None);self.repository.save(state)
        return self.status(key)

    def list(self):return [r['state'] for r in self.repository.list()]

    def source(self,key):
        config=self.repository.get(key)['config'];content=self.manager.objects.get(config['input_ref'])
        return {'source':self.manager.objects.get(content['source_ref']) if 'source_ref' in content else None}

    def sources(self,key):
        config=self.repository.get(key)['config']
        return {'sources':[{'symbol':pair[0],'timeframe':pair[1]} for pair in
            (self._source_pair(spec) for spec in [config['primary'],*config['contexts']])]}

    def configuration(self,job_id):
        request=self.manager.request(job_id);content=self.manager.objects.get(request['input_ref'])
        source=self.manager.objects.get(content['source_ref']) if 'source_ref' in content else content if 'source' in content else None
        settings=request.get('settings')
        ids=[request['snapshot_id'],*(b['snapshot_id'] for b in request.get('contexts',[])),*([request['magnifier']['snapshot_id']] if request.get('magnifier') else [])]
        graph_fields={}
        if 'artifact_ref' in content:
            program=import_program(self.manager.objects.get(content['artifact_ref']))
            from packages.contracts.prepared_requests import uses_prepared,graph
            if uses_prepared(program):graph_fields={'context_graph':graph(program,settings,primary=request.get('primary_context'))}
        return {'schema_version':'openpine.saved-launch.1','job_id':job_id,'source':source,**graph_fields,
            'input_ref':request['input_ref'],'inputs':transport_values(settings['values']) if settings else {},
            'request':request,'plan':self.manager.plan(job_id).payload(),
            'state':self.manager.get(job_id),
            'launch_config':self.repository.get(job_id)['config'] if self.manager.db.execute('SELECT 1 FROM launches WHERE launch_id=?',(job_id,)) else None,
            'datasets':[self.manager.market.manifest(sha)['identity'] for sha in ids]}

    def snapshots(self,offset=0,limit=50):
        if type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=50:raise ValueError('Invalid snapshot page.')
        rows=self.manager.db.execute('SELECT snapshot_id FROM datasets ORDER BY created_at DESC,snapshot_id LIMIT ? OFFSET ?',(limit+1,offset))
        return {'items':[{'snapshot_id':r[0],'identity':self.manager.market.manifest(r[0])['identity']} for r in rows[:limit]],
            'next_offset':offset+limit if len(rows)>limit else None}


def requirements_for(program,input_ref,inputs=None,*,settings=None,primary_context=None):
    rows={}
    from packages.contracts.inputs import admitted_settings
    from packages.contracts.heikin_ashi import CANDLE_TYPE, transforms
    from packages.contracts.prepared_requests import resolved_requests,uses_prepared,graph,primary_target
    selected=admitted_settings(program,settings) if settings is not None else settings_for(program,inputs)
    from packages.contracts.history_storage import report
    history_resources=report(program,selected)
    from packages.contracts.primary_targets import uses_primary,PrimaryRequired,metadata
    from packages.contracts.footprint import requests as footprint_requests, requirement, PROFILE as FOOTPRINT_PROFILE
    footprint = footprint_requests(program)
    relative=bool(footprint) or uses_primary(program)
    if primary_context is not None:metadata(primary_context)
    try:
        if footprint and primary_context is None:
            raise PrimaryRequired(('symbol','timeframe'))
        from packages.contracts.corporate import requirements as action_requirements
        from packages.contracts.corporate import rate_requirements
        fx = rate_requirements(program)
        actions = action_requirements(program,selected,primary_context)
        selected_graph=graph(program,selected,primary=primary_context) if uses_prepared(program) else None
        requests=resolved_requests(program,selected,primary=primary_context)
    except PrimaryRequired as error:
        return {'schema_version':'openpine.launch-requirements.3','status':'needs_primary','needs_primary':True,
            'history_resources':history_resources,
            'required_primary_fields':list(error.fields),'input_ref':input_ref,'language_version':program.identity.language_version,
            'contexts':[],'context_graph':None,'compatibility_notes':list(program.identity.compatibility_notes),
            'target_templates':[{'call_site_id':n.call_site_id,'dependencies':{name:list(primary_target(program,n,i,shape_only=True)) for i,name in enumerate(('symbol','timeframe'))},
                                 **({'candle_type':CANDLE_TYPE} if transforms(n) else {})}
                for n in request_nodes(program) if n.overload_id.endswith('.primary.prepared')]}
    from packages.contracts.nested_requests import enclosing_intervals
    from packages.contracts.synthetic_tickers import CandleView, resolved_view
    enclosing = enclosing_intervals(requests)
    for node in requests:
        symbol,tf=(node.arguments[i].expression.value for i in (0,1))
        gaps,lookahead=request_flags(node,program.identity.language_version)
        row=rows.setdefault((symbol,tf),{'symbol':symbol,'timeframe':tf,'requests':[]})
        row['requests'].append({'call_site_id':node.call_site_id,'gaps':gaps,'lookahead':lookahead,'historical_future':lookahead=='on'})
        from packages.contracts.optional_symbols import site_options
        row['requests'][-1].update(site_options(node))
        from packages.contracts.legacy_data import kind as archive_kind
        if family := archive_kind(symbol):
            row['requests'][-1]['kind'] = family
        if node.call_site_id in enclosing:
            row['requests'][-1]['enclosing_intervals'] = sorted(enclosing[node.call_site_id])
        if node.overload_id.endswith('.dynamic'):
            row['requests'][-1]['dynamic'] = True
        view = resolved_view(node)
        if isinstance(view, CandleView):
            row['requests'][-1].update(candle_type=view.kind, synthetic_settings=asdict(view), historical_future=False)
        elif transforms(node):
            row['requests'][-1]['candle_type'] = CANDLE_TYPE
        if node.operation=='context.lower_tf':
            from packages.contracts.lower_tf import options
            ignore,count=options(node)
            row['requests'][-1].update(kind='lower_tf',ignore_invalid_timeframe=ignore,calc_bars_count=count)
    if footprint:
        symbol,tf = requirement(MarketContext.from_payload(primary_context) if isinstance(primary_context,dict) else primary_context)
        row = rows.setdefault((symbol,tf),{'symbol':symbol,'timeframe':tf,'requests':[]})
        row['requests'].append({'call_site_id':footprint[0].call_site_id,'kind':'footprint',
                                'profile':FOOTPRINT_PROFILE,'gaps':'on','lookahead':'off','historical_future':False})
    return {'schema_version':'openpine.launch-requirements.3' if relative else 'openpine.launch-requirements.2' if uses_prepared(program) else 'openpine.launch-requirements.1','input_ref':input_ref,
        'history_resources':history_resources, **({'fx_rates':fx} if fx else {}), **({'corporate_actions':actions} if actions else {}),
        'language_version':program.identity.language_version,'contexts':list(rows.values()),
        'compatibility_notes':list(program.identity.compatibility_notes),
        **({'context_graph':selected_graph} if uses_prepared(program) else {}),
        **({'status':'resolved','needs_primary':False} if relative else {})}
