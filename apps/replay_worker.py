"""One finite replay attempt. All calculation stays outside the coordinator."""

import argparse
import os
import threading
import time
from pathlib import Path

from apps.worker.__main__ import watch_parent
from packages.contracts import HISTORICAL_PROFILE_ID
from packages.contracts.contexts import MarketContext
from packages.contracts.trading import BrokerSettings
from packages.contracts.realtime import policy
from packages.contracts.realtime import PROFILE
from packages.contracts.live import event_policy
from packages.contracts.wire import atomic_json
from packages.execution.artifacts import import_program
from packages.execution.realtime import ReplayEngine
from packages.execution.session import Session
from packages.storage.database import Database
from packages.storage.objects import ObjectStore
from packages.storage.replay import ReplayRepository
from packages.storage.results import ResultSink
from packages.storage.lease import Lease


def execute(root, identifier, attempt, *, max_events=10000000, checkpoint_every=10000,session=None,cancelled=lambda:False):
    db = Database(Path(root)/'catalog.sqlite3')
    objects = ObjectStore(Path(root)/'objects')
    repository = ReplayRepository(db,objects)
    sink = None
    try:
        config = repository.config(identifier)
        objects.quota_bytes = config['object_quota_bytes']
        session = session or Session(profile_id=HISTORICAL_PROFILE_ID)
        session.memory_mb=config['memory_mb']
        from packages.storage.traces import get as trace_get,put as trace_put,Writer
        trace_config=trace_get(db,'trace:replay-config:'+identifier);trace_writer=None
        if trace_config:
            pinned=trace_config['binding'];row=repository.row(identifier)
            if (trace_config['replay_id']!=identifier or (row[0],row[3],row[4])!=(pinned['config_ref'],pinned['accepted_events'],pinned['input_chain'])):raise ValueError('Diagnostic replay differs from its frozen input prefix.')
            from packages.execution.observation import Observer
            previous=trace_get(db,'trace:replay-result:'+identifier)
            trace_writer=Writer(objects,trace_config,previous=previous,attempt_id=Path(attempt).name)
            session.observer=Observer(trace_writer,trace_config['options'])
        program = import_program(objects.get(config['artifact_ref']))
        profile=config.get('event_profile',PROFILE)
        from packages.contracts.memory import job_memory
        sink = ResultSink(objects,attempt,threads=config['threads'],memory_mb=job_memory(config['memory_mb'],1)['per_io_mb'])
        from packages.contracts.alerts import nodes as alert_nodes
        from packages.contracts.fill_alerts import configuration as fill_alert_configuration
        from packages.storage.alert_journal import AlertJournal
        fills = fill_alert_configuration(program, config.get('order_fill_alerts', False))
        alerts = AlertJournal(objects) if fills or alert_nodes(program.statements) else None
        engine = ReplayEngine(session,program,tuple(MarketContext.from_payload(c) for c in config['contexts']),config['primary_id'],sink,
            broker_settings=BrokerSettings.from_payload(config['broker_settings']) if config['broker_settings'] else None,profile=profile,settings=config.get('settings'),environments=config.get('environments'),broker_profile=config.get('broker_profile'),calculation_profile=config.get('calculation_profile'),cycle_settings=config.get('cycle_settings'),lower_tf=config.get('lower_tf'),alert_sink=alerts,order_fill_alerts=fills,
            alert_condition_profile=config.get('alert_condition_profile'),
            corporate_actions=objects.get(config['corporate_snapshot_id']) if 'corporate_snapshot_id' in config else None,
            symbol_catalog=config.get('symbol_catalog'),security_warmup=config.get('security_warmup'),
            fx_rates=objects.get(config['fx_snapshot_id']) if 'fx_snapshot_id' in config else None)
        for kind in engine.evaluation.drawing_stores():
            getattr(sink, f'enable_{kind}')()
        if config['policy']!=engine.qualification():raise ValueError('Replay execution policy differs from this installation.')
        if engine.identity != config['identity']: raise ValueError('Replay identity differs from its saved program and policy.')
        saved = repository.checkpoint(identifier)
        if saved:
            count = saved['output']['completed']
            if count or sink.observed_simulation or sink.drawing_journals():sink.restore(saved['output'],count)
            engine.restore(saved['engine'])
            if alerts is not None:
                alerts.restore(saved['alert_journal'], engine.sequence + 1)
                if (alerts.records != engine.alerts.records
                        or alerts.publication() != repository.status(identifier)['alert_journal']):
                    raise ValueError('Replay alert journal differs from its published checkpoint.')
            for kind, store in engine.evaluation.drawing_stores().items():
                getattr(sink, f'validate_{kind}')(store)
            if engine.simulation and (count or engine.broker_profile):
                expected_records=engine.simulation.broker.event_count if engine.broker_profile else saved['engine']['broker_boundary']['broker']['event_count']
                if sink.trade_sink.records!=expected_records:raise ValueError('Broker journal differs from the checkpoint prefix.')
                if engine.broker_profile and (saved['output']['observations']!=engine.simulation.observations
                        or saved['output']['simulation_completed']!=engine.simulation.ledger_bars):raise ValueError('Observed output and broker cursors differ.')
        if trace_writer:session.observer.seed_broker(engine.simulation)
        previous = engine.sequence
        stop = min(repository.row(identifier)[3], previous+1+max_events)

        def publish():
            nonlocal previous
            summary = engine.status()
            summary = sink.finish(summary)
            if alerts is not None:
                summary['alert_journal'] = alerts.publication()
            checkpoint = {'schema_version':'openpine.replay-checkpoint.1','config_ref':repository.row(identifier)[0],
                'sequence':engine.sequence,'engine':engine.checkpoint(streaming=True),'output':sink.checkpoint(engine.evaluation.count,
                    **({'simulation_completed':engine.simulation.ledger_bars,'observations':engine.simulation.observations} if engine.broker_profile and engine.simulation else {}))}
            if alerts is not None:
                checkpoint.update(schema_version='openpine.replay-checkpoint.2', alert_journal=alerts.checkpoint())
            if trace_writer:
                trace_ref=trace_writer.save(attempt_id=Path(attempt).name,completed=engine.evaluation.count,status='replay_prefix',replay_sequence=engine.sequence)
                with db.transaction():
                    repository.publish(identifier,checkpoint,summary,previous=previous)
                    trace_put(db,'trace:replay-result:'+identifier,trace_ref)
            else:repository.publish(identifier,checkpoint,summary,previous=previous)
            previous=engine.sequence

        repository.archive(identifier,Path(attempt)/'tape')
        for event in repository.events(identifier,engine.sequence+1,stop):
            if cancelled():raise InterruptedError('Replay batch cancelled; the published prefix remains resumable.')
            engine.apply(event)
            if (engine.sequence+1)%checkpoint_every == 0: publish()
        if engine.sequence+1 != stop: raise ValueError('Replay input ended before its frozen event cursor.')
        if engine.sequence > previous: publish()
        from packages.execution.memory import telemetry
        atomic_json(Path(attempt)/'resources.json',telemetry(engine.evaluation,config['memory_mb'],1))
        return repository.status(identifier)
    finally:
        if session is not None:session.observer=None
        if 'engine' in locals() and engine.simulation:engine.simulation.close()
        if sink: sink.close()
        db.close()


def main(argv=None):
    from packages.runtime.script_operations import enable_logging
    enable_logging()
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--store',type=Path,required=True)
    parser.add_argument('--id',required=True)
    parser.add_argument('--attempt',type=Path,required=True)
    parser.add_argument('--max-events',type=int,required=True)
    parser.add_argument('--checkpoint-every',type=int,required=True)
    parser.add_argument('--parent-pid',type=int,required=True)
    args=parser.parse_args(argv)
    threading.Thread(target=watch_parent,args=(args.parent_pid,),daemon=True).start()
    stopped=threading.Event()
    def heartbeat():
        while not stopped.is_set():
            atomic_json(args.attempt/'heartbeat.json',{'tick':time.monotonic(),'pid':os.getpid()})
            stopped.wait(.5)
    pulse=threading.Thread(target=heartbeat,daemon=True);pulse.start()
    started=time.monotonic();cpu=time.process_time()
    try:
        with Lease(args.attempt/'.active.lock'):
            atomic_json(args.attempt/'owner.json',{'schema_version':'openpine.replay-attempt.1','replay_id':args.id})
            execute(args.store,args.id,args.attempt,max_events=args.max_events,checkpoint_every=args.checkpoint_every)
    except Exception as error:
        import errno
        waiting=isinstance(error,OSError) and error.errno==errno.ENOSPC and getattr(error,"retryable",True)
        atomic_json(args.attempt/'error.json',{'message':str(error),**({'code':'DISK_WAIT','admission':getattr(error,'admission',{'reason':'disk','retryable':True,'retry_after_ms':1000})} if waiting else {})})
        return 2
    finally:
        stopped.set();pulse.join(timeout=2)
        try:atomic_json(args.attempt/'metrics.json',{'child_cpu_seconds':time.process_time()-cpu,'child_wall_seconds':time.monotonic()-started})
        except OSError:pass
    return 0


if __name__=='__main__': raise SystemExit(main())
