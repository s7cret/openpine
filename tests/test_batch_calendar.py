"""Independent leap-day, session and symbol witnesses for the 156 archived rows."""
from dataclasses import replace
from itertools import batched
import unittest

from packages.contracts import HistoricalBar, HistoricalData, HISTORICAL_PROFILE_ID, OpenPineError
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from packages.runtime.time_format import load_zone, zone_names
from tools.environment_batch import family
from tools.environment_fixtures import source


THURSDAY = 1709164800000  # 29 February 2024 00:00 UTC
FRIDAY = 1709251200000
PARTS = {
    'year': (2024, 2024), 'month': (2, 3), 'dayofmonth': (29, 1),
    'dayofweek': (5, 6), 'hour': (0, 0), 'minute': (0, 0),
    'second': (17, 17), 'weekofyear': (9, 9),
}


def example(version, row, named):
    name = row['name']
    keys = [p['name'] for p in row['parameters']]
    series = row['result_type_spellings'] in (['series string'], ['series int'])

    def call(args):
        if named:
            args = [f'{k}={a}' for k, a in reversed(list(zip(keys[:len(args)], args, strict=True)))]
        return f'{name}({",".join(args)})'

    def equals(args, expected):
        return f'{call(args)} == \'{expected}\' ? 1 : 0', (0 if series else 1, 1)

    if name in PARTS:
        args = ['time + 17000']
        expected = PARTS[name]
        if 'timezone' in keys:
            args.append('"Asia/Kathmandu"')
            expected = {'hour': (5, 5), 'minute': (45, 45)}.get(name, expected)
        return call(args), expected
    if name in ('time', 'time_close'):
        values = dict(x='"1"', y='"24x7"', timeframe='"1"', resolution='"1"', session='"24x7"',
                      timezone='"UTC"', bars_back='1', timeframe_bars_back='0')
        delta = 60_000 if name == 'time_close' else 0
        expected = (None, THURSDAY + delta) if version >= 5 else (THURSDAY + delta, FRIDAY + delta)
        return call([values[k] for k in keys]), expected
    if name == 'timestamp':
        if keys == ['dateString']:
            date = '"2024-02-29"' if not series else 'bar_index == 0 ? "2024-02-29" : "2024-03-01"'
            return call([date]), (THURSDAY, FRIDAY if series else THURSDAY)
        args = ['2024', '2', '29', '0', '0', 'bar_index' if series else '0']
        if version == 2:
            args.pop()
        if version == 3:
            keys[:] = keys[:6]
        if version == 4:
            keys[:] = keys[1:7]
        zoned = 'timezone' in keys
        if zoned:
            args.insert(0, '"UTC-04:00"')
        start = THURSDAY + (14_400_000 if zoned else 0)
        return call(args), (start, start + (1000 if series else 0))
    if name == 'timeframe.change':
        return call(['"W"']) + ' ? 1 : 0', (1, 0)
    if name == 'timeframe.in_seconds':
        return (call(['bar_index == 0 ? "S" : "2W"']), (1, 1209600)) if series else (call(['"2W"']), (1209600,)*2)
    if name == 'timeframe.from_seconds':
        return equals(['60 + bar_index' if series else '61'], '2')

    symbol = 'bar_index == 0 ? "X:A" : "Y:B"' if series else '"Y:B"'
    kind = name.split('.')[-1]
    if name.startswith('syminfo.'):
        return equals([symbol], 'Y' if kind == 'prefix' else 'B')
    if kind in ('heikinashi', 'heikenashi'):
        return equals([symbol], '@openpine/heikin-ashi Y:B')
    if kind in ('new', 'tickerid'):
        return equals(['"Y"', 'bar_index == 0 ? "A" : "B"' if series else '"B"'], 'Y:B')
    if kind == 'modify':
        return equals([symbol], 'Y:B')
    if kind == 'standard':
        return equals([f'ticker.heikinashi({symbol})'], 'Y:B')
    if kind == 'inherit':
        return equals(['ticker.heikinashi("X:A")', symbol], '@openpine/heikin-ashi Y:B')
    args = {
        'renko': [symbol, '"Traditional"', '2'],
        'kagi': [symbol, '2'],
        'linebreak': [symbol, '3'],
        'pointfigure': [symbol, '"close"', '"Traditional"', '2', '3'],
    }[kind]
    if version <= 3 and kind != 'pointfigure':
        args.insert(1, '"close"')
    elif kind == 'kagi' and 'style' in keys:
        args.append('"Traditional"')
    elif kind == 'renko' and version >= 5:
        args.extend(['false', '"Close"'])
    size = '1.0' if kind == 'linebreak' else '2.0'
    reversal = 3 if kind in ('linebreak', 'pointfigure') else 1
    return equals(args, f'@openpine/synthetic ["Y:B","{kind}","close","Traditional",{size},{reversal},false]')


class BatchCalendarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = Session(profile_id=HISTORICAL_PROFILE_ID)
        cls.data = HistoricalData('leap', 'TEST:ABC', '1',
                                  (HistoricalBar(THURSDAY, 1.), HistoricalBar(FRIDAY, 2.)))

    def saved(self, version, body):
        return import_program(export_program(self.session.compile(source(version, body))))

    def test_pinned_overloads_after_saved_ir(self):
        for version, count in enumerate((14, 17, 16, 17, 45, 47), 1):
            rows = [r for r in self.session.snapshot.references[version]['entries']
                    if family(version, r) in ('calendar', 'ticker')]
            self.assertEqual(len(rows), count)
            for named in range(1 + (version >= 3)):
                for batch in batched(rows, 16):
                    with self.subTest(version=version, named=named, start=batch[0]['name']):
                        samples = [example(version, row, named) for row in batch]
                        body = '\n'.join(f'plot({expr})' for expr, _ in samples)
                        program = self.saved(version, body)
                        outputs = self.session.execute(program, data=self.data).outputs
                        for row, output, (expr, expected) in zip(batch, outputs, samples, strict=True):
                            self.assertEqual(output.values, expected, expr)
                            if version >= 5:
                                qualifier = row['result_type_spellings'][0].split()[0]
                                self.assertEqual(output.value_type.qualifier, qualifier, expr)

    def test_calendar_defaults_and_signed_epoch(self):
        for version in range(4, 7):
            program = self.saved(version, 'plot(timestamp(1969,12,31))\nplot(year(-1))\n'
                                 'plot(dayofmonth(timestamp(2024,3,1) - 1))\n'
                                 'plot(timestamp(1970,1,1,second=5))')
            outputs = self.session.execute(program, data=self.data).outputs
            self.assertEqual([o.values for o in outputs], [(-86400000,)*2, (1969,)*2, (29,)*2, (5000,)*2])
            self.assertEqual([o.value_type.qualifier for o in outputs], ['simple','series','series','simple'])

    def test_pinned_zone_names_and_calendar_limits(self):
        names = zone_names()
        self.assertTrue({'America/New_York', 'Australia/Lord_Howe', 'Asia/Kathmandu'} <= names)
        for name in names:
            self.assertIsNotNone(load_zone(name))
        for version in (4, 5, 6):
            program = self.saved(version, 'plot(year(-62135596800000))\nplot(year(253402300799999))\n'
                                 'plot(dayofmonth(time, bar_index == 0 ? "UTC-05" : "UTC+05:30"))')
            outputs = self.session.execute(program, data=self.data).outputs
            self.assertEqual([o.values for o in outputs], [(1, 1), (9999, 9999), (28, 1)])

    def test_transformed_and_unqualified_symbols(self):
        for version in (5, 6):
            program = self.saved(version, 's = ticker.renko("EX:XYZ", "Traditional", 2)\n'
                                 'plot(syminfo.prefix(s) == "EX" ? 1 : 0)\n'
                                 'plot(syminfo.ticker(s) == "XYZ" ? 1 : 0)\n'
                                 'plot(ticker.standard(s) == "EX:XYZ" ? 1 : 0)\n'
                                 'plot(syminfo.prefix("XYZ") == "" ? 1 : 0)\n'
                                 'plot(syminfo.ticker("XYZ") == "XYZ" ? 1 : 0)')
            outputs = self.session.execute(program, data=self.data).outputs
            self.assertEqual([o.values for o in outputs], [(1, 1)] * 5)

    def test_market_defaults_and_dynamic_session(self):
        for version in (5, 6):
            program = self.saved(version,
                'plot(ticker.standard() == "TEST:ABC" ? 1 : 0)\nplot(timeframe.in_seconds())\n'
                'plot(time_close(bar_index == 0 ? "2" : "4", bar_index == 0 ? "2359-0005" : "0000-0003", '
                'bar_index == 0 ? "UTC" : "GMT", bars_back=0))')
            outputs = self.session.execute(program, data=self.data).outputs
            self.assertEqual([o.values for o in outputs], [(1, 1), (60, 60), (THURSDAY+60000, FRIDAY+180000)])

    def test_numeric_timestamp_default_cannot_be_forged(self):
        program = self.saved(6, 'plot(timestamp(2024,2,29))')
        plot = program.statements[-1]
        arg, *others = plot.arguments
        call = arg.expression
        hour = call.arguments[3]
        forged = replace(hour, expression=replace(hour.expression, value=9))
        invalid = replace(call, arguments=(*call.arguments[:3], forged, *call.arguments[4:]))
        plot = replace(plot, arguments=(replace(arg, expression=invalid), *others))
        with self.assertRaises(OpenPineError) as caught:
            self.session.validate_program(replace(program, statements=(*program.statements[:-1], plot)))
        self.assertEqual(caught.exception.diagnostic.code, 'IR_CALENDAR_DEFAULT')
