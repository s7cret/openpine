"""Generate typed string probes and independent manual value expectations."""

import argparse
import json

from packages.contracts.wire import canonical, read_json
from tools.specification import ROOT
from tools.string_scalar_contracts import projection, source_forms


DIRECTORY = 'conformance/string-scalars'
CASES = DIRECTORY+'/cases.json'
TITLE = 'Scalar string contracts'
SETUP = ('from_input_string = input.string("12")\nfrom_input_int = input.int(1)\n'
         'from_simple_string = timeframe.multiplier == 1 ? "12" : "13"\n'
         'from_series_string = close > 0 ? "12" : "13"\n'
         'from_series_int = close > 0 ? 1 : 2\n')
ARGUMENTS = {'const string':'"12"', 'const int':'1', 'input string':'from_input_string',
    'input int':'from_input_int', 'simple string':'from_simple_string', 'simple int':'timeframe.multiplier',
    'series string':'from_series_string', 'series int':'from_series_int'}
LONG = ('var string stored = str.repeat("😀",40960)\n'
        'plot(str.length(stored),"length")\n'
        'plot(str.substring(stored,40959) == "😀" ? 1 : 0,"last")\n'
        'plot(str.pos(stored,"😀😀😀"),"position")\n')


def q(text):
    return json.dumps(text,ensure_ascii=False)


def pine(version,body,setup=''):
    return f'//@version={version}\nindicator("{TITLE}")\n'+setup+body


def call_text(name,params,vector,*,named):
    args = [ARGUMENTS[t] for t in vector]
    if named:
        args = [f'{name}={expr}' for name,expr in reversed(tuple(zip(params,args,strict=True)))]
    return f'{name}('+','.join(args)+')'


def numeric_observation(expression,value):
    if type(value) is str:
        return f'{expression}=={q(value)} ? 1 : 0',1,'int'
    if type(value) is bool:
        return f'{expression} ? 1 : 0',int(value),'int'
    return expression,value,'float' if type(value) is float else 'int'


def oracle(name,width):
    if name in ('str.contains','str.startswith','str.endswith'):
        return True
    if name=='str.pos':
        return 0
    if name=='str.length':
        return 2
    if name=='str.tonumber':
        return 12.
    if name=='str.substring':
        return '2' if width==2 else ''
    return '12'


def fixture_files():
    files,cases = {},[]

    def write(name,value):
        files[f'{DIRECTORY}/{name}'] = value.encode('utf-8') if type(value) is str else canonical(value)+b'\n'
        return name

    data = write('bars.json',{'schema_version':'openpine.historical-bars.2','context_id':'strings',
        'symbol':'TEST:STRINGS','timeframe':'1',
        'bars':[dict(time=i*60000,open=1.,high=1.,low=1.,close=1.,volume=1.) for i in range(3)]})

    def executed(version,key,plots,outputs,qualifiers,setup=''):
        cases.append(dict(case_id=f'v{version}-{key}',language_version=version,bars=data,
            source=write(f'v{version}-{key}.pine',pine(version,plots,setup)),
            expected=dict(status='executed',title=TITLE,shorttitle='',overlay=False,observation_count=3,
                          qualifiers=qualifiers,outputs=outputs)))

    lock = read_json(ROOT/'spec/lock.json')
    for version in (5,6):
        entries = read_json(ROOT/lock['snapshot']/f'reference/v{version}.json')['entries']
        witnesses = {}
        for (name,params),rows in source_forms(entries).items():
            for vector,row,result in projection(rows,len(params)):
                candidate = name,params,vector,result
                # For implicit and explicit defaults, exercise the explicit layout
                # here. The exhaustive typed tests cover both call shapes.
                existing = witnesses.get(row['entry_id'])
                if existing is None or len(existing[1])<len(params):
                    witnesses[row['entry_id']] = candidate
        ordered = sorted(witnesses.items())
        for group,start in enumerate(range(0,len(ordered),28),1):
            body,plots,outputs,qualifiers = [],[],[],[]
            for index,(key,(name,params,vector,result)) in enumerate(ordered[start:start+28]):
                target = f'probe_{index}'
                body.append(f'{target} = {call_text(name,params,vector,named=True)}\n')
                expression,value,kind = numeric_observation(target,oracle(name,len(params)))
                title = name+'/'+key.rsplit(':',1)[-1]
                plots.append(f'plot({expression},{q(title)})\n')
                outputs.append(dict(title=title,type=kind,values=[value]*3))
                qualifiers.append(result.qualifier)
            executed(version,f'overloads-{group}',''.join(body+plots),outputs,qualifiers,SETUP)
        boundaries = [
            ('str.pos("A😀é","e")',2,'int'), ('str.length("A😀é")',4,'int'),
            ('str.substring("A😀é",1,2)','😀','int'), ('str.substring("abc",3)','','int'),
            ('str.pos("abc","")',0,'int'), ('str.upper("Straße")','STRASSE','int'),
            ('str.lower("ΣΣ")','σς','int'), ('str.contains("é","é")',False,'int'),
            ('str.replace("aaaa","aa","X",1)','aaX','int'),
            ('str.replace_all("aaaa","aa","X")','XX','int'),
            ('str.replace_all("ab","","-")','-a-b-','int'),
            ('str.repeat("x",3,"-")','x-x-x','int'), ('str.repeat("",9223372036854775807)','','int'),
            ('str.trim(string(na))','','int'),
            ('str.tonumber("+.125")',.125,'float'), ('str.tonumber("١٢")',None,'float'),
            ('str.tonumber(" 1 ")',None,'float'),
        ]
        if version==6:
            boundaries.extend([
                ('str.pos("abc",string(na))',0,'int'),
                ('str.substring("abc",1,99)','bc','int'),
                ('str.substring("abc",int(na),2)','ab','int'),
                ('str.substring("abc",1,int(na))','bc','int'),
                ('str.trim("\u00a0 x \u00a0")','\u00a0 x \u00a0','int'),
                ('str.tonumber("1e2")',None,'float'),
            ])
        else:
            boundaries.extend([
                ('str.pos("abc",string(na))',None,'int'),
                ('str.trim("\u00a0 x \u00a0")','x','int'),
                ('str.tonumber("1e2")',100.,'float'),
            ])
        plots,outputs = [],[]
        for index,(expression,expected,kind) in enumerate(boundaries):
            expr,value,_=numeric_observation(expression,expected)
            plots.append(f'plot({expr},"{index}")\n')
            outputs.append(dict(title=str(index),type=kind,values=[value]*3))
        qualifiers=['simple' if expr.startswith('str.replace_all') else 'const'
                    for expr,_,_ in boundaries]
        executed(version,'boundaries',''.join(plots),outputs,qualifiers)
        executed(version,'long-state',LONG,
                 [dict(title=name,type='int',values=[value]*3)
                  for name,value in (('length',40960),('last',1),('position',0))],['series']*3)
        for name,expr in (
            ('long-overflow','str.repeat("x",40961)'),
            ('negative-count','str.repeat("x",-1)'),
            ('inverted-range','str.substring("abc",2,1)'),
        ):
            cases.append(dict(case_id=f'v{version}-{name}',language_version=version,bars=data,
                source=write(f'v{version}-{name}.pine',pine(version,f'plot(str.length({expr}))\n')),
                expected=dict(status='rejected',category='RUNTIME_ERROR',code='SCALAR_LIMIT')))
    write('cases.json',dict(schema_version='openpine.conformance.cases.1',
        implementation_profile_id='openpine.historical-bars.1',rule_refs=[],assertion_refs=[],
        oracle={'kind':'independent_manual_expectations','external_pine_execution':False,
                'basis':'Pinned string overloads, manual Unicode and ASCII positions, replacement and decimal examples, and exact generated string sizes.'},
        cases=cases))
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    check = parser.parse_args().check
    for name,content in fixture_files().items():
        path = ROOT/name
        if check:
            assert path.read_bytes()==content,name
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(content)
    print('Scalar string conformance fixtures verified.')


if __name__=='__main__':
    main()
