"""Installed signal profile through saved IR, CLI/HTTP, workers and research."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from tools.specification import ROOT
from tools.signal_fixtures import oracle
from packages.contracts.wire import digest
from tools.acceptance_http import request_json


def verify_vwma_resume(cli,work):
    from tools.conformance import observation_matches
    from tools.ta_window_fixtures import CASES, DIRECTORY

    directory = ROOT/DIRECTORY
    cases = json.loads((ROOT/CASES).read_bytes())['cases']
    for case in (row for row in cases if row['case_id'].endswith('-vwma-formula')):
        source = directory/case['source']
        artifact = work/(source.stem+'.ir.json')
        state = work/('job-'+source.stem)
        cli('compile','--profile','historical','--source',source,'--output',artifact)
        first = cli('job','--artifact',artifact,'--bars',directory/case['bars'],
                    '--state-dir',state,'--pause-after',2)
        job = first['job']
        assert job['status']=='paused' and job['completed']==2,job
        resumed = cli('job','--resume',job['job_id'],'--state-dir',state)
        assert resumed['job']['status']=='succeeded',resumed['job']
        result = resumed['response']['result']
        actual = [dict(title=row['title'],type=row['value_type']['base'],values=row['values'])
                  for row in result['outputs']]
        assert observation_matches({'values':actual},{'values':case['expected']['outputs']},
                                   case['numeric_tolerance']),case['case_id']
    return {'ta_vwma_worker_resume':True}


def _verify_resume_and_replay(http, cli, work, path, bars, expected, wanted):
    from dataclasses import asdict
    from packages.contracts.contexts import MarketContext
    from tools.installed_lines_smoke import market_events

    artifact = work / (path.stem + '.ir.json')
    store = work / ('job-' + path.stem)
    cli('compile', '--profile', 'historical', '--source', path, '--output', artifact)
    first = cli('job', '--artifact', artifact, '--bars', bars, '--state-dir', store, '--pause-after', 2)
    assert first['job']['status'] == 'paused' and first['job']['completed'] == 2
    resumed = cli('job', '--resume', first['job']['job_id'], '--state-dir', store)
    assert resumed['job']['status'] == 'succeeded' and resumed['job']['resumed_from_bar'] == 2
    outputs = resumed['response']['result']['outputs']
    assert [dict(title=o['title'], type=o['value_type']['base'], values=o['values'])
            for o in outputs] == expected, path.name

    if wanted is None:
        return
    compiled = http('/api/compile', {'source': path.read_text('utf8'), 'source_name': path.name})
    context = MarketContext('primary', 'TEST:MIXED', '1', 'recorded.1')
    replay = http('/api/replays', {'input_ref': compiled['input_ref'], 'contexts': [asdict(context)],
        'primary_id': context.context_id, 'broker_settings': None, 'timeout_seconds': 120})
    route = '/api/replays/' + replay['replay_id']
    http(route + '/events', {'events': market_events(bars, context)})
    prefix = http(route + '/advance', {'max_events': 5, 'checkpoint_every': 1})
    preview = prefix['preview']['outputs']
    assert {o['title']: o['value'] for o in preview} == wanted, prefix
    final = http(route + '/advance', {'max_events': 3, 'checkpoint_every': 1})
    assert final['preview'] is None and final['confirmed_bars'] == 4
    rows = http(route + '/chart?start=0&limit=4')['rows']
    sites = {o['title']: o['output_id'] for o in preview}
    assert len(rows) == 4 * len(expected)
    assert {(i, t, site): value for i, t, site, value in rows} == {
        (i, i * 60000, sites[o['title']]): value for o in expected for i, value in enumerate(o['values'])}


def verify_trading_batch(http, cli, work):
    """Check a pending exit across restart and discard unconfirmed collection changes."""
    bars = ROOT / 'conformance/ta-windows/mixed-bars.json'
    for version in (5, 6):
        path = work / f'v{version}-trading.pine'
        common = '''lots = input.int(2, "Lots")
var grid = matrix.new<float>(1,2,0.)
var state = map.new<string,float>()
grid.set(0,0,grid.get(0,1))
grid.set(0,1,close)
state.put("total",array.sum(grid.row(0)))
text = str.tostring(grid,"0.0")
plot(str.length(text)>0 ? state.get("total") : na, title="total", color=color.rgb(20,40,60))
plot(grid.get(0,0), title="previous")
'''
        path.write_text(f"""//@version={version}
strategy("Trading worker",default_qty_type=strategy.fixed,initial_capital=1000,margin_long=50,max_bars_back=32)
{common}
strategy.risk.max_position_size(lots+timeframe.multiplier-1)
sym = ticker.new("TEST","A",session.regular,adjustment.splits)
key = close < 5 and ticker.standard(sym)=="TEST:A" ? "L" : "later"
if bar_index == 0
    strategy.entry(key,strategy.long,qty=lots+5,alert_message=str.format("Fill {{0}}",close))
if bar_index == 1
    strategy.close(key,alert_message=str.tostring(close[1]))
plot(strategy.position_size,title="size")
plot(strategy.closedtrades.profit(0),title="profit")
""", encoding='utf8')
        expected = [dict(title='total', type='float', values=[2., 6., 10., 14.]),
                    dict(title='previous', type='float', values=[0., 2., 4., 6.])]
        # Entry at 4 and exit at 4.5 on the following opens, two units.
        positions = [dict(title='size', type='float', values=[0., 2., 0., 0.]),
                     dict(title='profit', type='float', values=[None, None, 1., 1.])]
        _verify_resume_and_replay(http, cli, work, path, bars, expected + positions, None)
        # Reuse the program with a different cap, including a pending close at pause.
        from tools.installed_input_smoke import wait_job
        compiled = http('/api/compile', {'source':path.read_text('utf8'),'source_name':path.name})
        snapshot = http('/api/snapshots', {'provider':'upload','raw':bars.read_text('utf8')})['sha256']
        launch = http('/api/launches', {'schema_version':'openpine.launch-request.1',
            'request_id':uuid.uuid4().hex,'input_ref':compiled['input_ref'],
            'primary':{'kind':'snapshot','snapshot_id':snapshot},'contexts':[],
            'inputs':{'lots':3},'timeout_seconds':120,'gap_policy':'fail',
            'checkpoint_interval_bars':1,'pause_after_bars':2})
        assert launch['status']=='ready', launch
        route = '/api/jobs/'+http(f"/api/launches/{launch['launch_id']}/start", {})['job_id']
        wait_job(http, route, 'paused')
        http(route+'/resume', {})
        assert wait_job(http,route,'succeeded')['resumed_from_bar']==2
        actual = http(route+'/result')['result']
        assert actual['simulation']['policy']['limits']['max_position_size']['value']=='3'
        assert [o['values'] for o in actual['outputs']] == [
            *(o['values'] for o in expected), [0.,3.,0.,0.], [None,None,1.5,1.5]]
        indicator = work / f'v{version}-trading-preview.pine'
        indicator.write_text(f'//@version={version}\nindicator("Trading preview")\n' + common, encoding='utf8')
        _verify_resume_and_replay(http, cli, work, indicator, bars, expected, {'total': 8.5, 'previous': 4.})
    return {'trading_batch_resume_and_rollback': True, 'depth_limit_and_text': True, 'margin_and_ticker': True, 'strategy_history': True, 'history_close': True}


def verify_environment_batch(http, cli, work):
    bars = ROOT / 'conformance/ta-windows/mixed-bars.json'
    for version in (5, 6):
        path = work / f'v{version}-environment.pine'
        path.write_text(f"""//@version={version}
indicator("Environment replay")
delta = input.int(2, "Delta")
clock = minute(time, "UTC")
value = str.tonumber(str.tostring(close + delta))
plot(value, title="adjusted", color=color.rgb(20,40,60))
plot(clock, title="minute")
""", encoding='utf8')
        expected = [dict(title='adjusted', type='float', values=[4., 6., 8., 10.]),
                    dict(title='minute', type='int', values=[0, 1, 2, 3])]
        _verify_resume_and_replay(http, cli, work, path, bars, expected, {'minute': 2, 'adjusted': 6.5})
    return {'environment_batch_resume_and_rollback': True}


def verify_numeric_pipeline(http, cli, work):
    """Resume saved IR across v1–v6 and roll back the third bar before confirming it."""
    from tools.ta_window_fixtures import CASES, DIRECTORY

    cases = json.loads((ROOT / CASES).read_bytes())['cases']
    mixed = [case for case in cases if case['case_id'].endswith('-numeric-pipeline')]
    assert [case['language_version'] for case in mixed] == list(range(1, 7))
    for case in mixed:
        version = case['language_version']
        directory = ROOT / DIRECTORY
        path, bars = directory / case['source'], directory / case['bars']
        wanted = {'sum': 8.5, 'up': 0, 'total': 11.5}
        if version >= 4:
            wanted.update(mean=4.25, index=0)
        _verify_resume_and_replay(http, cli, work, path, bars, case['expected']['outputs'],
                                  wanted if version in (1, 4, 6) else None)
    return {'numeric_pipeline_resume_and_rollback': True}


def verify(http,cli,work):
    example=ROOT/'examples/signals';jobs=[];base=None
    snapshots=[http('/api/snapshots',{'provider':'upload','raw':(example/n).read_text(encoding='utf-8')})['sha256'] for n in ('input.json','higher.json')]
    closes=[b['close'] for b in json.loads((example/'bars.json').read_text())['bars']]
    def finish(path,expected='succeeded'):
        deadline=time.monotonic()+180
        while time.monotonic()<deadline:
            r=http(path)
            if r['status']==expected:return r
            if r['status'] in ('failed','cancelled','timed_out','succeeded','paused','completed_with_errors','holdout_failed','no_eligible_candidate'):raise AssertionError(r)
            time.sleep(.1)
        raise TimeoutError(r)
    for v in range(1,7):
        print(f'Installed signals: v{v}, contexts and resume',file=sys.stderr,flush=True)
        path=example/f'event-trend-v{v}.pine';compiled=http('/api/compile',{'source':path.read_text(encoding='utf-8'),'source_name':path.as_posix()})
        ready=http('/api/launches',{'schema_version':'openpine.launch-request.1','request_id':uuid.uuid4().hex,'input_ref':compiled['input_ref'],
            'primary':{'kind':'snapshot','snapshot_id':snapshots[0]},'contexts':[{'kind':'snapshot','snapshot_id':snapshots[1]}],'inputs':{'length':4},'timeout_seconds':120,'gap_policy':'fail','checkpoint_interval_bars':17,'pause_after_bars':17})
        if ready['status']!='ready':raise AssertionError(ready)
        job=http('/api/launches/'+ready['launch_id']+'/start',{})['job_id'];jobs.append(job)
        finish('/api/jobs/'+job,'paused');http('/api/jobs/'+job+'/resume',{});state=finish('/api/jobs/'+job);result=http('/api/jobs/'+job+'/result')['result']
        if state['resumed_from_bar']!=17 or result['outputs'][0]['values']!=oracle('wma',closes,length=4) or result['outputs'][1]['values']!=oracle('vwma',closes,[100.]*360,length=4,version=v):raise AssertionError('Signal weighted oracle differs.')
        if result['contexts'][0]['dataset']['count']!=90 or result['simulation']['statistics']['trades']<1:raise AssertionError('Requested event/strategy result differs.')
        artifact=work/f'signal-ir-{v}.json';override=work/f'signal-inputs-{v}.json';override.write_text('{"length":4}',encoding='utf-8')
        cli('compile','--source',path,'--profile','historical','--output',artifact)
        if json.loads(artifact.read_text())['ir']['schema_version']!='openpine.typed-ir.10':raise AssertionError('Mixed environment/signal IR differs.')
        direct=cli('job','--artifact',artifact,'--bars',example/'input.json','--contexts',example/'contexts.json','--inputs',override,'--state-dir',work/f'signal-cli-{v}')
        if direct['response']['result']!=result:raise AssertionError('Saved signal CLI/HTTP differs.')
        if http(f'/api/jobs/{job}/chart?start=19&limit=7')['outputs'][0]['values']!=result['outputs'][0]['values'][19:26]:raise AssertionError('Signal chart range differs.')
        saved=http('/api/jobs/'+job+'/configuration')
        if saved['plan']['settings']['values']['input:length']!=4 or saved['request']['settings']!=saved['plan']['settings']:raise AssertionError('Frozen signal input differs.')
        if v==6:base=ready['base']
    for route,name,key in (('experiments','experiment','experiment_id'),('searches','search','search_id'),('walkforwards','walkforward','walkforward_id')):
        print('Installed signals: '+route,file=sys.stderr,flush=True)
        made=http('/api/'+route,{**json.loads((example/(name+'.json')).read_text()),**base});path='/api/'+route+'/'+made[key];finish(path);report=http(path+'/report')
        if report['sha256']!=digest(report['report']) or not report['report']['variants']:raise AssertionError('Signal research report differs.')
    phases=ROOT/'examples/environment';contexts=json.loads((phases/'replay-contexts.json').read_text());events=[json.loads(line) for line in (phases/'events.ndjson').read_text().splitlines()]
    for v in (1,6):
        path=example/f'phase-v{v}.pine';compiled=http('/api/compile',{'source':path.read_text(),'source_name':path.as_posix()})
        key=http('/api/replays',{'input_ref':compiled['input_ref'],**contexts,'broker_settings':None,'timeout_seconds':120})['replay_id']
        http(f'/api/replays/{key}/events',{'events':events});http(f'/api/replays/{key}/advance',{'max_events':3,'checkpoint_every':1})
        if [r['value'] for r in http(f'/api/replays/{key}')['preview']['outputs']]!=[2.,10.,10.,0,0]:raise AssertionError('Signal preview leaked state.')
        http(f'/api/replays/{key}/advance',{'max_events':100,'checkpoint_every':1});expected=http(f'/api/replays/{key}/chart')['rows']
        state=work/f'signal-replay-{v}';made=cli('replay','create','--source',path,'--contexts',phases/'replay-contexts.json','--state-dir',state,'--timeout','120')['replay_id']
        cli('replay','append','--id',made,'--events',phases/'events.ndjson','--state-dir',state);cli('replay','advance','--id',made,'--max-events','3','--checkpoint-every','1','--state-dir',state);cli('replay','advance','--id',made,'--state-dir',state)
        if cli('replay','chart','--id',made,'--state-dir',state)['rows']!=expected:raise AssertionError('Signal recorded CLI/HTTP differs.')
    return {'signal_cli_http_versions':list(range(1,7)),'signal_saved_ir':True,'signal_prepared_jobs':jobs,'signal_context_predicates':True,'signal_joint_resume':True,'signal_bounded_chart':True,'signal_frozen_settings':True,'signal_experiment':True,'signal_search_holdout':True,'signal_walkforward':True,'signal_replay_cli_http_versions':[1,6],**verify_vwma_resume(cli,work),**verify_numeric_pipeline(http,cli,work),**verify_environment_batch(http,cli,work),**verify_trading_batch(http,cli,work)}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--expected-root',type=Path);args=p.parse_args()
    if sys.version_info[:3]!=(3,14,8) or args.expected_root and args.expected_root.resolve()!=ROOT:raise AssertionError('Use installed Python 3.14.8.')
    from apps.ui.server import Server
    bootstrap="import runpy,sys;sys.path.insert(0,sys.argv.pop(1));runpy.run_module('apps.openpine',run_name='__main__')"
    with tempfile.TemporaryDirectory(prefix='openpine-signals-') as directory:
        work=Path(directory)
        def cli(*args):
            r=subprocess.run([sys.executable,'-X','utf8','-c',bootstrap,str(ROOT),*map(str,args)],cwd=work,capture_output=True,text=True,encoding='utf-8',timeout=180)
            if r.returncode:raise AssertionError(r.stdout[-2000:]+' '+r.stderr[-2000:])
            return json.loads(r.stdout) if r.stdout.strip() else None
        server=Server(('127.0.0.1',0),work/'http');thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();url=f'http://127.0.0.1:{server.server_port}';token=''
        def http(path,payload=None):return request_json(url,token,path,payload)
        try:token=http('/api/config')['token'];result=verify(http,cli,work)
        finally:server.shutdown();thread.join(timeout=10);server.server_close()
    print(json.dumps({'status':'passed',**result},sort_keys=True))


if __name__=='__main__':main()
