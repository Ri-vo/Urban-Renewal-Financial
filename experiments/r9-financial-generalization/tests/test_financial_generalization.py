import ast
import copy
import csv
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker, ValidationError

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from build_cases import make
from oracle import expected
from validate import REPO, binding, calculate, differences, run
from negative_cases import observe


class FinancialGeneralization(unittest.TestCase):
    def test_frozen_inputs_and_case_independence(self):
        hashes={'S1':'562d99b4977e455e8951455f15a809b6f914a7483f51d018dd0f3bd3c313f05a',
                'S2':'d6b14e42615a32a8e023c32ff4497856cdef39c3feda866c83463c68f836d90c'}
        for case in hashes:
            body=(ROOT/'fixtures'/f'{case}.json').read_bytes().replace(b'\r\n',b'\n')
            self.assertEqual(hashlib.sha256(body).hexdigest(),hashes[case])
            self.assertEqual(json.loads(body),make(case))
        a,b=make('S1'),make('S2')
        self.assertNotEqual(a['plan']['site_id'],b['plan']['site_id'])
        self.assertEqual((len(a['scenario']['periods']),len(b['scenario']['periods'])),(4,6))
        self.assertNotEqual(a['finance']['loan']['interest_mode'],b['finance']['loan']['interest_mode'])

    def test_hand_calculated_summary_and_monthly_oracles(self):
        a,b=expected('S1'),expected('S2')
        self.assertEqual(a['economics']['project_profit'],265_250_000)
        self.assertEqual([r['closing_cash'] for r in a['periods']],[85_500_000,107_000_000,208_500_000,280_250_000])
        self.assertEqual([r['interest_paid'] for r in a['periods']],[0,1_000_000,1_000_000,750_000])
        self.assertIsNone(b['economics']['project_profit'])
        self.assertEqual(b['economics']['scoped_margin_after_finance'],-2_300_000)
        self.assertEqual([r['closing_cash'] for r in b['periods']],[291_000_000,78_300_000,66_100_000,-12_200_000,178_600_000,307_700_000])
        self.assertEqual((b['closing_debt'],b['maximum_cash_deficit']),(60_000_000,12_200_000))
        self.assertEqual([r['maturity_unpaid'] for r in b['periods']],[False,False,False,True,True,True])

    def test_oracle_has_no_application_imports_or_input_reads(self):
        tree=ast.parse((ROOT/'oracle.py').read_text(encoding='utf-8'))
        imports=[n.module for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)]
        self.assertEqual(imports,['fractions'])
        self.assertFalse(any(isinstance(n,ast.Import) for n in ast.walk(tree)))
        self.assertNotIn('read_text',(ROOT/'oracle.py').read_text())

    def test_actual_cases_schema_and_independent_exact_values(self):
        schema=json.loads((REPO/'urban-renewal-data/contracts/dev1-v1.schema.json').read_text())
        inputs=Draft202012Validator(schema,format_checker=FormatChecker())
        outputs=Draft202012Validator(dict(schema,**{'$ref':'#/$defs/result'}),format_checker=FormatChecker())
        for case in ['S1','S2']:
            r=make(case);original=copy.deepcopy(r);inputs.validate(r)
            out=json.loads(json.dumps(calculate(r,binding(r)),default=str));outputs.validate(out)
            out['quantity_total_gfa_m2']=int(out['quantity']['values']['total_gfa_m2'])
            self.assertEqual(differences(out,expected(case)),[])
            self.assertEqual(r,original)
            self.assertFalse(out['actual_project_verified'])

    def test_explicit_interest_is_exogenous_not_rate_prediction(self):
        r=make('S2');a=calculate(r,binding(r))
        r['finance']['loan']['annual_rate_bps']['value']=9000
        b=calculate(r,binding(r))
        self.assertEqual(a['economics']['finance_cost'],b['economics']['finance_cost'])
        self.assertEqual([p['interest_paid'] for p in b['periods']],[1_000_000,1_700_000,2_200_000,2_300_000,1_200_000,900_000])

    def test_partial_does_not_become_whole_project_profit(self):
        r=make('S1');r['budget']['coverage']='partial'
        out=calculate(r,binding(r))
        self.assertIsNone(out['economics']['project_profit'])
        self.assertEqual(out['closing_cash'],280_250_000)

    def test_boundaries_and_semantic_gaps_are_reported_separately(self):
        r=observe()
        self.assertEqual((r['boundary_cases'],r['semantic_gaps']),(12,3))
        gap=next(c for c in r['cases'] if c['case']=='gap_distribution_while_underfunded')
        self.assertEqual(gap['observed']['maximum_cash_deficit'],13_200_000)
        self.assertTrue(gap['observed']['terminal_debt_unpaid'])
        self.assertEqual(r,json.loads((ROOT/'reports/failure_boundaries.json').read_text(encoding='utf-8')))

    def test_one_won_errors_are_detected_for_both_cases(self):
        for case in ['S1','S2']:
            correct=expected(case)
            request=make(case)
            wrong=json.loads(json.dumps(calculate(request,binding(request)),default=str))
            wrong['quantity_total_gfa_m2']=int(wrong['quantity']['values']['total_gfa_m2'])
            wrong['closing_cash']+=1
            self.assertEqual(differences(wrong,correct)[0]['diff'],1)
            wrong['closing_cash']-=1;wrong['periods'][1]['interest_paid']+=1
            self.assertEqual(differences(wrong,correct)[0]['diff'],1)

    def test_evidence_bindings_and_unchanged_target_contracts(self):
        lock=json.loads((ROOT/'target_lock.json').read_text())
        for file,sha in lock['files'].items():
            if file in ('services/v1_validation/run.py',
                        'urban-renewal-data/notes/DEV1_CONTRACT.md',
                        'experiments/r5-input-validation/source_lock.json',
                        'experiments/c1-quantity-validation/quantity.py'):
                revision = lock['base_commit']
                result = subprocess.run(
                    ['git', '-C', str(REPO), 'show', f'{revision}:{file}'],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
                self.assertEqual(0, result.returncode,
                                 f'Historical Git blob unavailable: {revision}:{file}; '
                                 f'{result.stderr.decode("utf-8", errors="replace").strip()}')
                body = result.stdout
            else:
                body = (REPO/file).read_bytes()
            self.assertEqual(hashlib.sha256(body.replace(b'\r\n',b'\n')).hexdigest(),sha,file)
        sources={s['id']:s for s in json.loads((ROOT/'source_manifest.json').read_text())}
        evidence=json.loads((ROOT/'evidence_matrix.json').read_text(encoding='utf-8'))
        self.assertEqual(len(evidence['papers']),4)
        for paper in evidence['papers']:
            source=sources[paper['source_id']]
            self.assertEqual(paper['sha256'],source['sha256'])
            self.assertTrue(source['acquired_pdf'])
            self.assertEqual(source['status'],200)
        with (ROOT/'coverage_gap.csv').open(encoding='utf-8') as f:
            matrix=list(csv.DictReader(f))
        self.assertEqual(len(matrix),18)
        self.assertTrue(all(r['status'] in ['conditional','partial','unsupported','not_tested'] for r in matrix))
        self.assertEqual(evidence['empirical_dev1_project_ground_truth_n'],0)

    def test_saved_reports_replay_and_real_accuracy_stays_unmeasured(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            path=Path(tmp);self.assertTrue(path.resolve().is_relative_to(ROOT.resolve()))
            report=run(path)
            self.assertEqual(report['empirical_project_n'],0)
            self.assertEqual(report['empirical_error_rate'],'not_measured')
            self.assertFalse(report['product_activation'])
            for f in path.iterdir():
                self.assertEqual(f.read_bytes().replace(b'\r\n',b'\n'),(ROOT/'reports'/f.name).read_bytes().replace(b'\r\n',b'\n'),f.name)


if __name__=='__main__':
    unittest.main()
