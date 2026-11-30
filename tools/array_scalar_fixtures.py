"""Generate independent Pine observations for the reviewed array operations."""

import argparse

from packages.contracts.wire import canonical, read_json
from tools.array_scalar_contracts import LINEAR, ORDER, source_rows
from tools.specification import ROOT


DIRECTORY = 'conformance/array-scalars'
CASES = DIRECTORY+'/cases.json'
TITLE = 'Scalar array contracts'
SETUP = '''type Sample
    int rank
    string label
integers = array.from(2,2,6,6)
decimals = array.from(2.,2.,6.,6.)
negative_integers = array.from(-2,-6)
negative_decimals = array.from(-2.,-6.)
labels = array.from("a","b","a")
'''
MEASURE = {'avg':4,'covariance':4.,'max':6,'median':4,'min':2,'mode':2,
    'percentile_linear_interpolation':4,'percentile_nearest_rank':2,'percentrank':50,
    'range':4,'stdev':2,'sum':16,'variance':4}


def pine(version,body):
    return f'//@version={version}\nindicator("{TITLE}")\n'+body


def call_text(operation, arguments, style):
    if style=='method':
        receiver, *arguments = arguments
        name = receiver[1]+'.'+operation
    else:
        name = 'array.'+operation
    if style=='positional':
        values = (value for _,value in arguments)
    else:
        values = (parameter+'='+value for parameter,value in reversed(arguments))
    return name+'('+','.join(values)+')'


def witness(row,index,style):
    operation = row['name'][6:]
    result, = row['result_type_spellings']
    parameters = row['parameters']
    receiver_types = parameters[0]['type_spellings']
    is_int = receiver_types==['array<int>']
    receiver = 'integers' if is_int else 'decimals'
    array = f'work_{index}'
    call = f'call_{index}'
    setup = ''
    arguments = {parameters[0]['name']:receiver, 'id2':'integers','biased':'true',
                 'nth':'2','percentage':'50.0','index':'0','order':'order.ascending','val':'2','sort_field':'"rank"'}

    if operation in ORDER:
        udt = 'array<>' in receiver_types
        sorting = operation in ('sort','sort_indices')
        if udt:
            # Start with an unsorted object for sorting and a sorted object for
            # search. The integer field is selected by name.
            values = 'Sample.new(6,"c"),Sample.new(2,"a"),Sample.new(6,"d"),Sample.new(2,"b")' if sorting else (
                'Sample.new(2,"a"),Sample.new(2,"b"),Sample.new(6,"c"),Sample.new(6,"d")')
        else:
            values = '6.,2.,6.,2.' if sorting else '2.,2.,6.,6.'
        setup = f'{array} = array.from({values})\n'
        arguments['id'] = array
        if operation=='sort':
            first = f'{array}.get(0)'+('.rank' if udt else '')
            expected = 2 if udt else 2.
        elif operation=='sort_indices':
            first = f'{call}.get(0)'
            expected = 1
        else:
            first = call
            expected = 0 if operation=='binary_search_leftmost' else 1
    elif operation in LINEAR:
        arguments.update(id='labels',value='"a"')
        first = f'{call} ? 1 : 0' if operation=='includes' else call
        expected = {'includes':1,'indexof':0,'lastindexof':2}[operation]
    elif operation=='abs':
        arguments['id'] = 'negative_integers' if is_int else 'negative_decimals'
        first = f'{call}.get(1)'
        expected = 6 if is_int else 6.
    elif operation=='standardize':
        first = f'{call}.get(0)'
        expected = -1 if is_int else -1.
    else:
        first = call
        expected = MEASURE[operation]
        if 'nth' in (parameter['name'] for parameter in parameters):
            expected = 6 if operation=='min' else 2
        expected = int(expected) if result=='series int' else float(expected)
    ordered = [(p['name'],arguments[p['name']]) for p in parameters]
    expression = call_text(operation,ordered,style)
    setup += f'{expression}\n' if result=='void' else f'{call} = {expression}\n'
    title = operation+'/'+row['entry_id'].rsplit(':',1)[-1]
    output = dict(title=title,type='float' if type(expected) is float else 'int',values=[expected]*3)
    return setup+f'plot({first},"{title}")\n',output


BOUNDARIES = '''a = array.from(-4,-3,na)
plot(a.avg(),"int-mean")
plot(array.avg(array.from(1e308,1e308)),"finite-mean")
plot(array.sum(array.from(1e308,1e308,-1e308)),"cancelled-sum")
plot(array.mode(array.from(3,1,2)),"no-mode")
plot(array.mode(array.from(3,2,3,2,1)),"mode-tie")
plot(array.mode(array.from(-4.)),"array-singleton-mode")
plot(matrix.mode(matrix.new<float>(1,1,-4.)),"matrix-singleton-mode")
plot(array.size(array.standardize(array.new_float(3,na))),"all-missing-standardize")
plot(array.from(2,3,8).min(),"implicit-rank")
plot(array.from(2,3,8).max(nth=2),"explicit-rank")
plot(array.from(2.,3.,8.).percentrank(1),"rank-fraction")
plot(array.from(2.,3.,8.).percentile_nearest_rank(100),"nearest-end")
'''
BOUNDARY_OUTPUTS = (
    ('int-mean','int',-3), ('finite-mean','float',1e308), ('cancelled-sum','float',1e308),
    ('no-mode','int',None), ('mode-tie','int',2),
    ('array-singleton-mode','float',None), ('matrix-singleton-mode','float',-4.),
    ('all-missing-standardize','int',0),
    ('implicit-rank','int',2), ('explicit-rank','int',2),
    ('rank-fraction','float',66.66666666666667), ('nearest-end','float',8.),
)
PERSISTENT = '''var a = array.from(6,2,6,2)
if bar_index == 0
    a.sort()
plot(a.get(0),"first")
plot(a.avg(),"mean")
plot(a.binary_search_rightmost(2),"last-equal")
'''


def output_rows(rows):
    return [dict(title=title,type=kind,values=[value]*3) for title,kind,value in rows]


def fixtures():
    files,cases = {},[]

    def write(name,value):
        files[f'{DIRECTORY}/{name}'] = value.encode() if type(value) is str else canonical(value)+b'\n'
        return name

    bars = write('bars.json',{'schema_version':'openpine.historical-bars.2','context_id':'array-scalars',
        'symbol':'TEST:ARRAYS','timeframe':'1',
        'bars':[dict(time=i*60000,open=1.,high=1.,low=1.,close=1.,volume=1.) for i in range(3)]})

    def add(version,name,body,expected):
        cases.append(dict(case_id=f'v{version}-{name}',language_version=version,bars=bars,
            source=write(f'v{version}-{name}.pine',pine(version,body)),expected=expected))

    def execution(version,name,body,outputs):
        add(version,name,body,dict(status='executed',title=TITLE,shorttitle='',overlay=False,
                                 observation_count=3,qualifiers=['series']*len(outputs),outputs=outputs))

    snapshot = ROOT/read_json(ROOT/'spec/lock.json')['snapshot']
    for version in (5,6):
        rows = source_rows(read_json(snapshot/f'reference/v{version}.json')['entries'])
        for group,start in enumerate(range(0,len(rows),24),1):
            probes = [witness(row,index,'named' if index%2 else 'positional')
                      for index,row in enumerate(rows[start:start+24])]
            execution(version,f'overloads-{group}',SETUP+''.join(source for source,_ in probes),
                      [output for _,output in probes])
        execution(version,'boundaries',BOUNDARIES,output_rows(BOUNDARY_OUTPUTS))
        execution(version,'persistent-order',PERSISTENT,output_rows((
            ('first','int',2),('mean','int',4),('last-equal','int',1))))
        for name,source,code in (
            ('sum-overflow','plot(array.from(9223372036854775807,1).sum())\n','ARRAY_NUMERIC'),
            ('sum-underflow','plot(array.from(-9223372036854775807,-2).sum())\n','ARRAY_NUMERIC'),
            ('rank-outside','plot(array.from(6,2).min(2))\n','ARRAY_RANK'),
        ):
            add(version,name,source,dict(status='rejected',category='RUNTIME_ERROR',code=code))
    write('cases.json',dict(schema_version='openpine.conformance.cases.1',
        implementation_profile_id='openpine.historical-bars.1',rule_refs=[],assertion_refs=[],
        oracle={'kind':'independent_manual_expectations','external_pine_execution':False,
                'basis':'Pinned array overloads and manually calculated order, mean, ranks, variance and overflow.'},
        cases=cases))
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    check = parser.parse_args().check
    for name,content in fixtures().items():
        path = ROOT/name
        if check:
            assert path.read_bytes()==content,name
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(content)
    print('Scalar array conformance fixtures verified.')


if __name__=='__main__':
    main()
