"""Reproduce independently calculated historical core scenarios."""
import argparse
from tools.specification import ROOT, encode

BASE = 'conformance/legacy-core/'


def cases():
    # Sunday 2023-12-31 23:58 UTC through Monday 2024-01-01 00:02 UTC.
    first = 1704067080000
    prices = ((10,11,9,10,1),(11,13,10,12,2),(11,13,10,12,3),(9,10,7,8,4),(12,14,11,13,5))
    bars = {'schema_version':'openpine.historical-bars.2','context_id':'legacy','symbol':'TEST:LEGACY','timeframe':'1',
            'bars':[{'time':first+i*60000,'open':o,'high':h,'low':l,'close':c,'volume':z}
                    for i,(o,h,l,c,z) in enumerate(prices)]}
    files = {'bars.json':encode(bars)}
    fixtures = []
    for version in range(1,5):
        source = f'//@version={version}\nstudy("Legacy core")\n'
        outputs, qualifiers = [], []

        def plot(title, expression, values, base='float'):
            nonlocal source
            source += f'plot({expression}, "{title}")\n'
            outputs.append({'title':title,'type':base,'values':[None if n is None else float(n) if base=='float' else n for n in values]})
            qualifiers.append('series')

        cum = 'cum(x=close)' if version >= 3 else 'cum(close)'
        plot('Running total',cum,[10,22,34,42,55])
        expression = 'iff(bar_index % 2 == 0, cum(close), cum(-close))'
        if version >= 3:
            expression = 'iff(_else=cum(-close), condition=bar_index % 2 == 0, then=cum(close))'
        plot('Eager branches',expression,[10,-22,34,-42,55])
        plot('RSI window','rsi(x=close, y=2)' if version>=3 else 'rsi(close, 2)',[None,None,100,20,220/3])
        plot('RSI ratio','rsi(x=high-low, y=close)' if version>=3 else 'rsi(high-low, close)',[100/6,20,20,300/11,300/16])
        if version < 3:
            plot('TR','tr(true)',[2,3,3,5,6])
            plot('ATR','atr(2)',[None,2.5,2.75,3.875,4.9375])
            plot('Rolling sum','sum(close, 2)',[None,22,24,20,21])
            plot('WMA','wma(close, 2)',[None,34/3,12,28/3,34/3])
            plot('VWMA','vwma(close, 2)',[None,34/3,12,68/7,97/9])
            plot('Rising','rising(close, 2) ? 1 : 0',[0,0,0,0,1],'int')
            plot('Falling','falling(close, 2) ? 1 : 0',[0,0,0,1,0],'int')
            plot('Highest','highestbars(close, 2)',[0,0,0,-1,0],'int')
            plot('Lowest','lowestbars(close, 2)',[0,-1,0,0,-1],'int')
            plot('Implicit highest','highestbars(2)',[0,0,0,-1,0],'int')
            plot('Implicit lowest','lowestbars(2)',[0,-1,0,0,-1],'int')
            plot('Momentum','mom(close, 1)',[None,2,0,-4,5])
            plot('Rate','roc(close, 1)',[None,20,0,-100/3,62.5])
            for name, values in (('dayofmonth',[31,31,1,1,1]),('dayofweek',[1,1,2,2,2]),
                ('hour',[23,23,0,0,0]),('minute',[58,59,0,1,2]),('month',[12,12,1,1,1]),
                ('second',[0]*5),('year',[2023,2023,2024,2024,2024])):
                plot(name,f'{name}(time)',values,'int')
        if version == 2:
            plot('Money flow','mfi(close, 2)',[None,None,100,0,6500/97])
            plot('Williams','wpr(2)',[-50,-25,-100/3,-500/6,-100/7])
        style = 'hline.style_dotted' if version == 4 else 'dotted'
        start = len(source)+len('anchor=')
        call = f'hline(10, "Anchor", #123456, {style}, 2)'
        source += f'anchor={call}\n'
        a = f'call:{start}:{start+len(call)}'
        start = len(source)+len('ceiling=')
        source += 'ceiling=hline(15)\nfill(anchor, ceiling, #123456)\n'
        b = f'call:{start}:{start+len("hline(15)")}'
        outputs.extend([
            {'title':'Anchor','type':'int','values':[10]*5,'kind':'hline','references':[],'fillgaps':False,'colors':['#123456FF']*5,'style':'dotted','linewidth':2},
            {'title':'','type':'int','values':[15]*5,'kind':'hline','references':[],'fillgaps':False,'colors':['#2196F3FF']*5,'style':'solid','linewidth':1},
            {'title':'Hlines Background' if version==1 else '','type':'float','values':[None]*5,'kind':'fill','references':[a,b],'fillgaps':False,'colors':['#1234561A']*5,'style':'fill','linewidth':1},
        ])
        qualifiers.extend(('const','const','series'))
        name = f'v{version}-legacy-core'
        files[name+'.pine'] = source.encode()
        fixtures.append({'case_id':name,'language_version':version,'source':name+'.pine','bars':'bars.json',
            'numeric_tolerance':{'absolute':1e-12,'relative':1e-12},
            'expected':{'status':'executed','title':'Legacy core','shorttitle':'','overlay':False,
                        'observation_count':5,'outputs':outputs,'qualifiers':qualifiers}})
    files['cases.json'] = encode({'schema_version':'openpine.conformance.cases.1',
        'implementation_profile_id':'openpine.historical-bars.1','rule_refs':[],'assertion_refs':[],
        'oracle':{'kind':'independent_manual_expectations','external_pine_execution':False,
                  'basis':'Five hand-authored OHLCV bars, explicit arithmetic, ISO UTC year boundary, color and fill references.'},
        'cases':fixtures})
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    settings = parser.parse_args(argv)
    for name, data in cases().items():
        path = ROOT / (BASE + name)
        if settings.check:
            if not path.is_file() or path.read_bytes()!=data:
                raise SystemExit(f'Legacy core fixture differs: {name}')
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
    print('Historical core cases verified.')


if __name__=='__main__':
    main()
