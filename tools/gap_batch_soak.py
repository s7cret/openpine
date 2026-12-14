"""Check position and collection state across a mid-bar restart."""
import argparse
import json
from pathlib import Path

from packages.contracts.wire import atomic_json
from tools.lower_events_soak import run as event_run


def source(count):
    return f'''//@version=6
strategy("Gap replay", default_qty_type=strategy.fixed, initial_capital=1000,max_bars_back=32)
window=input.int({count},"Window")
lots = input.int(1, "Lots")
cap = math.min(lots+5, lots+1)
[prices, highs, events] = request.security_lower_tf("TEST:LOWER", "1", [close,high,close>16], calc_bars_count=window)
var totals = map.new<string,float>()
var samples = matrix.new<float>(1,2,0.)
samples.set(0,0,samples.get(0,1))
samples.set(0,1,array.sum(prices))
totals.put("last",samples.get(0,1))
sym = ticker.modify("TEST:LOWER",session=session.regular)
key = array.get(events,0) or ticker.standard(sym)!="TEST:LOWER" ? "upper" : "lower"
if bar_index == 0
    strategy.entry(key,strategy.long,qty=cap)
if bar_index == {count // 8}
    strategy.close("lower",alert_message=str.tostring(close[1]))
plot(array.includes(prices,array.get(prices,1)) ? math.abs(totals.get("last")) : na)
plot(str.match("Ω","(?iu)ω") == "Ω" ? samples.get(0,0) : na)
plot(array.binary_search(highs,array.get(highs,2)))
plot(strategy.position_size, color=color.rgb(20,40,60))
'''


def expected(index, midpoint):
    # The next open fills each order. The position crosses the restart boundary.
    current = 16. * (index % 8) + 10.
    previous = 16. * ((index - 1) % 8) + 10. if index else 0.
    return (current, previous, 2, 2. if 0 < index <= midpoint else 0.)


def run(directory, count):
    report = event_run(directory, count, program_source=source(count), expected_factory=lambda i: expected(i, count // 8))
    report.update(schema_version='openpine.gap-batch-soak.1',
                  oracle='Launch-time window, ticker normalization, collection membership, absolute value, computed quantity, Unicode pattern, current and previous sums, binary search position and next-open fills.')
    atomic_json(Path(directory) / 'report.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--lower-candles', type=int, default=800000)
    args = parser.parse_args()
    print(json.dumps(run(args.directory, args.lower_candles)))
