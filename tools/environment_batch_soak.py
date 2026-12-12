"""Check calendar, settings, strings and plots across a mid-bar restart."""
import argparse
import json
from pathlib import Path

from packages.contracts.wire import atomic_json
from tools.lower_events_soak import run as event_run


def source(count):
    return f'''//@version=6
indicator("Environment replay")
delta = input.int(2, "Delta")
[prices, highs, events] = request.security_lower_tf("TEST:LOWER", "1", [close,high,close>16], calc_bars_count={count})
plot(array.sum(prices)+delta)
plot(minute(time,"UTC"))
plot(int(str.tonumber(str.tostring(array.size(highs)))))
plot(array.get(events,0) ? 1 : 0, color=color.rgb(20,40,60))
'''


def expected(index):
    # Four successive closes starting at 4*(index % 8)+1, on a four-minute chart.
    return (16. * (index % 8) + 12., (index * 4) % 60, 4, int(index % 8 >= 4))


def run(directory, count):
    report = event_run(directory, count, program_source=source(count), expected_factory=expected)
    report.update(schema_version='openpine.environment-batch-soak.1',
                  oracle='Adjusted sum, UTC minute, size round trip and threshold.')
    atomic_json(Path(directory) / 'report.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--lower-candles', type=int, default=800000)
    args = parser.parse_args()
    print(json.dumps(run(args.directory, args.lower_candles)))
