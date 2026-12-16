"""Independent price ladder and direction examples for the historical footprint."""

import argparse
from dataclasses import asdict

from packages.contracts.contexts import MarketContext
from packages.contracts.wire import canonical
from tools.specification import ROOT

DIRECTORY = 'conformance/footprint'
CASES = DIRECTORY + '/cases.json'
TITLE = 'Confirmed volume footprint'

PRIMARY = (
    (0,9.5,11.5,9.5,10.5,17),
    (4,12,12,10.5,10.5,15),
    (8,11,12,10,11,6),
    (12,12,12,12,12,0),
)
CHILDREN = (
    (0,9.5,10.5,9.5,10.5,8),
    (1,11.5,11.5,10.5,10.5,2),
    (2,10.5,11.5,10.5,11.5,3),
    (3,10.5,10.5,10.5,10.5,4),
    (4,12,12,11,11,9),
    (5,11,12,11,12,3),
    (6,12,12,10.5,10.5,3),
    (7,10.5,10.5,10.5,10.5,0),
    (8,11,12,11,12,2),
    (10,12,12,10,10,3),
    (11,10,11,10,11,1),
    (12,12,12,12,12,0),
    (13,12,12,12,12,0),
    (14,12,12,12,12,0),
    (15,12,12,12,12,0),
)

INDICATOR = f'''//@version=6
indicator("{TITLE}")
footprint fp = request.footprint(2, va_percent=70, imbalance_percent=300)
volume_row poc = na(fp) ? na : fp.poc()
volume_row vah = na(fp) ? na : footprint.vah(fp)
volume_row val = na(fp) ? na : fp.val()
volume_row selected = na(fp) ? na : fp.get_row_by_price(10)
volume_row outside = na(fp) ? na : fp.get_row_by_price(8)
array<volume_row> rows = na(fp) ? na : fp.rows()
float total_rows = na
if not na(rows)
    total_rows := 0
    for row in rows
        total_rows := total_rows + volume_row.total_volume(row)
plot(na(fp) ? na : footprint.buy_volume(fp),"Buy")
plot(na(fp) ? na : fp.sell_volume(),"Sell")
plot(na(fp) ? na : fp.total_volume(),"Total")
plot(na(fp) ? na : fp.delta(),"Delta")
plot(na(poc) ? na : poc.down_price(),"POC lower")
plot(na(poc) ? na : poc.up_price(),"POC upper")
plot(na(vah) ? na : vah.up_price(),"VAH")
plot(na(val) ? na : val.down_price(),"VAL")
plot(na(selected) ? na : selected.buy_volume(),"Row buy")
plot(na(selected) ? na : selected.sell_volume(),"Row sell")
plot(na(selected) ? na : selected.delta(),"Row delta")
plot(na(poc) ? na : (poc.has_buy_imbalance() ? 1 : 0),"Buy imbalance")
plot(na(poc) ? na : (poc.has_sell_imbalance() ? 1 : 0),"Sell imbalance")
plot(na(rows) ? na : array.size(rows),"Rows")
plot(total_rows,"Sum of rows")
plot(na(outside) ? 1 : 0,"Missing price")
'''

STRATEGY = f'''//@version=6
strategy("{TITLE}", default_qty_type=strategy.fixed, initial_capital=1000)
footprint fp = request.footprint(2)
if not na(fp)
    if fp.delta() > 0
        strategy.entry("Long",strategy.long,qty=1)
plot(na(fp) ? na : fp.delta(),"Delta")
'''

# Proportional contributions on bar 0 give 4 / 10.5 / 2.5. The
# central row contains 5.5 buy and 5 sell. The next 4 exceeds 70%.
# Bar 1 has 1 sell at 10 and 3 buy plus 11 sell at 11. Its high of
# 12 is an exclusive upper edge. Bar 2 has a missing minute.
# Bar 3 has complete coverage at zero volume.
OUTPUTS = (
    ('Buy',11,3), ('Sell',6,12), ('Total',17,15), ('Delta',5,-9),
    ('POC lower',10,11), ('POC upper',11,12), ('VAH',11,12), ('VAL',10,11),
    ('Row buy',5.5,0), ('Row sell',5,1), ('Row delta',0.5,-1),
    ('Buy imbalance',1,1), ('Sell imbalance',1,0), ('Rows',3,2), ('Sum of rows',17,15),
)


def fixture_files():
    files = {}

    def write(name,value):
        files[f'{DIRECTORY}/{name}'] = (value.encode('utf8') if isinstance(value,str) else canonical(value)+b'\n')

    def bars(identifier,interval,rows):
        return {'schema_version':'openpine.historical-bars.2','context_id':identifier,
                'symbol':'TEST:FP','timeframe':interval,'bars':[
                dict(time=minute*60_000,open=o,high=h,low=l,close=c,volume=v) for minute,o,h,l,c,v in rows]}

    primary = bars('footprint-chart','4',PRIMARY)
    children = bars('footprint-minutes','1',CHILDREN)
    write('primary.json',{'schema_version':'openpine.market-input.1','data':primary,
                         'environment':{'schema_version':'openpine.instrument-environment.1','instrument':{
                             'mintick':'0.5','pointvalue':'1','currency':'USD','basecurrency':'FP','type':'custom'}}})
    write('lower.json',children)
    write('contexts.json',{'schema_version':'openpine.context-inputs.1',
          'primary_context':asdict(MarketContext('footprint-chart','TEST:FP','4','uploaded-file.1')),
          'contexts':[{'context':asdict(MarketContext('footprint-minutes','TEST:FP','1','uploaded-file.1')),
                       'bars':'lower.json'}]})
    write('indicator.pine',INDICATOR)
    write('strategy.pine',STRATEGY)
    write('v5-rejected.pine','//@version=5\nindicator("Footprint version")\nf = request.footprint(2)\nplot(close)\n')
    write('duplicate-rejected.pine','//@version=6\nindicator("Two footprints")\na = request.footprint(2)\n'
                                  'b = request.footprint(3)\nplot(close)\n')
    integer = {'Buy imbalance','Sell imbalance','Rows'}
    outputs = [dict(title=title,type='int' if title in integer else 'float',
                    values=[a,b,None,None] if title in integer else [float(a),float(b),None,None])
               for title,a,b in OUTPUTS]
    outputs.append(dict(title='Missing price',type='int',values=[1,1,1,1]))
    common = dict(bars='primary-ohlcv.json',market_input='primary.json',context_inputs='contexts.json',
                  context_market_inputs=True)
    write('primary-ohlcv.json',primary)
    write('cases.json',dict(schema_version='openpine.conformance.cases.1',implementation_profile_id='openpine.historical-bars.1',
        rule_refs=[],assertion_refs=[],oracle={'kind':'independent_manual_expectations','external_pine_execution':False,
                'basis':'Manual candle-direction, price-bin sums, VA ties, exact diagonal thresholds and incomplete coverage.'},
        cases=[
            dict(case_id='v6-all-footprint-operations',source='indicator.pine',language_version=6,**common,
                 expected=dict(status='executed',title=TITLE,shorttitle='',overlay=False,observation_count=4,
                               qualifiers=['series']*len(outputs),outputs=outputs)),
            dict(case_id='v5-footprint-rejected',source='v5-rejected.pine',language_version=5,**common,
                 expected=dict(status='rejected',category='LANGUAGE_INVALID',code='SIGNATURE_UNAVAILABLE')),
            dict(case_id='v6-duplicate-footprint-rejected',source='duplicate-rejected.pine',language_version=6,**common,
                 expected=dict(status='rejected',category='PROFILE_UNCOVERED',code='FOOTPRINT_REQUEST_LIMIT')),
        ]))
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    check = parser.parse_args().check
    for name,content in fixture_files().items():
        path = ROOT/name
        if check:
            assert path.read_bytes() == content,name
        else:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(content)
    print('Footprint fixtures verified.')


if __name__ == '__main__':
    main()
