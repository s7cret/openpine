"""Round-trip all 47 data signatures against independent market observations."""
from decimal import Decimal
from math import nextafter, inf
import re
import unittest

from packages.contracts import HISTORICAL_PROFILE_ID, OpenPineError
from packages.contracts.context_ir import ir_nodes
from packages.contracts.footprint import SIGNATURES
from packages.contracts.model import CallIR
from packages.contracts.wire import read_json
from packages.execution.artifacts import export_program, import_program
from packages.execution.session import Session
from packages.marketdata import read_bars
from packages.runtime.footprint import aggregate, bin_index
from tools.conformance import context_inputs, run_cases
from tools.specification import ROOT
from tools.trading_batch import family


class SavedSession(Session):
    def compile(self, source, source_name='<source>', *, libraries=None):
        program = import_program(export_program(super().compile(source, source_name, libraries=libraries)))
        self.last = program
        return program


class TradingDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = SavedSession(profile_id=HISTORICAL_PROFILE_ID)

    def test_pinned_requests_and_object_readers(self):
        session = self.session
        expected = [(v, r['name']) for v in range(1, 7) for r in session.snapshot.references[v]['entries']
                    if family(v, r) == 'data']
        observed = []
        for v in range(1, 7):
            cases = [('contexts', '-close', ['security'])]
            if v >= 4:
                cases.extend([('corporate-actions', '', ['dividends', 'splits']),
                              ('financial', '-total_revenue-fq', ['financial']),
                              ('earnings', '', ['earnings']),
                              ('library-archives', '-historical-archive', ['quandl', 'seed'] if v >= 5 else ['quandl'])])
            if v >= 5:
                cases.extend([('lower-tf', '-sum', ['security_lower_tf']),
                              ('currency-rates', '', ['currency_rate']), ('economic-data', '', ['economic'])])
            if v == 6:
                cases.append(('footprint', '-all-footprint-operations', list(SIGNATURES)))
            for folder, suffix, names in cases:
                case_id = f'v{v}{suffix}'
                with self.subTest(version=v, folder=folder):
                    path = ROOT / 'conformance' / folder / 'cases.json'
                    result = run_cases(session, cases_path=path, case_ids=[case_id])
                    record, = result['results']
                    self.assertTrue(record['passed'], record)
                    self.assertEqual(record['observed']['status'], 'executed')
                    self.assertEqual(session.last.identity.language_version, v)
                    if folder == 'footprint':
                        ops = {node.operation for node in ir_nodes(session.last.statements) if isinstance(node, CallIR)}
                        self.assertTrue(set(names) <= ops, set(names) - ops)
                    else:
                        case = next(row for row in read_json(path)['cases'] if row['case_id'] == case_id)
                        text = (path.parent / case['source']).read_text('utf8')
                        names = [('request.' if v >= 5 else '') + name for name in names]
                        for name in names:
                            self.assertRegex(text, rf'(?<![\w.]){re.escape(name)}\(')
                    observed.extend((v, name) for name in names)
        self.assertEqual(len(expected), 47)
        self.assertCountEqual(observed, expected)

    def test_readback_of_fractional_tick_edges(self):
        # The nearest binary64 price rounds down in decimal notation.
        width = Decimal('0.12345678')
        index = 1000000013
        price = float(width * index)
        self.assertEqual(bin_index(price, width), index)
        self.assertEqual(bin_index(nextafter(price, -inf), width), index - 1)
        self.assertEqual(bin_index(-price, width), -index)
        first = nextafter(price, -inf)
        rows = aggregate(((first, first, first, 0., 0), (price, price, price, 3., 0)), str(width), 1, 70, 300)[1]
        self.assertEqual([r[2] for r in rows], [0., 3.])
        self.assertEqual(rows[1][4], price)

    def test_extended_metrics_and_publication_clock(self):
        for version in (5, 6):
            header = f'//@version={version}\nindicator("Reports")\n'
            for folder, fields in (
                ('financial', ('NET_INCOME', 'EBIT', 'EBITDA', 'TOTAL_OPER_EXPENSE', 'EARNINGS_PER_SHARE_DILUTED')),
                ('economic-data', ('GDPYY', 'UR', 'INTR')),
            ):
                directory = ROOT / 'conformance' / folder
                data = read_json(directory/'events.json')
                template = data['streams'][0]
                data['streams'] = []
                source = header + 'periodCode="FQ"\ncountry="US"\n'
                for i, field in enumerate(fields):
                    item = dict(template, events=[dict(template['events'][0], value=i-2)])
                    source += f'field{i}="{field}"\n'
                    if folder == 'financial':
                        item.update(financial_id=field, unit='money_per_share' if i == 4 else 'money')
                        source += f'plot(request.financial("TEST:B",field{i},periodCode))\n'
                    else:
                        item.update(field=field, unit='percent')
                        source += f'plot(request.economic(country,field{i}))\n'
                    data['streams'].append(item)
                bars = read_bars(directory/'bars.json')
                outputs = self.session.execute(self.session.compile(source), data=bars, corporate_actions=data).outputs
                missing, length = (2, 30) if folder == 'financial' else (4, 8)
                self.assertEqual([o.values for o in outputs],
                                 [(None,)*missing + (float(i-2),)*(length-missing) for i in range(len(fields))])

    def test_constant_aliases_and_dynamic_rejection(self):
        for v in (5, 6):
            header = f'//@version={v}\nindicator("Options")\nlimit=4\nsize=limit\nskip=false\n'
            lower = ROOT/'conformance/lower-tf'
            script = header + ('a=request.security_lower_tf("TEST:LOWER","1",close,'
                               'ignore_invalid_timeframe=skip,calc_bars_count=size*2-4)\nplot(array.sum(a))')
            case = next(row for row in read_json(lower/'cases.json')['cases'] if row['case_id'] == f'v{v}-sum')
            result = self.session.execute(self.session.compile(script), data=read_bars(lower/case['bars']),
                                          **context_inputs(lower/case['context_inputs']))
            self.assertEqual(result.outputs[0].values[-1], 58.)
            for expr in ('request.security("TEST:A","60",close,ignore_invalid_symbol=skip,calc_bars_count=size+1)',
                         'request.seed("seed_"+"demo","FEED",close,calc_bars_count=size*2)',
                         'request.quandl("ARCHIVE/"+"TEST",index=limit-1)',
                         'request.dividends("TEST:A",ignore_invalid_symbol=skip)',
                         'request.currency_rate("USD","EUR",ignore_invalid_currency=skip)'):
                with self.subTest(version=v, expression=expr):
                    self.session.validate_program(self.session.compile(header + f'plot({expr})'))
            self.session.validate_program(self.session.compile(header+'dynamic=close>0 ? "NET_INCOME" : "EBIT"\n'
                                     'plot(request.financial("TEST:B", dynamic, "FQ"))'))
            with self.assertRaises(OpenPineError):
                self.session.compile(header+'plot(request.financial("TEST:B",close,"FQ"))')
