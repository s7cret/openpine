"""Check the qualified scalar math implementation through a wheel worker."""

from packages.contracts.wire import read_json
from tools.conformance import observation_matches
from tools.math_scalar_fixtures import CASES, DIRECTORY
from tools.specification import ROOT


def verify(http,cli,work):
    directory = ROOT/DIRECTORY
    cases = read_json(ROOT/CASES)['cases']
    for case in (row for row in cases if row['case_id'] in (
            'v5-overloads-1','v6-overloads-1','v6-boundaries')):
        source = directory/case['source']
        artifact = work/(source.stem+'.ir.json')
        cli('compile','--profile','historical','--source',source,'--output',artifact)
        saved = read_json(artifact)
        assert saved['identity']['language_version'] == case['language_version']
        job = cli('job','--artifact',artifact,'--bars',directory/case['market_input'],
                  '--state-dir',work/('math-'+source.stem))
        result = job['response']['result']
        actual = [dict(title=row['title'],type=row['value_type']['base'],values=row['values'])
                  for row in result['outputs']]
        assert observation_matches({'values':actual},{'values':case['expected']['outputs']},
                                   case.get('numeric_tolerance')),case['case_id']
    return {'math_scalar_worker_uses_saved_ir':True}
