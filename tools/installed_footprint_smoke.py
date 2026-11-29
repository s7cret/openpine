"""Bind one-minute volume through Parquet, resume a worker and compare the saved IR."""

from uuid import uuid4

from packages.contracts.wire import canonical, read_json
from tools.footprint_fixtures import CASES, DIRECTORY
from tools.installed_input_smoke import wait_job
from tools.specification import ROOT


def verify(http,cli,work):
    fixture = ROOT/DIRECTORY
    case = read_json(ROOT/CASES)['cases'][0]
    primary,lower = [http('/api/snapshots',{'provider':'upload','raw':(fixture/name).read_text('utf8')})['sha256']
                     for name in ('primary.json','lower.json')]
    source = fixture/case['source']
    compiled = http('/api/compile',{'source':source.read_text('utf8'),'source_name':source.name})
    assert compiled['status'] == 'compiled', compiled
    artifact = work/'footprint.ir.json'
    artifact.write_bytes(canonical(http('/api/artifacts/'+compiled['artifact_ref'])))
    launch = http('/api/launches',{
        'schema_version':'openpine.launch-request.1','request_id':uuid4().hex,'input_ref':compiled['input_ref'],
        'primary':{'kind':'snapshot','snapshot_id':primary},'contexts':[{'kind':'snapshot','snapshot_id':lower}],
        'inputs':{},'timeout_seconds':120,'gap_policy':'allow_with_metadata',
        'checkpoint_interval_bars':1,'pause_after_bars':1,
    })
    assert launch['status'] == 'ready', launch
    plan = launch['prepared']['plan']
    assert plan['snapshot_id'] == primary and [item['snapshot_id'] for item in plan['contexts']] == [lower]
    route = '/api/jobs/'+http(f"/api/launches/{launch['launch_id']}/start",{})['job_id']
    wait_job(http,route,'paused')
    assert http(route+'/plan') == plan
    http(route+'/resume',{})
    assert wait_job(http,route,'succeeded')['resumed_from_bar'] == 1
    actual = http(route+'/result')['result']
    expected = [(item['title'],item['values']) for item in case['expected']['outputs']]
    assert [(item['title'],item['values']) for item in actual['outputs']] == expected
    direct = cli('job','--artifact',artifact,'--bars',fixture/'primary.json',
                 '--contexts',fixture/case['context_inputs'],'--state-dir',work/'footprint-cli')
    assert direct['response']['result'] == actual
    return {'footprint_pinned_parquet_and_worker_resume':True}
