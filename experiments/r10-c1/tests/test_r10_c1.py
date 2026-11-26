"""R10-C1 오프라인 결정적 시험. 네트워크·원문(RAW 폴더) 없이 돈다.

합성 입력은 이름에 SYNTH를 붙였다. 실제 값은 validation_results.json·observations.json(원문 실행 결과)의 정합성만 본다.
"""
import csv
import hashlib
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / 'r10-b1'))

from doc_text import to_lines  # noqa: E402
import c1_extract as X  # noqa: E402
import c1_checks  # noqa: E402
import c1_cases  # noqa: E402
from c1_specs import SPECS  # noqa: E402

def _lf(data):
    """체크아웃 줄바꿈 설정(core.autocrlf)과 무관하게 비교하도록 CRLF를 LF로 맞춘다(11-26)."""
    return data.replace(b'\r\n', b'\n')


def sha(path, first_lines=None):
    data = Path(path).read_bytes().replace(b'\r\n', b'\n')
    if first_lines:
        data = b'\n'.join(data.split(b'\n')[:first_lines]) + b'\n'
    return hashlib.sha256(data).hexdigest()


FREEZE = {s['step']: s for s in json.loads((ROOT / 'freeze_log.json').read_text(encoding='utf-8'))['steps']}
RESULT = json.loads((ROOT / 'validation_results.json').read_text(encoding='utf-8'))
OBS = json.loads((ROOT / 'observations.json').read_text(encoding='utf-8'))['observations']
KST = timezone(timedelta(hours=9))

SYNTH_TABLE = [
    'PF차입금 | 차입처 | 연이자율 | 당기 | 전기',
    'Tranch A | SYNTH대주1 | 5.0~6.0% | 1,000 | 1,000',
    'SYNTH대주2 | 6.0% | 2,000 | -',
    'Tranch B | SYNTH대주3 | 7.0% | 3,000 | 2,000',
    '합계 | 6,000 | 3,000',
    '차입금종류 | 차 입 처 | 당기연이자율(%) | 당 기 | 전 기 | 비 고',
    'PF대출 | SYNTH은행 | - | - | 500 | Tranch A',
    'SYNTH유동화 | 7.00 | 500 | - |',
    '일반자금대출 | SYNTH주주 | 4.60 | 100 | 50 | 장기',
    '구 분 | 차입처 | 이자율(%) | 당기말 | 전기말 | 만기',
    'SYNTH병합 | - | 900',
]


class FreezeOrder(unittest.TestCase):
    def test_criteria_and_registry_unchanged(self):
        for name, digest in FREEZE[1]['files'].items():
            self.assertEqual(sha(ROOT / name), digest, name)

    def test_expected_values_frozen_in_two_steps(self):
        self.assertEqual(sha(ROOT / 'expected_values.csv', first_lines=92), FREEZE[2]['files']['expected_values.csv'])
        self.assertEqual(sha(ROOT / 'expected_values.csv'), FREEZE[4]['files']['expected_values.csv'])

    def test_rules_unchanged_since_holdout(self):
        for name, digest in FREEZE[3]['files'].items():
            self.assertEqual(sha(ROOT / name), digest, name)

    def test_holdout_fetched_after_rules_frozen(self):
        with open(ROOT / 'source_manifest.csv', encoding='utf-8') as fh:
            row = next(r for r in csv.DictReader(fh) if r['rcept_no'] == '20260401000309')
        fetched = datetime.fromisoformat(row['retrieved_at_utc'])
        frozen = datetime.fromisoformat(FREEZE[3]['at']).replace(tzinfo=KST)
        expected_written = datetime.fromisoformat(FREEZE[4]['at']).replace(tzinfo=KST)
        self.assertLess(frozen, fetched)
        self.assertLess(fetched, expected_written)
        registry = json.loads((ROOT / 'holdout_registry.json').read_text(encoding='utf-8'))
        self.assertEqual([f['rcept_no'] for f in registry['filings']], ['20260401000309'])

    def test_specs_cover_dev_expected_only(self):
        with open(ROOT / 'expected_values.csv', encoding='utf-8') as fh:
            dev = [r['exp_id'] for r in csv.DictReader(fh) if r['split'] == 'dev']
        self.assertEqual(sorted(dev), sorted(SPECS))


class Extractor(unittest.TestCase):
    def test_spec_after_anchor_and_nth(self):
        lines = ['합계 | 1 | 2', 'PF차입금 | 차입처', '합계 | 10 | 20', '합계 | 30 | 40']
        spec = {'row': r'^합계 \| ([\d,]+) \| ([\d,]+)$', 'parse': 'int', 'after': r'^PF차입금'}
        self.assertEqual(X.extract_spec(lines, spec), (10, 3))
        self.assertEqual(X.extract_spec(lines, {**spec, 'nth': 1, 'group': 2}), (40, 4))

    def test_fail_closed(self):
        with self.assertRaises(ValueError):
            X.extract_spec(['없음'], {'row': r'^합계 \| (\d+)'})

    def test_generic_table_tranche_carry_and_reset(self):
        rows = X.parse_borrowing_tables(SYNTH_TABLE)
        got = {r['lender']: r for r in rows}
        self.assertEqual(got['SYNTH대주2']['tranche'], 'Tranch A')      # 병합 라벨 이어붙임
        self.assertEqual(got['SYNTH대주2']['prior'], 0)                 # '-' → 0
        self.assertEqual(got['SYNTH대주3']['tranche'], 'Tranch B')
        self.assertEqual(got['SYNTH은행']['current'], 0)
        self.assertEqual(got['SYNTH은행']['prior'], 500)
        self.assertEqual(got['SYNTH유동화']['tranche'], 'Tranch A')     # 라벨 뒤 대주 행
        self.assertIsNone(got['SYNTH주주']['tranche'])                  # 새 차입 종류 → 라벨 초기화
        self.assertTrue(got['SYNTH병합']['ambiguous'])                  # 이자율/잔액 구분 불가
        self.assertIsNone(got['SYNTH병합']['current'])

    def test_generic_parser_known_holdout_limit(self):
        # holdout에서 드러난 한계: '차입처 | 내 역 | 이자율' 순서면 마지막 이름 칸을 대주로 집는다(규칙은 고치지 않음)
        rows = X.parse_borrowing_tables(['차입처 | 내 역 | 당기말이자율(%) | 당기말 | 전기말',
                                         'SYNTH저축은행 | PF 대출(주1) | 6.0 | 100 | -'])
        self.assertEqual(rows[0]['lender'], 'PF 대출(주1)')
        self.assertEqual((rows[0]['current'], rows[0]['prior']), (100, 0))

    def test_priority_and_trust_ranks(self):
        lines = ['당사는 Tranch A(선순위), Tranch B(중순위) 대출과 관련하여', 'Tranch A(선순위) 반복',
                 '당사 | 제 1순위 우선수익권증서 | SYNTH신탁수익자 | 1,300', '제 2순위 우선수익권증서 | SYNTH2 | 650']
        self.assertEqual([(p['tranche'], p['label']) for p in X.priority_labels(lines)],
                         [('Tranch A', '선순위'), ('Tranch B', '중순위')])
        self.assertEqual([(t['rank'], t['holder'], t['amount']) for t in X.trust_ranks(lines)],
                         [(1, 'SYNTH신탁수익자', 1300), (2, 'SYNTH2', 650)])

    def test_doc_text_rows(self):
        lines = to_lines('<TABLE><TR><TD>Tranch A</TD><TD>SYNTH</TD><TD>8.0%</TD><TD>1,000</TD></TR></TABLE>')
        self.assertEqual(lines, ['Tranch A | SYNTH | 8.0% | 1,000'])


class Results(unittest.TestCase):
    def test_accuracy_and_holdout_first_run(self):
        self.assertEqual((RESULT['dev_spec']['n'], RESULT['dev_spec']['match'], RESULT['dev_spec']['locator_match']), (91, 91, 91))
        self.assertEqual(RESULT['generic_parser']['dev'], {'n': 28, 'match': 28})
        self.assertEqual(RESULT['generic_parser']['holdout'], {'n': 94, 'match': 69})
        by = RESULT['generic_parser']['holdout_by_field']
        self.assertEqual(by['borrowing_row_lender'], {'n': 25, 'match': 0})
        self.assertEqual(by['outstanding_amount'], {'n': 50, 'match': 50})
        self.assertEqual(RESULT['tranche_label_transfer']['accuracy'], 'not_measured')
        self.assertEqual(RESULT['holdout_first_run']['result']['value_matches'], 69)

    def test_checks_recompute_from_observations(self):
        values = {o['obs_id']: o['value'] for o in OBS}
        again = c1_checks.run_all(values, RESULT['parsed_tables'])
        self.assertEqual(again, RESULT['checks'])
        status = {c['check_id']: c['status'] for c in again}
        self.assertEqual(status['K15'], 'conflict')
        self.assertEqual(status['K16'], 'conflict')
        self.assertEqual(status['K26'], 'mismatch')
        self.assertEqual(status['K14'], 'derived_match')

    def test_synthetic_kept_separate(self):
        syn = c1_checks.synthetic_scenarios()
        self.assertTrue(all(s['evidence_status'] == 'assumed' and s['scenario'].startswith('SYNTH') for s in syn))
        a_paid = [x['paid'] for x in syn[0]['allocations'] if x['level'] == 0]
        self.assertEqual(sum(a_paid), 30_000)
        self.assertTrue(all(x['paid'] == 0 for x in syn[0]['allocations'] if x['level'] == 1))
        self.assertFalse(any(c['check_id'].startswith('SYNTH') for c in RESULT['checks']))

    def test_rv5_copy_unchanged_from_source_commit(self):
        body = b'\n'.join((ROOT / 'rv5_repayment_waterfall.py').read_bytes().replace(b'\r\n', b'\n').split(b'\n')[2:])
        self.assertEqual(hashlib.sha256(body).hexdigest(), '6ca625e542e0aac236eb17f568065c40f4c49655459765ee00185ad031fe8b24')

    def test_observations_have_provenance_and_no_assumed(self):
        self.assertEqual(len(OBS), 185)
        for o in OBS:
            self.assertIn(o['evidence_status'], ('observed', 'observed_undated', 'derived'))
            self.assertTrue(o['source_location'] and o['source_version'], o['obs_id'])
            for key in ('site_id', 'borrower_id', 'facility_id', 'loan_type', 'tranche_id', 'as_of_date', 'event_date',
                        'source_document_id', 'source_version', 'verification_status'):
                self.assertIn(key, o)

    def test_verdicts_follow_criteria_and_denominator(self):
        crit = json.loads((ROOT / 'c1_criteria.json').read_text(encoding='utf-8'))['dimensions']
        for row in RESULT['cases']:
            self.assertIn(row['tranche_structure'], crit['tranche_structure'])
            self.assertIn(row['priority'], crit['priority'])
            self.assertNotEqual(row['priority'], 'supported')  # 차주 지급 순서를 적은 원문 없음
        ev = RESULT['real_agreement_evidence']
        self.assertEqual((ev['n_in_slots'], ev['n_outside_slots'], ev['slot_denominator']), (2, 1, 5))

    def test_case_tables_regenerate_deterministically(self):
        with tempfile.TemporaryDirectory() as tmp:
            c1_cases.write_tables(Path(tmp), RESULT['cases'])
            for name in ('case_matrix.csv', 'coverage_gap.csv'):
                self.assertEqual(_lf((Path(tmp) / name).read_bytes()), _lf((ROOT / name).read_bytes()), name)

    def test_request_rule(self):
        st = RESULT['request_stats']
        self.assertEqual((st['failed'], st['retries'], st['gap_rule_violations']), (0, 0, 0))
        self.assertGreaterEqual(st['min_gap_seconds_log'], 5)

    def test_no_key_in_outputs(self):
        key = next((os.environ[k] for k in ('DART_API_KEY', 'OPENDART_API_KEY', 'DART_KEY') if os.environ.get(k)), None)
        for path in ROOT.glob('*'):
            if path.is_file() and path.suffix in ('.csv', '.json', '.md', '.py'):
                text = path.read_text(encoding='utf-8')
                if key:
                    self.assertNotIn(key, text, path.name)
        with open(ROOT / 'source_manifest.csv', encoding='utf-8') as fh:
            for row in csv.DictReader(fh):
                self.assertNotIn('crtfc_key', row['api_url_sanitized'])


if __name__ == '__main__':
    unittest.main()
