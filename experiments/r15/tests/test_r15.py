"""R15 오프라인 결정적 시험. 네트워크 없이 돈다. 원문(RAW 폴더)이 없으면 원문 재실행 시험만 건너뛴다. 합성 입력은 이름에 SYNTH를 붙였다."""
import csv
import hashlib
import json
import os
import sys
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import r15_cases as C  # noqa: E402
import r15_checks as K  # noqa: E402
import r15_extract as E  # noqa: E402
import r15_text as T  # noqa: E402
import rv_lender_ratio_helper as H  # noqa: E402
from r15_specs import SPECS  # noqa: E402


def sha(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()


FREEZE = json.loads((ROOT / 'freeze_log.json').read_text(encoding='utf-8'))['steps']
RESULT = json.loads((ROOT / 'validation_results.json').read_text(encoding='utf-8'))
OBS = json.loads((ROOT / 'observations.json').read_text(encoding='utf-8'))['observations']
CRITERIA = json.loads((ROOT / 'r15_criteria.json').read_text(encoding='utf-8'))


def read_csv(name):
    with open(ROOT / name, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


class FreezeOrder(unittest.TestCase):
    def latest(self, name):
        return [s for s in FREEZE if name in s['files']][-1]

    def test_frozen_files_unchanged(self):
        for name in ['r15_criteria.json', 'holdout_registry.json', 'r15_extract.py', 'r15_specs.py', 'r15_apply.py',
                     'r15_text.py', 'expected_values.csv']:
            self.assertEqual(sha(ROOT / name), self.latest(name)['files'][name], name)

    def test_order(self):
        steps = {s['step']: s for s in FREEZE}
        self.assertIn('r15_criteria.json', steps[1]['files'])
        self.assertIn('expected_values.csv', steps[2]['files'])
        self.assertIn('r15_extract.py', steps[3]['files'])
        self.assertIn('expected_values.csv', steps[4]['files'])
        ats = [s['at'] for s in FREEZE]
        self.assertEqual(ats, sorted(ats))
        # 규칙 동결(3단계)이 holdout 정답(4단계)과 holdout 실행(5단계)보다 먼저다
        self.assertLess(steps[3]['at'], steps[4]['at'])
        self.assertLess(steps[4]['at'], steps[5]['at'])

    def test_validation_results_latest_hash(self):
        self.assertEqual(sha(ROOT / 'validation_results.json'), self.latest('validation_results.json')['files']['validation_results.json'])


class Extract(unittest.TestCase):
    def test_parse_number(self):
        self.assertEqual(E.parse_number('1,234'), 1234)
        self.assertEqual(E.parse_number('(4,735,738,258)'), -4735738258)
        self.assertEqual(str(E.parse_number('38.8%')), '38.8')
        self.assertIsNone(E.parse_number('-'))
        self.assertIsNone(E.parse_number(''))
        self.assertIsNone(E.parse_number('분양전'))

    def test_to_iso(self):
        self.assertEqual(E.to_iso('27.02.26'), '2027-02-26')
        self.assertEqual(E.to_iso('2028-06-15'), '2028-06-15')
        self.assertEqual(E.to_iso('2026년 6월 24일'), '2026-06-24')
        self.assertIsNone(E.to_iso('24.07 ~ 29.01'))

    def test_sales_table_SYNTH(self):
        lines = ['[최근 주택사업 분양률 현황]', '(기준일: 2099.01.01) | (단위: 십억원, 세대, %)',
                 '구분 | 사업명 | 도급금액 | 세대수 | 진행률 | 분양률 (기준) | 분양률 (제출일)',
                 '도급사업 | 2099 | SYNTH 가 | 100 | 1,000 | 50% | 분양전 | 분양전',
                 'SYNTH 나 | 20 | 200 | 10.5% | 60.0% | 70.0%', '자료: SYNTH']
        t = E.parse_sales_rate_table(lines)
        self.assertEqual(len(t['rows']), 2)
        self.assertEqual(t['rows'][0]['site_name'], 'SYNTH 가')
        self.assertEqual(t['rows'][0]['sales_rate_as_of'], '분양전')
        self.assertEqual(str(t['rows'][1]['sales_rate_filing']), '70.0')
        self.assertEqual(t['rows'][1]['line'], 5)

    def test_specs_cover_dev_expected(self):
        dev = [r for r in read_csv('expected_values.csv') if r['split'] == 'dev']
        self.assertEqual({r['exp_id'] for r in dev}, set(SPECS))
        for r in dev:
            self.assertEqual((SPECS[r['exp_id']][0], str(SPECS[r['exp_id']][1])), (r['source_file'], r['line']), r['exp_id'])


class Ratios(unittest.TestCase):
    def test_candidate_ratio_rules_SYNTH(self):
        ok = K.candidate_ratio('LTV', 40, 100, '2099-01-31', '2099-01-01', True, 'SYNTH')
        self.assertEqual((ok['bps'], ok['result']), (4000, 'derived'))
        self.assertEqual(K.candidate_ratio('LTV', 40, 100, '2099-03-31', '2099-01-01', True, 'SYNTH')['reason'], 'AS_OF_GAP>31d')
        self.assertEqual(K.candidate_ratio('LTC', 40, 100, None, None, False, 'SYNTH')['reason'], 'SCOPE_MISMATCH')
        self.assertEqual(K.candidate_ratio('DSCR', None, 100, None, None, True, 'SYNTH')['reason'], 'MISSING_INPUT')

    def test_helper_copy_is_read_only(self):
        self.assertEqual(sha(ROOT / 'rv_lender_ratio_helper.py'), 'e3d3e7bfd02c104d249dbd581d92483f743768139bd93b880d4c7de418222f3c')
        self.assertEqual(H.ratio(1, 4)['value'], Fraction(1, 4))

    def test_committed_ratio_values(self):
        r = {(x['metric'], x['scope_note'][:4]): x for x in RESULT['candidate_ratios']}
        self.assertEqual(r[('LTV', 'ESC:')]['bps'], 68501000 * 10000 // 160030000)
        self.assertEqual(r[('EXIT_SALES_RATE_lower_bound', 'BUBA')]['bps'], 136070000 * 10000 // 502588000)
        self.assertIsNone(r[('LTC', 'ESC:')]['value'])


class Verdicts(unittest.TestCase):
    def test_site_verdict_rule(self):
        self.assertEqual(C.site_verdict({'not_obtained', 'conditional'}), 'conditional')
        self.assertEqual(C.site_verdict({'not_obtained', 'unsupported'}), 'unsupported')
        self.assertEqual(C.site_verdict({'not_obtained'}), 'not_obtained')
        self.assertEqual(C.site_verdict({'supported', 'unsupported'}), 'supported')

    def test_case_matrix_matches_results(self):
        rows = read_csv('case_matrix.csv')
        self.assertEqual(len(rows), 6)
        self.assertEqual({r['site_id']: r['site_verdict_ko'] for r in rows}, RESULT['verdicts']['sites'])
        self.assertEqual(RESULT['verdicts']['sites'], {'ESC': '조건부', 'BUBAL': '조건부', 'HAPJ': '조건부', 'UJ': '미확보', 'YJ7': '미확보', 'DONGIN': '미지원'})
        self.assertTrue(all(r['contract_definition_found'] == 'none' for r in rows))

    def test_criterion_b_explicit_text_only(self):
        rows = {r['site_id']: r for r in read_csv('case_matrix.csv')}
        self.assertEqual(rows['HAPJ']['ltv_verdict'], 'conditional')      # "대출약정금액의 130%" 원문 문구
        for sid in ('BUBAL', 'UJ', 'YJ7', 'DONGIN'):                         # 산술 일치뿐인 배수는 (b)로 세지 않음
            self.assertEqual(rows[sid]['ltv_verdict'], 'not_obtained', sid)

    def test_supplementary_checks(self):
        k = {c['check_id']: c for c in RESULT['checks']}
        self.assertEqual(k['K14']['result'], 'conflict')
        self.assertEqual(k['K14']['inputs']['L2524 보증한도·보증금액·실행금액'], [0, 0, 0])
        self.assertEqual(k['K21']['result'], 'conflict')
        self.assertEqual(k['K22']['result'], 'no_ratio_trigger')
        self.assertEqual((k['K07']['result'], k['K23']['result'], k['K24']['result']), ('match', 'match', 'match'))
        self.assertEqual(RESULT['supplementary']['value_match'], '11/11')

    def test_supplementary_frozen_after_holdout_run(self):
        steps = {s['step']: s for s in FREEZE}
        self.assertIn('r15_specs_supp.py', steps[7]['files'])
        self.assertLess(steps[5]['at'], steps[7]['at'])
        self.assertEqual(sha(ROOT / 'r15_specs_supp.py'), steps[7]['files']['r15_specs_supp.py'])

    def test_no_threshold_or_approval_prediction(self):
        text = (ROOT / 'case_matrix.csv').read_text(encoding='utf-8') + json.dumps(RESULT['candidate_ratios'], ensure_ascii=False)
        for word in ['통과', '승인 예상', '승인 가능', 'pass', 'approved']:
            self.assertNotIn(word, text)
        self.assertTrue(RESULT['fsc_vs_contract']['no_grade_assigned'])

    def test_definition_counts_zero_and_not_measured(self):
        self.assertEqual(set(RESULT['definition_scan']['contract_definitions_found'].values()), {0})
        self.assertEqual(RESULT['actual_lender_definition_accuracy']['error_rate'], 'not_measured')


class Outputs(unittest.TestCase):
    def test_evidence_enum(self):
        allowed = {'observed', 'derived', 'assumed', 'unknown'}
        self.assertTrue(all(o['evidence_status'] in allowed for o in OBS))
        self.assertFalse(any(o['evidence_status'] == 'assumed' for o in OBS))

    def test_null_is_not_zero(self):
        d030 = next(o for o in OBS if o.get('exp_id') == 'D030')
        self.assertIsNone(d030['value'])
        self.assertEqual(d030['evidence_status'], 'unknown')

    def test_scores(self):
        self.assertEqual(RESULT['dev_spec']['value_match'], '67/67')
        self.assertEqual(RESULT['holdout_first_run']['total'], '249/249')
        self.assertEqual(RESULT['dart_calls_this_task'], 0)
        st = RESULT['request_stats']
        self.assertEqual((st['dart_requests'], st['failed'], st['gap_rule_violations']), (0, 0, 0))

    def test_no_key_in_outputs(self):
        key = os.environ.get('DART_API_KEY') or os.environ.get('OPENDART_API_KEY')
        for p in ROOT.rglob('*'):
            if p.is_file() and p.suffix in ('.py', '.json', '.csv', '.md'):
                txt = p.read_text(encoding='utf-8')
                self.assertNotIn('crtfc' + '_key=', txt, p.name)
                if key:
                    self.assertNotIn(key, txt, p.name)

    def test_manifest_hashes_present(self):
        rows = read_csv('source_manifest.csv')
        self.assertTrue(all(len(r['sha256']) == 64 for r in rows))
        self.assertTrue(any(r['kind'] == 'policy' and r['member'].endswith('.pdf') for r in rows))


@unittest.skipUnless(T.raw_available(), '원문 캐시 없음')
class RawRerun(unittest.TestCase):
    def test_pipeline_reproduces(self):
        import r15_pipeline as P
        comp, obs, _ = P.run_dev()
        self.assertTrue(all(c['value_match'] and c['location_match'] for c in comp))
        scored, _, _ = P.run_holdout()
        self.assertEqual(sum(s['value_match'] for s in scored), 249)
        import r15_specs_supp as SS
        supp_comp, supp, _ = P.run_dev('supplementary', SS.SUPP_SPECS)
        self.assertTrue(all(c['value_match'] for c in supp_comp))
        obs.update(supp)
        checks, _ = K.run(obs)
        self.assertEqual([c['result'] for c in checks], [c['result'] for c in RESULT['checks']])


if __name__ == '__main__':
    unittest.main()
