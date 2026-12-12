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
    actual = _resume(http, cli, work, case, primary, lower, source)
    expected = [(item['title'],item['values']) for item in case['expected']['outputs']]
    assert [(item['title'],item['values']) for item in actual['outputs']] == expected

    strategy = work/'flow.pine'
    strategy.write_text("""//@version=6
strategy("Order flow", default_qty_type=strategy.fixed, initial_capital=1000)
gate = input.bool(true, display=display.none)
lots = input.int(2, "Lots", active=gate, confirm=true, display=display.data_window)
fp = request.footprint(2)
var book = map.new<string,float>()
var grid = matrix.new<float>(1,2,0.)
delta = na(fp) ? 0. : fp.delta()
grid.set(0,0,grid.get(0,1))
grid.set(0,1,delta)
book.put("flow",array.sum(grid.row(0)))
if gate and book.get("flow") > 0
    strategy.entry("flow",strategy.long,qty=lots)
if strategy.position_size > 0 and book.get("flow") < 0
    strategy.close("flow")
plot(book.get("flow"),title="flow",editable=false)
plot(strategy.position_size,title="size")
plot(strategy.closedtrades.profit(0),title="profit")
""", encoding='utf8')
    result = _resume(http, cli, work, case, primary, lower, strategy)
    assert [(o['title'],o['values']) for o in result['outputs']] == [
        ('flow',[5.,-4.,-9.,0.]), ('size',[0.,2.,0.,0.]), ('profit',[None,None,-2.,-2.])]
    assert result['outputs'][0]['editable'] is False
    assert result['input_display'] == [dict(input_id='input:lots', title='Lots',
                                            display=['data_window'], input_text='2')]
    return {'footprint_pinned_parquet_and_worker_resume':True, 'trading_footprint_strategy':True}


def _resume(http, cli, work, case, primary, lower, source):
    fixture = ROOT/DIRECTORY
    compiled = http('/api/compile',{'source':source.read_text('utf8'),'source_name':source.name})
    assert compiled['status'] == 'compiled', compiled
    artifact = work/(source.stem+'.ir.json')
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
    direct = cli('job','--artifact',artifact,'--bars',fixture/'primary.json',
                 '--contexts',fixture/case['context_inputs'],'--state-dir',work/(source.stem+'-cli'))
    assert direct['response']['result'] == actual
    return actual
