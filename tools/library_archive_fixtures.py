"""Build manually specified library and archive conformance cases."""

import argparse
from dataclasses import asdict
from hashlib import sha256

from packages.contracts.calendar import UTC_DAY_MS
from packages.contracts.contexts import MarketContext
from packages.contracts.legacy_data import (
    QUANDL_PROVIDER, QUANDL_SCHEMA, SEED_PROVIDER, SEED_SCHEMA, quandl_symbol, seed_symbol,
)
from packages.contracts.libraries import BUNDLE_SCHEMA
from packages.contracts.wire import canonical
from tools.specification import ROOT


DIRECTORY = 'conformance/library-archives'
CASES = DIRECTORY + '/cases.json'
TITLE = 'Frozen dependency and archive'


def library_sources(version):
    counter = f'''//@version={version}
library("Counter")
import demo/Tools/2 as tools
private(float x) => tools.magnitude(x)
export add(float x) =>
    var float sum = 0
    sum := sum + private(x)
    sum
'''
    tools = f'''//@version={version}
library("Tools")
export magnitude(float x) => math.abs(x)
'''
    return bundle([('demo/Counter/1',counter),('demo/Tools/2',tools)])


def bundle(sources):
    return {'schema_version':BUNDLE_SCHEMA,'libraries':[
        {'path':name,'source':text,'sha256':sha256(text.encode('utf-8')).hexdigest()} for name,text in sources]}


def fixture_files():
    files = {}
    cases = []

    def write(name,value):
        files[f'{DIRECTORY}/{name}'] = value.encode('utf-8') if type(value) is str else canonical(value)+b'\n'
        return name

    seed = seed_symbol('seed_demo','FEED')
    table = quandl_symbol('ARCHIVE/TEST',1)
    primary = MarketContext('archive-chart','TEST:ARCHIVE','D','uploaded-file.1')
    write('chart.json',{'schema_version':'openpine.historical-bars.2','context_id':primary.context_id,
        'symbol':primary.symbol,'timeframe':'D','bars':[
        dict(time=i*UTC_DAY_MS,open=i+1,high=i+1,low=i+1,close=i+1,volume=10) for i in range(5)]})
    write('seed.json',{'schema_version':SEED_SCHEMA,'source':'seed_demo','symbol':'FEED','revision':'a'*40,
        'rows':[dict(time=i*UTC_DAY_MS,open=i+1,high=10*(i+1),low=i,close=10*(i+1),volume=20*(i+1))
                for i in (0,2,4)]})
    write('quandl.json',{'schema_version':QUANDL_SCHEMA,'ticker':'ARCHIVE/TEST','index':1,
        'columns':['Unused','Value'],'rows':[
        dict(available_at_ms=(i+1)*UTC_DAY_MS,values=[999,value]) for i,value in ((0,100),(2,None),(4,-5))]})

    def context_file(name,rows):
        return write(name,{'schema_version':'openpine.context-inputs.1','primary_context':asdict(primary),
            'contexts':[{'context':asdict(MarketContext(symbol,symbol,'D',provider)),'bars':filename}
                        for symbol,provider,filename in rows]})

    combined = context_file('contexts.json',[(seed,SEED_PROVIDER,'seed.json'),(table,QUANDL_PROVIDER,'quandl.json')])
    quandl_only = context_file('quandl-contexts.json',[(table,QUANDL_PROVIDER,'quandl.json')])

    def expected(outputs):
        return dict(status='executed',title=TITLE,shorttitle='',overlay=False,observation_count=5,
                    qualifiers=['series']*len(outputs),
                    outputs=[dict(title=key,type='float',values=values) for key,values in outputs])

    for version in (4,5,6):
        head = 'study' if version == 4 else 'indicator'
        source = f'//@version={version}\n{head}("{TITLE}")\n'
        if version >= 5:
            source += '''import demo/Counter/1 as ctr
plot(ctr.add(close),"Counter")
plot(ctr.add(close*10),"Other counter")
[c,v] = request.seed("seed_demo","FEED",[close,open+volume],calc_bars_count=2)
plot(c,"Seed")
plot(v,"Seed open and volume")
'''
        gaps = 'true' if version == 4 else 'barmerge.gaps_on'
        name = 'quandl' if version == 4 else 'request.quandl'
        source += f'plot({name}("ARCHIVE/TEST",index=1),"Quandl carry")\n'
        source += f'plot({name}("ARCHIVE/TEST",gaps={gaps},index=1),"Quandl events")\n'
        outputs = [] if version == 4 else [
            ('Counter',[1.,3.,6.,10.,15.]),('Other counter',[10.,30.,60.,100.,150.]),
            ('Seed',[None,None,30.,None,50.]),('Seed open and volume',[None,None,63.,None,105.]),
        ]
        outputs += [('Quandl carry',[100.,100.,None,None,-5.]),('Quandl events',[100.,None,None,None,-5.])]
        cases.append(dict(case_id=f'v{version}-historical-archive',source=write(f'archive-v{version}.pine',source),
            language_version=version,market_input='chart.json',context_market_inputs=True,
            context_inputs=quandl_only if version == 4 else combined,expected=expected(outputs),
            **({'libraries':write(f'libraries-v{version}.json',library_sources(version))} if version >= 5 else {})))

    for variant,expression,code in (
        ('private','ctr.private(close)','LIBRARY_PRIVATE'),
        ('wrong-column','request.quandl("ARCHIVE/TEST",index=64)','LEGACY_DATA_ARGUMENT'),
        ('seed-count','request.seed("seed_demo","FEED",close,calc_bars_count=0)','REQUEST_COUNT'),
    ):
        source = f'//@version=6\nindicator("{TITLE}")\nimport demo/Counter/1 as ctr\nplot({expression})\n'
        cases.append(dict(case_id=f'v6-{variant}',language_version=6,libraries='libraries-v6.json',
            source=write(variant+'.pine',source),market_input='chart.json',
            expected=dict(status='rejected',code=code,category='PROFILE_UNCOVERED')))
    write('cases.json',dict(schema_version='openpine.conformance.cases.1',
        implementation_profile_id='openpine.historical-bars.1',rule_refs=[],assertion_refs=[],
        oracle={'kind':'independent_manual_expectations','external_pine_execution':False,
                'basis':'Cumulative sums at two independent call sites, confirmed daily gaps, last two Seed rows, and explicit historical table releases.'},
        cases=cases))
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    check = parser.parse_args().check
    for name,content in fixture_files().items():
        path = ROOT/name
        if check:
            assert path.read_bytes() == content, name
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(content)
    print('Pinned library and archive fixtures verified.')


if __name__ == '__main__':
    main()
