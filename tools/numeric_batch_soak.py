"""Cross the 32-argument and float precision boundaries in a restarted replay."""
import argparse
import json
from pathlib import Path

from packages.contracts.wire import atomic_json
from tools.lower_events_soak import run as event_run


def source(count):
    # The final argument is the only one that can win. The neighbouring int64
    # levels would coincide if either operand were rounded to binary64.
    tail = ','.join(['0'] * 32 + ['close'])
    return f'''//@version=6
indicator("Numeric replay")
measure() =>
    bound = math.max({tail})
    total = math.sum(bound, bar_index % 4 + 1)
    level = 9007199254740992
    tick = level + (close > 16 ? 1 : 0)
    [bound, total, ta.crossover(tick, level)]
[prices, totals, events] = request.security_lower_tf("TEST:LOWER", "1", measure(), calc_bars_count={count})
plot(array.sum(prices))
plot(array.avg(totals))
plot(array.indexof(prices, array.get(prices, 3)))
plot(array.get(events, 0) ? 1 : 0)
'''


def expected(index):
    # Each parent owns four successive prices b+1..b+4. Prefixes have
    # lengths 1..4 and average (10*b + 20) / 4. Only 16 -> 17 crosses.
    group = index % 8
    return (16. * group + 10., 10. * group + 5., 3, int(group == 4))


def run(directory, count):
    report = event_run(directory, count, program_source=source(count), expected_factory=expected)
    report.update(schema_version='openpine.numeric-batch-soak.1',
                  oracle='Four-price sums, average of four prefixes, last position and exact int64 crossover.')
    atomic_json(Path(directory) / 'report.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--lower-candles', type=int, default=800000)
    args = parser.parse_args()
    print(json.dumps(run(args.directory, args.lower_candles)))
