"""Publish hand-calculated synthetic request scenarios and their pinned OHLC inputs."""

import argparse
from dataclasses import asdict

from packages.contracts.contexts import MarketContext
from packages.contracts.wire import canonical
from tools.specification import ROOT

DIRECTORY = 'conformance/synthetic-tickers'
CASES = DIRECTORY + '/cases.json'
TITLE = 'Confirmed synthetic tickers'
CLOSES = (10, 13, 16, 15, 12, 9, 8, 13, 16, 12, 7, 14)
RENKO = (None, 12, 16, 16, 12, 10, 8, 12, 16, 12, 8, 14)
RENKO_GAPS = (None, 12, 16, None, 12, 10, 8, 12, 16, 12, 8, 14)
LINE_BREAK = (None, 13, 16, 16, 16, 9, 8, 8, 16, 16, 7, 7)
KAGI = (None, None, None, None, 16, 16, 16, 8, 8, 16, 16, 7)
POINT_FIGURE = (None, None, None, None, 16, 16, 16, 8, 8, 16, 16, 8)
OUTPUTS = {'Renko': RENKO, 'Line Break': LINE_BREAK, 'Kagi': KAGI,
           'Point and Figure': POINT_FIGURE, 'Renko gaps': RENKO_GAPS}


def source(version):
    declaration, security = ('study', 'security') if version < 5 else ('indicator', 'request.security')
    prefix = '' if version < 5 else 'ticker.'
    symbol = '"TEST:A"'
    extra = ', "close"' if version <= 2 else ', "low"' if version == 3 else ''
    gap = 'true' if version < 3 else 'gaps=barmerge.gaps_on'
    return f'''//@version={version}
{declaration}("{TITLE}")
r = {prefix}renko({symbol}{extra}, "Traditional", 2)
l = {prefix}linebreak({symbol}{extra}, 2)
k = {prefix}kagi({symbol}{extra}, 3)
p = {prefix}pointfigure({symbol}, "close", "Traditional", 2, 2)
plot({security}(r, "1", close), "Renko")
plot({security}(l, "1", close), "Line Break")
plot({security}(k, "1", close), "Kagi")
plot({security}(p, "1", close), "Point and Figure")
plot({security}(r, "1", close, {gap}), "Renko gaps")
'''


DYNAMIC = f'''//@version=6
indicator("{TITLE}")
alternate = bar_index % 2 == 1
name = alternate ? "B" : "A"
market = ticker.new("TEST", name)
ha = ticker.heikinashi(market)
size = alternate ? 4 : 2
r = ticker.renko(market, "Traditional", size)
l = ticker.linebreak(market, alternate ? 3 : 2)
k = ticker.kagi(market, alternate ? 4 : 3)
styled = ticker.kagi(market, alternate ? 4 : 3, "Traditional")
p = ticker.pointfigure(market, "close", "Traditional", size, 2)
copied = ticker.inherit(r, "TEST:A")
plot(request.security(market, "1", close), "New")
plot(request.security(ha, "1", close), "HA")
plot(request.security(ticker.standard(ha), "1", close), "Standard")
plot(request.security(ticker.modify(r), "1", close), "Modify")
plot(request.security(copied, "1", close), "Inherit")
plot(request.security(l, "1", close), "Line Break")
plot(request.security(k, "1", close), "Kagi")
plot(request.security(styled, "1", close), "Kagi styled")
plot(request.security(p, "1", close), "Point and Figure")
'''

STRATEGY = f'''//@version=6
strategy("{TITLE}", default_qty_type=strategy.fixed, initial_capital=1000)
synthetic = request.security(ticker.renko("TEST:A", "Traditional", 2), "1", close)
if bar_index == 1 and synthetic == 12
    strategy.entry("Long", strategy.long, qty=1)
plot(synthetic, "Renko")
'''


def dataset(symbol, interval='1'):
    extra = 100 if symbol == 'B' else 0
    if interval == '1':
        rows = [(index, close - 1, close + 1, close - 1, close)
                for index, close in enumerate(CLOSES)]
    else:
        rows = [(i, CLOSES[i] - 1, max(CLOSES[i:i+2]) + 1, min(CLOSES[i:i+2]) - 1, CLOSES[i+1])
                for i in range(0, len(CLOSES), 2)]
    bars = [dict(time=i*60000, open=o+extra, high=h+extra, low=l+extra, close=c+extra, volume=1)
            for i, o, h, l, c in rows]
    return dict(schema_version='openpine.historical-bars.2', context_id=f'market-{symbol}-{interval}',
                symbol=f'TEST:{symbol}', timeframe=interval, bars=bars)


def context(data):
    return asdict(MarketContext(data['context_id'], data['symbol'], data['timeframe'], 'uploaded-file.1'))


def fixtures():
    primary, alternate, two_minute = dataset('A'), dataset('B'), dataset('A', '2')
    files, cases = {}, []

    def save(name, value):
        files[f'{DIRECTORY}/{name}'] = value.encode('utf8') if isinstance(value, str) else canonical(value) + b'\n'

    def case(name, version, text, outputs, *, bars='bars.json', contexts=None, **extra):
        save(f'{name}.pine', text)
        count = len(next(iter(outputs.values())))
        row = dict(case_id=name, source=f'{name}.pine', bars=bars, language_version=version,
                   expected=dict(status='executed', title=TITLE, shorttitle='', overlay=False,
                                 observation_count=count, qualifiers=['series']*len(outputs),
                                 outputs=[dict(title=label, type='int' if label=='Brick index' else 'float',
                                               values=list(values) if label=='Brick index' else
                                               [None if value is None else float(value) for value in values])
                                          for label, values in outputs.items()], **extra))
        if contexts:
            row['context_inputs'] = contexts
        cases.append(row)

    save('bars.json', primary)
    save('alternate.json', alternate)
    save('two-minute.json', two_minute)
    for name, main, other, path in (
            ('dynamic-inputs.json',primary,alternate,'alternate.json'),
            ('lower-inputs.json',two_minute,primary,'bars.json'),
            ('higher-inputs.json',primary,two_minute,'two-minute.json')):
        save(name, dict(schema_version='openpine.context-inputs.1', primary_context=context(main),
                        contexts=[dict(context=context(other), bars=path)]))
    for version in range(1,7):
        # v1/v2 use lookahead_on. The first brick of the candle is at
        # millisecond zero. Later bricks become visible at the next boundary.
        first = (None, 12, 14, 16, 12, 10, 8, 12, 14, 12, 10, 12)
        outputs = dict(OUTPUTS, Renko=first, **{'Renko gaps': first}) if version < 3 else OUTPUTS
        case(f'v{version}-constructors', version, source(version), outputs)
    for version in (1,2):
        symbol = '"TEST:A"' if version == 1 else 'tickerid'
        script = f'//@version={version}\nstudy("{TITLE}")\na=heikenashi({symbol})\nplot(security(a,"1",close),"HA")\n'
        case(f'v{version}-archived-ha', version, script, {'HA': tuple(c-0.25 for c in CLOSES)})
    # With 4-point boxes, the 114 tip holds. The lowest close is 107,
    # one point short of the two-box reversal.
    dynamic = {
        'New': (10,113,16,115,12,109,8,113,16,112,7,114),
        'HA': (9.75,112.75,15.75,114.75,11.75,108.75,7.75,112.75,15.75,111.75,6.75,113.75),
        'Standard': (10,113,16,115,12,109,8,113,16,112,7,114),
        # Size four starts at 112 (B) or 12 (A). The first completed
        # brick reaches 116, then the opposite thresholds are 108 and 116.
        'Modify': (None,None,16,116,12,116,8,108,16,116,8,108),
        'Inherit': (None,None,16,16,12,16,8,8,16,16,8,8),
        'Line Break': (None,113,16,116,16,109,8,108,16,108,7,114),
        'Kagi': (None,None,None,None,16,116,16,108,8,116,16,107),
        'Kagi styled': (None,None,None,None,16,116,16,108,8,116,16,107),
        'Point and Figure': (None,None,None,None,16,None,16,116,8,108,16,116),
    }
    case('v6-series-routes', 6, DYNAMIC, dynamic, contexts='dynamic-inputs.json')
    lower = f'''//@version=6
indicator("{TITLE}")
r=ticker.renko("TEST:A","Traditional",2)
plot(request.security(r,"1",close[1]),"Previous brick")
plot(request.security(r,"1",bar_index),"Brick index")
'''
    case('v6-lower-clock', 6, lower, {'Previous brick': (None,14,12,8,16,12),
                                    'Brick index': (0,2,4,6,9,13)},
         bars='two-minute.json', contexts='lower-inputs.json')
    higher = f'''//@version=6
indicator("{TITLE}")
r=ticker.renko("TEST:A","Traditional",2)
plot(request.security(r,"2",close,lookahead=barmerge.lookahead_on),"Confirmed")
plot(request.security(r,"2",close,gaps=barmerge.gaps_on),"Gaps")
'''
    case('v6-no-early-visibility', 6, higher, {
        # First close 13 anchors at 14. The next 15 stays inside a box.
        # Close 9 confirms 10, and only the final 14 confirms a reversal.
        'Confirmed': (None,None,None,None,None,10,10,10,10,10,10,14),
        'Gaps': (None,None,None,None,None,10,None,None,None,None,None,14)},
         contexts='higher-inputs.json')
    save('strategy.pine', STRATEGY)
    save('cases.json', dict(schema_version='openpine.conformance.cases.1',
         implementation_profile_id='openpine.historical-bars.1', rule_refs=[], assertion_refs=[], cases=cases,
         oracle=dict(kind='independent_manual_expectations', external_pine_execution=False,
                     basis='Hand-derived close paths, reversals, finite routes and chart/source clock boundaries.')))
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    check = parser.parse_args().check
    for name, content in fixtures().items():
        path = ROOT / name
        if check:
            assert path.read_bytes() == content, name
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
    print('Synthetic ticker fixtures verified.')


if __name__ == '__main__':
    main()
