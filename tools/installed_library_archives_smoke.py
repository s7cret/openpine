"""Resume a wheel worker using a linked IR and two frozen archive snapshots."""

from uuid import uuid4

from packages.contracts.wire import read_json
from tools.installed_input_smoke import wait_job
from tools.library_archive_fixtures import CASES, DIRECTORY
from tools.specification import ROOT


def verify(http,cli,work):
    directory = ROOT/DIRECTORY
    case = next(row for row in read_json(ROOT/CASES)['cases'] if row['case_id']=='v6-historical-archive')
    source = directory/case['source']
    libraries = directory/case['libraries']
    compiled = http('/api/compile',{'source':source.read_text('utf-8'),
        'source_name':source.name,'libraries':read_json(libraries)})
    assert compiled['status'] == 'compiled', compiled
    artifact = work/'library-archives.ir.json'
    cli('compile','--source',source,'--libraries',libraries,'--output',artifact)
    saved = read_json(artifact)
    assert saved['status']=='compiled' and saved['identity']['libraries']==compiled['identity']['libraries'], saved
    snapshots = [http('/api/snapshots',{'provider':'upload','payload':read_json(directory/name)})['sha256']
                 for name in ('chart.json','seed.json','quandl.json')]
    launch = http('/api/launches',{'schema_version':'openpine.launch-request.1','request_id':uuid4().hex,
        'input_ref':compiled['input_ref'],'primary':{'kind':'snapshot','snapshot_id':snapshots[0]},
        'contexts':[{'kind':'snapshot','snapshot_id':value} for value in snapshots[1:]],'inputs':{},
        'timeout_seconds':120,'gap_policy':'allow_with_metadata','checkpoint_interval_bars':1,'pause_after_bars':2})
    assert launch['status']=='ready',launch
    plan = launch['prepared']['plan']
    assert {row['snapshot_id'] for row in plan['contexts']}==set(snapshots[1:]),plan
    route = '/api/jobs/'+http(f"/api/launches/{launch['launch_id']}/start",{})['job_id']
    wait_job(http,route,'paused')
    http(route+'/resume',{})
    assert wait_job(http,route,'succeeded')['resumed_from_bar']==2
    actual = http(route+'/result')['result']
    local = cli('job','--artifact',artifact,'--bars',directory/'chart.json',
                '--contexts',directory/case['context_inputs'],'--state-dir',work/'library-archives-cli')
    expected = [(row['title'],row['values']) for row in case['expected']['outputs']]
    for result in (actual,local['response']['result']):
        assert [(row['title'],row['values']) for row in result['outputs']]==expected,result
    return {'pinned_library_and_archive_worker_resume':True}
