"""Keep Pine availability, admitted overloads and fixture expectations distinct."""
import unittest

from tools.semantic_matrix import matrix
from tools.specification import load_snapshot


class SemanticMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.availability = matrix()

    def test_wiki_evidence_is_separate_and_exhaustive(self):
        from tools.wiki_review import verify, summary
        evidence = verify()
        self.assertEqual(len(evidence), 2046)
        self.assertTrue(all('implementation' not in row for row in evidence.values()))
        self.assertTrue(evidence[6, 'request.security', '0']['observed'])
        self.assertFalse(evidence[6, 'array.get', '0']['observed'])
        self.assertIn('CONFLICT 2', summary(self.rows))
        self.assertEqual({(v,n,o) for v,rows in self.rows.items() for n,o,status,_ in rows
                          if status=='FULL' and evidence[v,n,o]['conflict']},
                         {(5,'bool','0'),(6,'bool','0')})
        self.assertEqual(sum(r['conflict'] for r in evidence.values()),4)
        with self.assertRaises(ValueError):
            summary({6: self.rows[6]})

    def test_remainder_covers_exact_baseline_and_conflicts(self):
        from collections import Counter
        from tools.specification import ROOT, read_json, value_sha
        releases = ROOT/'spec/reviews'
        prior = read_json(releases/'pine-review-20261214.1/review.json')['entries']
        current = read_json(releases/'pine-review-20261214.2/review.json')['entries']
        conflicts = {k for k,r in prior.items() if r['conflict']}
        remaining = {k for k,r in current.items() if r['conflict']}
        self.assertEqual(len(conflicts),31)
        self.assertEqual(len(remaining),6)
        self.assertEqual({k for k in prior if prior[k]!=current[k]},conflicts-remaining)
        self.assertTrue(all(any(x['rule'].startswith('resolved.') for x in current[k]['rules'])
                            for k in conflicts-remaining))
        latest = read_json(releases/'pine-review-20261216.1/review.json')['entries']
        open_conflicts = {k for k, r in latest.items() if r['conflict']}
        self.assertEqual(open_conflicts, remaining - {
            f'primary:v{v}:functions:matrix.rank:overload:0' for v in (5, 6)})
        inventory = set(conflicts)
        outcomes = Counter()
        for v,ref in load_snapshot().references.items():
            decisions = {(n,o):(s,t) for n,o,s,t in self.rows[v]}
            for e in ref['entries']:
                if e['category']!='functions':
                    continue
                key = e['entry_id']
                status,detail = decisions[e['name'],key.partition(':overload:')[2] or '—']
                if 'REMAINDER_' in detail and status!='MISSING':
                    inventory.add(key)
                    outcomes[status] += 1
                if status=='PARTIAL':
                    self.assertIn('REMAINDER_',detail)
                if key in open_conflicts:
                    cast = key in {f'primary:v{i}:functions:bool:overload:0' for i in (5, 6)}
                    self.assertEqual(status,'FULL' if cast else 'PARTIAL')
                    if cast:
                        self.assertIn('[Desktop](DESKTOP_34.md)',detail)
        self.assertEqual(value_sha(sorted(inventory)),
                         '24cef14caf91e44549555d6c3e4de36e85a49665485749cabefdb1b8949c3e98')
        self.assertEqual(outcomes,dict(FULL=109,PARTIAL=21))

    def test_archive_review_preserves_all_source_signatures_and_scopes(self):
        from collections import Counter
        from tools.historical_review import BASELINE
        from tools.specification import ROOT, read_json, value_sha
        releases = ROOT / 'spec/reviews'
        previous = read_json(releases / 'pine-review-20261214.2/review.json')['entries']
        current = read_json(releases / 'pine-review-20261215.6/review.json')['entries']
        self.assertEqual(previous.keys(), current.keys())
        for field in ('source_record_sha256', 'signature_sha256'):
            self.assertEqual([previous[k][field] for k in current], [r[field] for r in current.values()])
        latest = read_json(releases / 'pine-review-20261216.1/review.json')['entries']
        reviewed = {}
        for v, entries in self.rows.items():
            for name, suffix, status, detail in entries:
                if '[Сверка](HISTORICAL_' not in detail:
                    self.assertEqual(status, 'FULL')
                    continue
                key = (f'wiki:v{v}:functions:{name}' if v < 3 else
                       f'primary:v{v}:functions:{name}:overload:{suffix}')
                self.assertNotEqual(previous[key]['rules'], current[key]['rules'])
                if status == 'FULL':
                    self.assertTrue(v <= 2 or name == 'matrix.rank' or '[Desktop]' in detail)
                    self.assertNotIn('SPEC_GAP', detail)
                    self.assertEqual(latest[key]['conflict'], name == 'bool' and suffix == '0' and v in (5, 6))
                reviewed[key] = status
        self.assertEqual(value_sha(sorted(reviewed)), BASELINE)
        self.assertEqual(Counter(reviewed.values()), dict(FULL=67, PARTIAL=21))

    def test_contract_review_retains_inventory_and_untouched_external_cases(self):
        from collections import Counter
        from tools.contract_review import ADMITTED, DESKTOP
        from tools.remainder import REASONS
        from tools.specification import ROOT, read_json
        releases = ROOT / 'spec/reviews'
        previous = read_json(releases/'pine-review-20261215.6/review.json')['entries']
        latest = read_json(releases/'pine-review-20261216.1/review.json')['entries']
        self.assertEqual(previous.keys(), latest.keys())
        for field in ('source_record_sha256','signature_sha256'):
            self.assertEqual({k:r[field] for k,r in previous.items()}, {k:r[field] for k,r in latest.items()})
        changed = {k for k in previous if previous[k] != latest[k]}
        self.assertEqual(changed, {'wiki:v1:functions:plot','wiki:v2:functions:plot',
            'wiki:v2:functions:pivotlow','wiki:v2:functions:strategy.risk.max_drawdown',
            'wiki:v2:functions:strategy.risk.max_intraday_loss',
            'primary:v5:functions:matrix.rank:overload:0','primary:v6:functions:matrix.rank:overload:0'})
        counts, promoted, external = Counter(), set(), Counter()
        for v, entries in self.rows.items():
            for n, o, status, scope in entries:
                if '[Контракт]' not in scope:
                    self.assertEqual(status,'FULL')
                    continue
                if status == 'FULL':
                    promoted.add((v,n,o))
                    self.assertFalse(any(reason+' — ' in scope for reason in REASONS))
                    continue
                self.assertEqual(status,'PARTIAL')
                reason, = [r for r in REASONS if r+' — ' in scope]
                counts[reason] += 1
                if reason == 'TV_VERIFICATION' and v != 2:
                    external[n.removeprefix('ticker.')] += 1
        self.assertEqual(promoted, ADMITTED.keys() | DESKTOP.keys())
        self.assertEqual(len(promoted), 49)
        self.assertEqual(counts, dict(SPEC_GAP=2, SPEC_CONFLICT=2, DATA_DEPENDENCY=17))
        self.assertEqual(external, {})
        from tools.specification import value_sha
        subset = [(v,n,o) for v,entries in self.rows.items() for n,o,_,scope in entries
                  if '[Desktop](DESKTOP_34.md)' in scope]
        self.assertEqual(len(subset), 34)
        self.assertEqual(value_sha(sorted(subset)), '61392d91bb012d6abbc599356cc7b7ad52cd8c451acb1995350be0bc4d0ecc2a')

    def test_wiki_review_rejects_modified_payload(self):
        import tempfile
        from pathlib import Path
        from tools.wiki_review import ROOT, verify
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for path in ['spec/lock.json', 'spec/evidence.lock.json',
                         'spec/reviews/pine-review-20261216.1/manifest.json']:
                dest = root/path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes((ROOT/path).read_bytes())
            dest.with_name('review.json').write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError, 'payload'):
                verify(root)

    def test_environment_reviews_are_exact_and_explain_partial_verdicts(self):
        from tools.environment_batch import family
        snapshot = load_snapshot()
        for version, rows in self.rows.items():
            expected = set()
            for entry in snapshot.references[version]['entries']:
                if family(version, entry):
                    suffix = entry['entry_id'].partition(':overload:')[2]
                    expected.add((entry['name'], suffix or '—'))
            reviewed = {(name, overload) for name, overload, _, detail in rows
                        if 'ENVIRONMENT_BATCH.md' in detail}
            self.assertEqual(reviewed, expected)
            for name, overload, status, detail in rows:
                if (name, overload) not in reviewed:
                    continue
                self.assertIn(status, ('FULL', 'PARTIAL'))
                if status == 'PARTIAL':
                    reason, link, _ = detail.partition(' · [Проверка](ENVIRONMENT_BATCH.md)')
                    self.assertTrue(link and reason.strip(), (version, name, overload, detail))
                    self.assertNotIn('полный контракт не подтверждён', reason)

    def test_trading_reviews_have_exact_overload_ids_and_reasons(self):
        from tools.trading_batch import family
        snapshot = load_snapshot()
        for version, rows in self.rows.items():
            expected = {(r['name'], r['entry_id'].partition(':overload:')[2] or '—')
                        for r in snapshot.references[version]['entries'] if family(version, r)}
            selected = {(n, i) for n, i, _, detail in rows if 'TRADING_BATCH.md' in detail}
            self.assertEqual(selected, expected)
            for name, overload, status, detail in rows:
                if (name, overload) in selected:
                    self.assertIn(status, ('FULL', 'PARTIAL'))
                    self.assertNotIn('полный контракт не подтверждён', detail)
                    if status == 'PARTIAL':
                        reason = detail.partition(' · [Проверка](TRADING_BATCH.md)')[0].split(' · ')[-1]
                        self.assertTrue(reason and '](' not in reason, (version, name, overload, detail))

    def test_security_profile_does_not_admit_neighboring_requests(self):
        for version in (5,6):
            rows = {(name, overload):(status,detail) for name,overload,status,detail in self.rows[version]}
            status,detail = rows['request.security','0']
            self.assertEqual(status,'FULL')
            self.assertIn('ignore_invalid_symbol',detail)
            self.assertIn('calc_bars_count по фактическим свечам',detail)
            self.assertIn('пересчёт цен по закреплённой валютной паре',detail)
            lower_status,lower_detail=rows['request.security_lower_tf','0']
            self.assertEqual(lower_status,'FULL')
            self.assertIn('пересчёт цены на закрытии каждой младшей свечи',lower_detail)
            for description in (detail, lower_detail):
                self.assertIn('до 32 рынков', description)
                self.assertNotIn('symbol ограничен simple', description)
                self.assertNotIn('timeframe ограничен simple', description)
            self.assertEqual(rows['request.seed','0'][0],'FULL')
            self.assertIn('дневные закреплённые снимки',rows['request.seed','0'][1])

    def test_each_pinned_function_overload_has_a_row(self):
        snapshot = load_snapshot()
        for version, rows in self.rows.items():
            entries = [entry for entry in snapshot.references[version]['entries'] if entry['category'] == 'functions']
            self.assertEqual(len(rows), len(entries), version)
            self.assertEqual({row[0] for row in rows}, {entry['name'] for entry in entries}, version)

    def test_full_partial_missing_and_absence_are_distinct(self):
        self.assertEqual(self.availability['polyline.new'], {5, 6})
        self.assertEqual(self.availability['library'], {5, 6})
        missing = [(name, overload) for name, overload, status, _ in self.rows[1] if status == 'MISSING']
        self.assertEqual(missing, [])
        for version in (5, 6):
            rows = {(name, overload): (status, detail) for name, overload, status, detail in self.rows[version]}
            self.assertEqual(rows['chart.point.from_index', '0'][0], 'FULL')
            for overload in ('0', '1'):
                self.assertEqual(rows['line.new', overload][0], 'FULL')
                self.assertIn('DEPTH_BATCH.md', rows['line.new', overload][1])
            status, detail = rows['polyline.new', '0']
            self.assertEqual(status, 'FULL')
            self.assertIn('polyline.new_styled', detail)
            self.assertIn('ALL_BATCH.md', detail)
            for name in ('plot', 'bgcolor', 'plotshape', 'plotchar'):
                self.assertTrue(any(status == 'FULL' and 'force_overlay' not in detail
                    for (source, _), (status, detail) in rows.items() if source == name), name)
            self.assertEqual(rows['array.push', '0'][0], 'FULL')
            self.assertEqual(rows['array.from', '6'][0], 'FULL')  # Drawing IDs.
            self.assertEqual(rows['array.slice', '0'][0], 'FULL')
            self.assertEqual(rows['timestamp', '0'][0], 'FULL')  # Constant string overload.
            self.assertEqual(rows['input.price', '0'][0], 'FULL')
            self.assertEqual(rows['input.text_area', '0'][0], 'FULL')
            self.assertEqual(rows['library', '0'][0], 'FULL')
            self.assertIn('GAP_BATCH.md', rows['library', '0'][1])

    def test_arrows_are_admitted_across_versions_and_window_is_in_covered_slice(self):
        for version, rows in self.rows.items():
            for name in ('plotarrow','plotshape','plotchar'):
                (status, detail), = ((status, detail) for source,_,status,detail in rows if source==name)
                self.assertEqual(status,'FULL')
                self.assertIn(f'markers.{name}',detail)
                if version>=3:
                    self.assertNotIn('show_last',detail)

    def test_visual_ohlc_is_partial_in_all_versions(self):
        for version, rows in self.rows.items():
            for source in ('plotbar', 'plotcandle'):
                (status, detail), = ((status, detail) for name, _, status, detail in rows if name == source)
                self.assertEqual(status, 'FULL')
                self.assertIn(f'ohlc.{source}', detail)
                self.assertEqual('реконструирована' in detail, version == 2)

    def test_fill_maps_reference_handles_without_matching_the_gradient(self):
        for version, entries in self.rows.items():
            rows = {overload: (status, detail) for name, overload, status, detail in entries if name == 'fill'}
            if version < 5:
                (status, detail), = rows.values()
                self.assertEqual(status, 'FULL')
                self.assertIn('bands.fill_plot', detail)
                self.assertIn('bands.fill_hline', detail)
                if version>=3:
                    self.assertNotIn('show_last',detail)
            else:
                self.assertEqual(rows['0'][0], 'FULL')
                self.assertIn('bands.gradient_plot',rows['0'][1])
                self.assertNotIn('bands.gradient_hline',rows['0'][1])
                for overload, operation in (('1', 'bands.fill_hline'), ('2', 'bands.fill_plot')):
                    self.assertEqual(rows[overload][0], 'FULL')
                    self.assertIn(operation, rows[overload][1])
                self.assertNotIn('show_last',rows['2'][1])

    def test_visual_window_parameters_follow_versioned_overloads(self):
        targets = {'plot','barcolor','bgcolor','plotbar','plotcandle'}
        for version in (3,4,5,6):
            rows = [row for row in self.rows[version] if row[0] in targets]
            self.assertEqual({row[0] for row in rows},targets)
            for name,_,status,detail in rows:
                self.assertEqual(status,'FULL', name)
                self.assertNotIn('show_last',detail,name)

    def test_plot_appearance_is_reflected_in_every_pinned_version(self):
        for version,rows in self.rows.items():
            (status,detail),=((status,detail) for name,_,status,detail in rows if name=='plot')
            self.assertEqual(status, 'FULL', version)
            for parameter in ('histbase','trackprice','join','linestyle'):
                self.assertNotIn(parameter,detail,version)

    def test_table_overlay_only_expands_the_v5_and_v6_constructor(self):
        self.assertEqual(self.availability['table.new'], {4, 5, 6})
        for version in (4, 5, 6):
            (status, detail), = ((status, detail) for name, _, status, detail in self.rows[version] if name == 'table.new')
            self.assertEqual(status, 'FULL')
            constructor = 'table.new_styled_overlay' if version >= 5 else 'table.new_styled'
            self.assertIn(f'`{constructor}`', detail)
            self.assertEqual('table.new_styled_overlay' in detail, version >= 5)
            self.assertIn('ALL_BATCH.md', detail)

    def test_close_all_and_exit_alert_arguments_match_pinned_overloads(self):
        for version in (4, 5, 6):
            for name, _, status, detail in self.rows[version]:
                if name not in ('strategy.close_all', 'strategy.exit', 'strategy.order'):
                    continue
                self.assertEqual(status, 'FULL', (version, name))
                if name != 'strategy.order':
                    self.assertIn('GAP_BATCH.md', detail)
                self.assertNotIn('alert_message', detail, (version, name))
                if version >= 5:
                    for parameter in ('disable_alert', 'alert_profit', 'alert_loss', 'alert_trailing'):
                        self.assertNotIn(parameter, detail, (version, name))


if __name__ == '__main__':
    unittest.main()
