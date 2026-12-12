"""Independent v1–v6 TA conformance witnesses on four small OHLCV bars."""

import argparse

from packages.contracts.wire import canonical, read_json
from tools.specification import ROOT
from tools.ta_window_contracts import result_type, source_rows


DIRECTORY = 'conformance/ta-windows'
CASES = DIRECTORY+'/cases.json'
TITLE = 'TA window contracts'
SETUP = ('integer_source = bar_index*2+2\nreal_source = close\n'
         'boolean_source = bar_index%2==1\npaint_source = bar_index%2==0 ? color.red : color.blue\n'
         'condition_source = bar_index%2==0\n')
VALUES = {
    'atr':[None,2.5,2.75,2.875],
    'barssince':[None,0,1,0],
    'cross':[0,0,1,0], 'crossover':[0,0,1,0], 'crossunder':[0,0,1,0],
    'cum':[2.,6.,12.,20.],
    'ema':[2.,10/3,46/9,190/27],
    'highest':[2.,4.,6.,8.], 'highestbars':[0,0,0,0],
    'lowest':[2.,2.,4.,6.], 'lowestbars':[0,-1,-1,-1],
    'max':[2.,4.,6.,8.], 'min':[2.,2.,2.,2.],
    'median':[None,3.,5.,7.], 'mode':[None,2.,4.,6.],
    'percentile_linear_interpolation':[None,3.,5.,7.],
    'percentile_nearest_rank':[None,2.,4.,6.],
    'percentrank':[None,None,100.,100.],
    'range':[None,2.,2.,2.],
    'rma':[None,3.,4.5,6.25], 'rsi':[None,None,100.,100.],
    'sma':[None,3.,5.,7.], 'stdev':[None,1.,1.,1.],
    'swma':[None,None,None,5.], 'tr':[2.,3.,3.,3.],
    'variance':[None,1.,1.,1.], 'vwma':[None,10/3,26/5,50/7],
    'wma':[None,10/3,16/3,22/3],
}


def pine(version,body,setup=''):
    declaration = 'indicator' if version >= 5 else 'study'
    return f'//@version={version}\n{declaration}("{TITLE}")\n'+setup+body


def output(title,base,values):
    return dict(title=title,type=base,values=values)


def witness(row,index,*,named=False,changed_length=False):
    operation = row['name'][3:]
    result = result_type(row)
    params = row['parameters']
    names = tuple(p['name'] for p in params)
    bases = {'int':'integer_source','float':'real_source','bool':'boolean_source','color':'paint_source'}
    overloaded = operation in ('change','median','mode','range','valuewhen')
    source = bases[result.base] if overloaded else 'real_source'
    if changed_length:
        length = '2+bar_index%1'
    else:
        length = '2'
    arguments = {'source':source,'length':length,'source1':'real_source','source2':'4.0',
        'condition':'condition_source' if operation=='valuewhen' else 'boolean_source',
        'occurrence':'1','percentage':'50.0','biased':'true','handle_na':'true',
        'fastlen':'2','slowlen':'2','siglen':'2'}
    if operation=='crossunder':
        arguments.update(source1='4.0',source2='real_source')
    if operation=='valuewhen' and result.base=='bool':
        arguments['source'] = 'condition_source'
    if named:
        values = (name+'='+arguments[name] for name in reversed(names))
    else:
        values = (arguments[name] for name in names)
    call = row['name']+'('+','.join(values)+')'
    label = operation+'/'+row['entry_id'].rsplit(':',1)[-1]
    if result.base=='tuple':
        variables = [f'part_{index}_{i}' for i in range(3)]
        lines = ['['+','.join(variables)+f'] = {call}\n']
        outputs = []
        for i,var in enumerate(variables):
            lines.append(f'plot({var},"{label}/{i}")\n')
            outputs.append(output(f'{label}/{i}','float',[0.]*4))
        return ''.join(lines),outputs
    values = VALUES.get(operation)
    if operation=='highest' and names==('length',):
        values = [3.,5.,7.,9.]
    if operation=='lowest' and names==('length',):
        values = [1.,1.,3.,5.]
    if operation=='change':
        implicit = names==('source',)
        values = ([0,1,1,1] if implicit else [0]*4) if result.base=='bool' else (
            [None,2,2,2] if implicit else [None,None,4,4])
    if operation=='valuewhen':
        values = [0,0,1,1] if result.base in ('bool','color') else [None,None,2,2]
    base = result.base if result.base in ('int','float') else 'int'
    convert = int if base=='int' else float
    numeric = [None if value is None else convert(value) for value in values]
    variable = f'probe_{index}'
    expression = variable
    if result.base=='bool':expression += ' ? 1 : 0'
    if result.base=='color':expression += ' == color.red ? 1 : 0'
    return f'{variable} = {call}\nplot({expression},"{label}")\n',[output(label,base,numeric)]


VWMA = '''s = bar_index == 1 ? na : close
n = 2 + bar_index%1
plot(ta.vwma(s,2),"fixed")
plot(ta.vwma(length=n,source=s),"variable")
plot(ta.sma(s * volume,n)/ta.sma(volume,n),"documented")
'''


def fixtures():
    files,cases = {},[]

    def write(name,value):
        files[f'{DIRECTORY}/{name}'] = value.encode() if type(value) is str else canonical(value)+b'\n'
        return name

    bars = write('bars.json',{'schema_version':'openpine.historical-bars.2','context_id':'ta-windows',
        'symbol':'TEST:TA','timeframe':'1',
        'bars':[dict(time=i*60000,open=float(x),high=float(x+1),low=float(x-1),close=float(x),volume=float(i+1))
                for i,x in enumerate((2,4,6,8))]})
    sparse = write('vwma-bars.json',{'schema_version':'openpine.historical-bars.2','context_id':'sparse-vwma',
        'symbol':'TEST:VWMA','timeframe':'1',
        'bars':[dict(time=i*60000,open=float(x),high=float(x),low=float(x),close=float(x),volume=float(volume))
                for i,(x,volume) in enumerate(((10,1),(100,100),(20,1),(30,1)))]})

    def add(version,name,body,expected,dataset=bars,setup='',**extra):
        cases.append(dict(case_id=f'v{version}-{name}',language_version=version,bars=dataset,
            source=write(f'v{version}-{name}.pine',pine(version,body,setup)),expected=expected,**extra))

    def execution(version,name,body,outputs,*,dataset=bars,setup=''):
        add(version,name,body,dict(status='executed',title=TITLE,shorttitle='',overlay=False,
            observation_count=4,qualifiers=['series']*len(outputs),outputs=outputs),dataset,setup,
            numeric_tolerance={'absolute':1e-14,'relative':1e-14})

    # Third bar opens below the threshold and closes above it. A committed
    # preview would alter both the rolling sum and the persistent array.
    mixed = write('mixed-bars.json', dict(schema_version='openpine.historical-bars.2',
        context_id='mixed', symbol='TEST:MIXED', timeframe='1', bars=[
            dict(time=i*60000, open=x, high=max(x,y)+1., low=min(x,y)-1., close=y, volume=10.)
            for i,(x,y) in enumerate(((2.,2.),(4.,4.),(4.5,6.),(8.,8.)))]))
    for version in range(1,7):
        math = 'math.' if version >= 5 else ''
        ta = 'ta.' if version >= 5 else ''
        body = f"""bounded = {math}max(close, 3.0)
plot({math}sum(bounded, 2), "sum")
plot({ta}crossover(bounded, 5.0) ? 1 : 0, "up")
plot({ta}cum(bounded), "total")
"""
        outputs = [output('sum','float',[None,7.,10.,14.]), output('up','int',[0,0,1,0]),
                   output('total','float',[3.,7.,13.,21.])]
        if version >= 4:
            body += """var queue = array.new_float(0)
alias = queue
array.push(alias, bounded)
if array.size(queue) > 2
    array.shift(queue)
plot(array.avg(queue), "mean")
plot(array.indexof(alias, 4.0), "index")
"""
            outputs += [output('mean','float',[3.,3.5,5.,7.]), output('index','int',[-1,1,0,-1])]
        execution(version,'numeric-pipeline',body,outputs,dataset=mixed)

    snapshot = ROOT/read_json(ROOT/'spec/lock.json')['snapshot']
    for version in (5,6):
        rows = source_rows(read_json(snapshot/f'reference/v{version}.json')['entries'])
        for group,start in enumerate(range(0,len(rows),24),1):
            probes = [witness(row,i,named=i%2==1) for i,row in enumerate(rows[start:start+24])]
            execution(version,f'overloads-{group}',''.join(p[0] for p in probes),
                      [row for _,outputs in probes for row in outputs],setup=SETUP)
        execution(version,'vwma-formula',VWMA,[output(title,'float',[None,None,30/101,25.])
                  for title in ('fixed','variable','documented')],dataset=sparse)
        add(version,'vwma-invalid-length','plot(ta.vwma(close,0))\n',
            dict(status='rejected',category='RUNTIME_ERROR',code='SIGNAL_PARAMETER'))
        add(version,'ema-series-length','plot(ta.ema(close,2+bar_index%2))\n',
            dict(status='rejected',category='LANGUAGE_INVALID',code='ARGUMENT_QUALIFIER'))
    write('cases.json',dict(schema_version='openpine.conformance.cases.1',
        implementation_profile_id='openpine.historical-bars.1',rule_refs=[],assertion_refs=[],
        oracle={'kind':'independent_manual_expectations','external_pine_execution':False,
                'basis':'Pinned signatures, manual chronological OHLCV calculations, and the explicit reference VWMA formula.'},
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
    print('TA window conformance fixtures verified.')


if __name__=='__main__':
    main()
