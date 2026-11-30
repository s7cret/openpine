"""Run a scalar string job across a persistent installed-worker checkpoint."""

from packages.contracts.wire import read_json
from tools.conformance import observation_matches
from tools.specification import ROOT
from tools.string_scalar_fixtures import CASES, DIRECTORY


def verify(http,cli,work):
    directory = ROOT/DIRECTORY
    cases = read_json(ROOT/CASES)['cases']
    for case in (row for row in cases if row['case_id'].endswith('-long-state')):
        source = directory/case['source']
        artifact = work/(source.stem+'.ir.json')
        state = work/('strings-'+source.stem)
        cli('compile','--profile','historical','--source',source,'--output',artifact)
        saved = read_json(artifact)
        assert saved['identity']['language_version'] == case['language_version']
        first = cli('job','--artifact',artifact,'--bars',directory/case['bars'],
                    '--state-dir',state,'--pause-after',1)
        job = first['job']
        assert job['status']=='paused' and job['completed']==1, job
        resumed = cli('job','--resume',job['job_id'],'--state-dir',state)
        assert resumed['job']['status']=='succeeded', resumed['job']
        result = resumed['response']['result']
        actual = [dict(title=row['title'],type=row['value_type']['base'],values=row['values'])
                  for row in result['outputs']]
        assert observation_matches({'values':actual},{'values':case['expected']['outputs']},None),case['case_id']
    return {'string_scalar_worker_resume':True}
