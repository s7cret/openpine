"""Independent observations for script diagnostics and compatibility forms."""
import argparse
from tools.specification import ROOT, encode

BASE = 'conformance/script-operations/'


def fixtures():
    files = {'bars.json':encode({'schema_version':'openpine.historical-bars.2','context_id':'script',
        'symbol':'TEST:SCRIPT','timeframe':'1',
        'bars':[{'time':i*60000,'open':p,'high':p+1,'low':p-1,'close':p,'volume':2}
                for i,p in enumerate((10,20,30,40))]})}
    rows = []

    def add(version,name,code,outputs=(),inputs=None,error=None):
        identifier = f'v{version}-{name}'
        declaration = 'study' if version<5 else 'indicator'
        files[identifier+'.pine'] = f'//@version={version}\n{declaration}("Script operations")\n{code}\n'.encode()
        expected = {'status':'executed','title':'Script operations','shorttitle':'','overlay':False,
                    'observation_count':4,'qualifiers':[q for _,_,_,q in outputs],
                    'outputs':[{'title':title,'type':kind,'values':values} for title,kind,values,_ in outputs]}
        if name=='script-operations' and version>=4:
            expected.update(labels=[],lines=[],boxes=[],tables=[])
            if version>=5:
                expected['linefills']=[]
        if error:
            expected = {'status':'rejected','code':error,'category':'RUNTIME_ERROR'}
        row = {'case_id':identifier,'language_version':version,'source':identifier+'.pine','bars':'bars.json','expected':expected}
        if inputs:
            row['inputs'] = inputs
        rows.append(row)

    for version in range(1,7):
        scripts, outputs, inputs = [], [], None

        def plot(name,expression,values,base='int',qualifier='series'):
            scripts.append(f'plot({expression},"{name}")')
            outputs.append((name,base,values,qualifier))

        if version >= 4:
            scripts.extend(('max_bars_back(close, 3)','b=box(na)','l=label(na)','s=line(na)','t=table(na)'))
            if version>=5:
                scripts.append('f=linefill(na)')
        expression = 'offset(close,2)' if version<=4 else 'close[2]'
        plot('History',expression,[None,None,10.,20.],'float')
        if version >= 4:
            name = 'random' if version==4 else 'math.random'
            scripts.append(f'r={name}(-2, 3, 7)')
            plot('Random is within bounds','r>=-2 and r<3 ? 1 : 0',[1]*4)
            plot('Identical bounds',f'{name}(4, 4, 7)',[4.]*4,'float')
        if version >= 5:
            scripts.extend(('p=input.price(3.0)','memo=input.text_area("initial")',
                            'log.info("message")','log.info("{0}",p)','log.warning("message")',
                            'log.warning("{0}",p)','log.error("message")','log.error("{0}",p)'))
            inputs = {'p':12.5,'memo':'a\nb'}
            plot('Pinned price','p',[12.5]*4,'float','input')
            plot('Multiline','memo=="a\\nb" ? 1 : 0',[1]*4,'int','input')
            scripts.append('symbol=bar_index%2==0 ? "A:ALPHA" : "B:BETA"')
            plot('Fixed prefix','syminfo.prefix("TEST:ALPHA")=="TEST" ? 1 : 0',[1]*4,'int','simple')
            plot('Fixed ticker','syminfo.ticker("TEST:ALPHA")=="ALPHA" ? 1 : 0',[1]*4,'int','simple')
            plot('Series prefix','syminfo.prefix(symbol)=="A" ? 1 : 0',[1,0,1,0])
            plot('Series ticker','syminfo.ticker(symbol)=="ALPHA" ? 1 : 0',[1,0,1,0])
        if version==6:
            scripts.append('day=bar_index%2==0 ? "2024-02-29" : "2024-03-01"')
            plot('Dynamic date','timestamp(day)',[1709164800000,1709251200000]*2)
        add(version,'script-operations','\n'.join(scripts),outputs,inputs)
        if version>=5:
            add(version,'runtime-error','plot(close)\nif bar_index==1\n    runtime.error("Stop this run")',error='PINE_RUNTIME_ERROR')

    files['cases.json'] = encode({'schema_version':'openpine.conformance.cases.1',
        'implementation_profile_id':'openpine.historical-bars.1','rule_refs':[],'assertion_refs':[],
        'oracle':{'kind':'independent_manual_expectations','external_pine_execution':False,
                  'basis':'Four candles, hand-derived past prices, typed inputs, fixed dates and identities, known runtime error and random bounds.'},
        'cases':rows})
    return files


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args(argv)
    for name,raw in fixtures().items():
        path=ROOT/(BASE+name)
        if args.check:
            if not path.is_file() or path.read_bytes()!=raw:
                raise SystemExit(f'Script operations fixture differs: {name}')
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(raw)
    print('Script operations fixtures verified.')


if __name__=='__main__':
    main()
