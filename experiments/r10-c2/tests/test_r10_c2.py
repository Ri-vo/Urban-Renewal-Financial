"""R10-C2 오프라인 결정적 시험. 네트워크·원문(RAW 폴더) 없이 돈다. 합성 입력은 이름에 SYNTH를 붙였다."""
import csv
import hashlib
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / 'r10-c1'))
sys.path.insert(0, str(ROOT.parent / 'r10-b1'))

import c2_extract as Y  # noqa: E402
import c2_checks  # noqa: E402
import c2_cases  # noqa: E402
from c2_specs import SPECS  # noqa: E402
from c2_specs_supp import SUPP_SPECS  # noqa: E402


def sha(path, first_lines=None):
    data = Path(path).read_bytes().replace(b'\r\n', b'\n')
    if first_lines:
        data = b'\n'.join(data.split(b'\n')[:first_lines]) + b'\n'
    return hashlib.sha256(data).hexdigest()


FREEZE = {s['step']: s for s in json.loads((ROOT / 'freeze_log.json').read_text(encoding='utf-8'))['steps']}
RESULT = json.loads((ROOT / 'validation_results.json').read_text(encoding='utf-8'))
OBS = json.loads((ROOT / 'observations.json').read_text(encoding='utf-8'))['observations']
KST = timezone(timedelta(hours=9))


class FreezeOrder(unittest.TestCase):
    def test_criteria_and_registry_unchanged(self):
        for name, digest in FREEZE[1]['files'].items():
            self.assertEqual(sha(ROOT / name), digest, name)

    def test_expected_values_frozen_in_steps(self):
        self.assertEqual(sha(ROOT / 'expected_values.csv', first_lines=75), FREEZE[2]['files']['expected_values.csv'])
        self.assertEqual(sha(ROOT / 'expected_values.csv', first_lines=99), FREEZE[4]['files']['expected_values.csv'])
        self.assertEqual(sha(ROOT / 'expected_values.csv'), FREEZE[5]['files']['expected_values.csv'])

    def test_rules_unchanged_since_holdout(self):
        for name, digest in FREEZE[3]['files'].items():
            self.assertEqual(sha(ROOT / name), digest, name)
        self.assertEqual(sha(ROOT / 'c2_specs_supp.py'), FREEZE[5]['files']['c2_specs_supp.py'])
        # C1 표 파서 고정본도 그대로여야 한다
        c1 = {s['step']: s for s in json.loads((ROOT.parent / 'r10-c1' / 'freeze_log.json').read_text(encoding='utf-8'))['steps']}
        self.assertEqual(sha(ROOT.parent / 'r10-c1' / 'c1_extract.py'), c1[3]['files']['c1_extract.py'])

    def test_holdout_fetched_after_rules_frozen(self):
        with open(ROOT / 'source_manifest.csv', encoding='utf-8') as fh:
            row = next(r for r in csv.DictReader(fh) if r['rcept_no'] == '20260408001333')
        fetched = datetime.fromisoformat(row['retrieved_at_utc'])
        self.assertLess(datetime.fromisoformat(FREEZE[3]['at']).replace(tzinfo=KST), fetched)
        self.assertLess(fetched, datetime.fromisoformat(FREEZE[4]['at']).replace(tzinfo=KST))
        reg = json.loads((ROOT / 'holdout_registry.json').read_text(encoding='utf-8'))
        self.assertEqual([f['rcept_no'] for f in reg['filings']], ['20260408001333'])

    def test_specs_cover_dev_expected(self):
        with open(ROOT / 'expected_values.csv', encoding='utf-8') as fh:
            rows = list(csv.DictReader(fh))
        self.assertEqual(sorted(r['exp_id'] for r in rows if r['split'] == 'dev'), sorted(SPECS))
        self.assertEqual(sorted(r['exp_id'] for r in rows if r['split'] == 'dev_supp'), sorted(SUPP_SPECS))


class GenericRules(unittest.TestCase):
    LINES = ['손 익 계 산 서', '(단위 : 원)', '21. 지급수수료 | 1,000 |  | 2,000 |', '1. 이자비용(주석11) | 5,000 |  | 4,000 |',
             '(단위: 천원)', '구 분 | 당 기 | 전 기', '자본화된 차입원가 | 건설용지 | - | -', '미완성건물 | 700 | 600',
             '자본화이자율(*) | 5.5% | 5.9%']

    def test_interest_fee_units(self):
        self.assertEqual(Y.interest_expense(self.LINES)['krw'], 5000)
        self.assertEqual(Y.fees_paid(self.LINES)['value'], 1000)
        self.assertEqual(Y.capitalization_rate(self.LINES)['value'], 5.5)

    def test_capitalized_multi_row_and_sentence(self):
        self.assertEqual(Y.capitalized_cost(self.LINES)['value'], 700)
        sent = ['(1) 당사는 당기 중 차입원가 등 16,219,933천원(전기: 14,280,638천원)을 자본화하였습니다.']
        self.assertEqual(Y.capitalized_cost(sent)['value'], 16219933)

    def test_known_holdout_limit_sentence_form(self):
        # holdout에서 드러난 한계: '각각 N천원과 M천원을 자본화' 문장형은 못 읽는다(규칙은 고치지 않음)
        self.assertIsNone(Y.capitalized_cost(['SYNTH 차입원가에 대하여 당기 및 전기 중 각각 1,000천원과 2,000천원을 자본화하였습니다.']))

    def test_missing_interest_line_is_none(self):
        self.assertIsNone(Y.interest_expense(['SYNTH 지급수수료 | 1 |']))


class Arithmetic(unittest.TestCase):
    def test_days_inclusive_and_rv5_interest(self):
        self.assertEqual(c2_checks.period_days('2025.11.19~2026.11.18'), 365)
        self.assertEqual(c2_checks.period_days('2026.11.19~2027.02.18'), 92)
        self.assertEqual(c2_checks.interest(25_000_000, 13.0, 92), 819_178)
        self.assertEqual(c2_checks.interest(25_000, 13.0, 365), 3_250)
        self.assertEqual(c2_checks.days(date(2026, 1, 1), date(2026, 5, 16)), 136)

    def test_rv5_copy_unchanged_from_source_commit(self):
        body = b'\n'.join((ROOT / 'rv5_interest_fee_schedule.py').read_bytes().replace(b'\r\n', b'\n').split(b'\n')[2:])
        self.assertEqual(hashlib.sha256(body).hexdigest(), '432d1a31a1ba043e5958e2de007f759976908cda8a29bb1d14bf007da90afed4')


class Results(unittest.TestCase):
    def test_accuracy_and_holdout_first_run(self):
        d = RESULT['dev_spec']
        self.assertEqual((d['n'], d['match'], d['locator_match'], d['supp_n'], d['supp_match']), (74, 74, 74, 5, 5))
        self.assertEqual(RESULT['generic_rules']['dev'], {'n': 39, 'match': 34})
        self.assertEqual(RESULT['generic_rules']['holdout'], {'n': 24, 'match': 11})
        self.assertEqual(RESULT['holdout_first_run']['result']['value_matches'], 11)

    def test_checks_recompute(self):
        values = {r['exp_id']: r['value'] for r in RESULT['rows']['spec']}
        with open(ROOT / 'expected_values.csv', encoding='utf-8') as fh:
            hand = {r['field']: int(r['expected_value']) for r in csv.DictReader(fh)
                    if r['split'] == 'holdout' and r['field'] in ('capitalized_borrowing_cost', 'fees_paid_total')}
        again = c2_checks.run_all(values, RESULT['parsed_tables'], hand)
        self.assertEqual(again, RESULT['checks'])
        st = {c['check_id']: c['status'] for c in again}
        self.assertEqual(st['Q20'], 'derived_match')
        self.assertLessEqual(next(c for c in again if c['check_id'] == 'Q20')['rel_diff'], 0.005)
        self.assertEqual((st['Q21'], st['Q24'], st['Q40']), ('mismatch', 'mismatch', 'mismatch'))
        self.assertEqual((st['Q10'], st['Q25'], st['Q26']), ('conflict', 'conflict', 'conflict'))
        self.assertEqual((st['Q11'], st['Q27']), ('not_measured', 'not_measured'))
        self.assertTrue(all(st[k] == 'plan_match' for k in ('Q06', 'Q07', 'Q08')))

    def test_observations_provenance(self):
        self.assertEqual(len(OBS), 103)
        for o in OBS:
            self.assertIn(o['evidence_status'], ('observed', 'derived'))
            self.assertTrue(o['source_location'] and o['source_version'], o['obs_id'])
            for key in ('site_id', 'borrower_id', 'facility_id', 'loan_type', 'tranche_id', 'as_of_date', 'event_date',
                        'interest_rate', 'source_document_id', 'source_version', 'verification_status'):
                self.assertIn(key, o)

    def test_verdicts_and_denominator(self):
        crit = json.loads((ROOT / 'c2_criteria.json').read_text(encoding='utf-8'))['case_verdicts']
        for row in RESULT['cases']:
            self.assertIn(row['verdict'], crit)
        ev = RESULT['real_agreement_evidence']
        self.assertEqual((ev['supported'], ev['conditional'], ev['unavailable'], ev['slot_denominator']), (1, 3, 2, 6))
        self.assertEqual(ev['actual_cost_vs_contract'], {'frozen_basis_measured': 3, 'frozen_basis_match': 0,
                                                         'cash_basis_post_freeze_derived_match': 1})

    def test_case_tables_regenerate(self):
        with tempfile.TemporaryDirectory() as tmp:
            c2_cases.write_tables(Path(tmp), RESULT['cases'])
            for name in ('case_matrix.csv', 'coverage_gap.csv'):
                self.assertEqual((Path(tmp) / name).read_bytes().replace(b'\r\n', b'\n'),
                                 (ROOT / name).read_bytes().replace(b'\r\n', b'\n'), name)

    def test_request_rule(self):
        st = RESULT['request_stats_c1_c2']
        self.assertEqual((st['failed'], st['retries'], st['gap_rule_violations']), (0, 0, 0))
        self.assertEqual(RESULT['request_stats_c2']['total'], 1)

    def test_no_key_in_outputs(self):
        key = next((os.environ[k] for k in ('DART_API_KEY', 'OPENDART_API_KEY', 'DART_KEY') if os.environ.get(k)), None)
        for path in ROOT.rglob('*'):
            if path.is_file() and path.suffix in ('.csv', '.json', '.md', '.py') and key:
                self.assertNotIn(key, path.read_text(encoding='utf-8'), path.name)
        with open(ROOT / 'source_manifest.csv', encoding='utf-8') as fh:
            for row in csv.DictReader(fh):
                self.assertNotIn('crtfc_key', row['api_url_sanitized'])


if __name__ == '__main__':
    unittest.main()
