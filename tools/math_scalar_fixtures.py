"""Generate Pine probes from the reference and handwritten arithmetic oracles."""

import argparse
from pathlib import Path

from packages.contracts.wire import canonical, read_json
from tools.math_scalar_contracts import projection, source_forms
from tools.specification import ROOT


DIRECTORY = 'conformance/math-scalars'
CASES = DIRECTORY + '/cases.json'
TITLE = 'Scalar math contracts'
ARGUMENTS = {
    'const int':'1', 'const float':'0.5', 'input int':'from_input_int',
    'input float':'from_input_float', 'simple int':'timeframe.multiplier',
    'simple float':'syminfo.mintick', 'series int':'int(open)', 'series float':'close',
}
SETUP = 'from_input_int = input.int(1)\nfrom_input_float = input.float(0.5)\n'

# Exact arithmetic and decimal approximations independently chosen at x=1 and x=1/2.
UNARY = {
    'abs':(1,0.5), 'ceil':(1,1), 'floor':(1,0), 'round':(1,1), 'sign':(1.,1.),
    'exp':(2.718281828459045,1.648721270700128), 'log':(0.,-0.6931471805599453),
    'log10':(0.,-0.3010299956639812), 'sqrt':(1.,0.7071067811865476),
    'acos':(0.,1.0471975511965977), 'asin':(1.5707963267948966,0.5235987755982989),
    'atan':(0.7853981633974483,0.4636476090008061), 'sin':(0.8414709848078965,0.479425538604203),
    'cos':(0.5403023058681397,0.8775825618903727), 'tan':(1.557407724654902,0.5463024898437905),
    'todegrees':(57.29577951308232,28.64788975654116), 'toradians':(0.017453292519943295,0.008726646259971648),
}
BOUNDARIES = (
    ('math.round(-2.5)',-2,'int'), ('math.round(2.5)',3,'int'),
    ('math.round(-1.25,1)',-1.2,'float'), ('math.round(125,-1)',130.,'float'),
    ('math.round(9007199254740993)',9007199254740993,'int'),
    ('math.round(1.25,9223372036854775807)',1.25,'float'),
    ('math.round(1.25,-9223372036854775807-1)',0.,'float'),
    ('math.round(5e-324,323)',1e-323,'float'),
    ('math.abs(-9223372036854775807)',9223372036854775807,'int'),
    ('math.abs(float(na))',None,'float'), ('math.round(float(na),2)',None,'float'),
    ('math.sqrt(-1)',None,'float'), ('math.log(0)',None,'float'), ('math.log10(-1)',None,'float'),
    ('math.pow(-2,3)',-8.,'float'), ('math.pow(-2,0.5)',None,'float'),
    ('math.pow(0,-1)',None,'float'), ('math.pow(0,0)',1.,'float'),
    ('math.asin(2)',None,'float'), ('math.acos(-2)',None,'float'),
)


def pine(version,body,setup=''):
    return f'//@version={version}\nindicator("{TITLE}")\n'+setup+body


def call_text(name,parameters,vector,*,named):
    arguments = [ARGUMENTS[typ] for typ in vector]
    if named:
        arguments = [f'{p}={arg}' for p,arg in reversed(tuple(zip(parameters,arguments,strict=True)))]
    return f'{name}('+','.join(arguments)+')'


def oracle(name,vector):
    base = vector[0].split()[1]
    name = name.removeprefix('math.')
    if name == 'pow':
        return 1. if base=='int' else (0.5 if vector[1].endswith(' int') else 0.7071067811865476)
    if name == 'round' and len(vector)==2:
        return 1. if base=='int' else 0.5
    return UNARY[name][base=='float']


def fixture_files():
    files,cases = {},[]

    def write(name,value):
        files[f'{DIRECTORY}/{name}'] = value.encode('utf-8') if type(value) is str else canonical(value)+b'\n'
        return name

    chart = write('chart.json',{'schema_version':'openpine.market-input.1','data':{
        'schema_version':'openpine.historical-bars.2','context_id':'math-chart','symbol':'TEST:MATH',
        'timeframe':'1','bars':[dict(time=i*60_000,open=1,high=1,low=.5,close=.5,volume=5) for i in range(3)]},
        'environment':{'schema_version':'openpine.instrument-environment.1','instrument':{
            'mintick':'0.5','pointvalue':'1','currency':'USD','basecurrency':'MATH','type':'custom'}}})

    def execution(version,key,source,outputs,qualifiers,tolerance=None):
        cases.append(dict(case_id=f'v{version}-{key}',language_version=version,
            source=write(f'v{version}-{key}.pine',source),market_input=chart,
            expected=dict(status='executed',title=TITLE,shorttitle='',overlay=False,observation_count=3,
                          qualifiers=qualifiers,outputs=outputs),
            **({'numeric_tolerance':tolerance} if tolerance else {})))

    lock = read_json(ROOT/'spec/lock.json')
    for version in (5,6):
        entries = read_json(ROOT/lock['snapshot']/f'reference/v{version}.json')['entries']
        witnesses = {}
        for (name,parameters),rows in source_forms(entries).items():
            for vector,row,result in projection(rows):
                if row is not None:
                    witnesses.setdefault(row['entry_id'],(name,parameters,vector,result))
        for group,start in enumerate(range(0,len(witnesses),32),1):
            plots,outputs,qualifiers = [],[],[]
            for entry_id,(name,parameters,vector,result) in sorted(witnesses.items())[start:start+32]:
                label = name+'/'+entry_id.rsplit(':',1)[-1]
                plots.append(f'plot({call_text(name,parameters,vector,named=True)},"{label}")\n')
                outputs.append(dict(title=label,type=result.base,values=[oracle(name,vector)]*3))
                qualifiers.append(result.qualifier)
            execution(version,f'overloads-{group}',pine(version,''.join(plots),SETUP),outputs,qualifiers,
                      {'absolute':1e-14,'relative':1e-14})
        plots = ''.join(f'plot({expr},"{i}")\n' for i,(expr,_,_) in enumerate(BOUNDARIES))
        outputs = [dict(title=str(i),type=typ,values=[value]*3) for i,(_,value,typ) in enumerate(BOUNDARIES)]
        execution(version,'boundaries',pine(version,plots),outputs,['const']*len(outputs))
        for key,expr,code,category in (
            ('abs-overflow','math.abs(-9223372036854775807-1)','NUMERIC_RANGE','RUNTIME_ERROR'),
            ('round-overflow','math.round(1e100)','NUMERIC_RANGE','RUNTIME_ERROR'),
            ('round-type','math.round(1.25,1.0)','NO_MATCHING_OVERLOAD','LANGUAGE_INVALID'),
        ):
            cases.append(dict(case_id=f'v{version}-{key}',language_version=version,market_input=chart,
                source=write(f'v{version}-{key}.pine',pine(version,f'plot({expr})\n')),
                expected=dict(status='rejected',category=category,code=code)))
    write('cases.json',dict(schema_version='openpine.conformance.cases.1',
        implementation_profile_id='openpine.historical-bars.1',rule_refs=[],assertion_refs=[],
        oracle={'kind':'independent_manual_expectations','external_pine_execution':False,
                'basis':'Pinned argument and result types with independent arithmetic values, input boundary and finite number expectations.'},
        cases=cases))
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    check = parser.parse_args().check
    for name,content in fixture_files().items():
        path = ROOT/Path(name)
        if check:
            assert path.read_bytes() == content,name
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(content)
    print('Scalar math conformance fixtures verified.')


if __name__ == '__main__':
    main()
