"""R10-C3 오프라인 결정적 시험. 네트워크·원문 캐시·scratchpad 없이 돈다.

합성 입력은 이름에 SYNTH를 붙였다. 실제 값은 산출물(validation_results.json·observations.json) 정합성만 본다.
"""
import csv
import hashlib
import json
import os
import sys
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import c3_extract as X  # noqa: E402
import c3_checks  # noqa: E402
from c3_specs import SPECS  # noqa: E402

ENUM = {'observed', 'derived', 'assumed', 'unknown'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()


FREEZE = json.loads((ROOT / 'freeze_log.json').read_text(encoding='utf-8'))['steps']
RESULT = json.loads((ROOT / 'validation_results.json').read_text(encoding='utf-8'))
OBS = json.loads((ROOT / 'observations.json').read_text(encoding='utf-8'))['observations']
REG = json.loads((ROOT / 'holdout_registry.json').read_text(encoding='utf-8'))
FIRST = json.loads((ROOT / 'holdout_first_run.json').read_text(encoding='utf-8'))

SYNTH_ROW = [
    '보증 관련 우발부채, 부동산 PF(대출) 보증에 대한 공시',
    ' | (단위 : 백만원)',
    ' |  |  | 사업장 구분 | 신용보강 종류 | 보증한도 | 보증금액 | 채무자 | 차입금, 기초 | 차입금, 기말 | 대출기간 | 유동화증권 만기일 | 대출 유형 | 조기상환 조항',
    '사업의 구분 | 기타사업 | 지역 | 공동주택 | 연대보증 | 1,200 | 1,200 | SYNTH조합1 | 0 | 1,000 | 24.01 - 26.01 | 2026-01-31 | ABSTB | SYNTH 조기상환',
    'SYNTH시 | 공동주택 | 자금보충 | 500 | 400 | SYNTH조합2 | 400 | 400 | 25.01 - 27.01 |  | Loan | ',
    'SYNTH시 | 공동주택 | 자금보충 | 500 | 400',
    'SYNTH시 | 공동주택 | 연대보증 | 100 | 100 | 능곡2구역SYNTH조합 | 0 | 100 | 25.01 - 27.01 |  | Loan | ',
    '설명 문장',
]
SYNTH_T = [
    '정비사업 관련 부동산 PF(대출) 보증 세부 내역에 대한 공시',
    '당분기말 | (단위 : 백만원)',
    ' | 본PF1 | 본PF2',
    '신용보강 종류 | 연대보증 | 자금보충',
    '보증한도 | 300 | ',
    '보증금액 | 250 | ',
    '채무자 | SYNTH갑 주식회사 | (주)SYNTH을',
    '대출기간 | 22.05 ~ 26.07 | 24.06 ~ 26.12',
    '대출 유형 | PF Loan | PF Loan, ABSTB',
    '전기말 | (단위 : 백만원)',
    '채무자 | SYNTH갑 주식회사 | ',
    '보증금액 | 200 | ',
    '설명',
]
SYNTH_MULTI = [
    '(단위: 천원)',
    '분류 | 사업지역 | 신용보강종류 | 보증한도(전체) | 보증금액(전체) | 보증금액 (연결) | 채무자 | 대출잔액 | 대출기간 | 만기일 | 유형',
    '당분기말 | 전기말',
    '기타사업 | SYNTH | 자금보충 | 10 | 10 | 10 | SYNTH병 | 10 | 10 | 22.02~ 24.04 | 24.04.15 | 유동화 증권',
    '설명',
]


class FreezeOrder(unittest.TestCase):
    def test_hashes_match_last_freeze(self):
        latest = {}
        for s in FREEZE:
            latest.update({k: v for k, v in s['files'].items()})
        for name, digest in latest.items():
            if '/' in name:
                # 다른 폴더(r10-c4) 파일은 그 폴더 동결 기록에 같은 해시가 있어야 한다(이후 단계는 그 폴더가 추적)
                folder, fname = name.split('/')
                other = json.loads((ROOT.parent / folder / 'freeze_log.json').read_text(encoding='utf-8'))['steps']
                self.assertIn(digest, [s['files'].get(fname) for s in other], name)
                continue
            self.assertEqual(sha(ROOT / name), digest, name)

    def test_order(self):
        at = {s['step']: datetime.fromisoformat(s['at']) for s in FREEZE}
        self.assertLess(at[1], at[2])          # 기준·holdout 등록 → dev 정답
        self.assertLess(at[2], at[4])          # dev 정답 → 규칙 고정
        self.assertLess(at[4], at[5])          # 규칙 고정 → holdout 정답
        self.assertLess(at[5], datetime.fromisoformat(FIRST['run_at']))  # holdout 정답 → 일반 규칙 1회 실행
        self.assertIn('c3_extract.py', FREEZE[[s['step'] for s in FREEZE].index(4)]['files'])

    def test_holdout_not_in_dev_specs(self):
        dev_sources = {src[:14] for src, _ in SPECS.values()}
        for f in REG['filings']:
            self.assertNotIn(f['rcept_no'], dev_sources)
        self.assertEqual(FIRST['source_file'][:14], REG['filings'][0]['rcept_no'])


class GenericParser(unittest.TestCase):
    def test_row_layout_header_names_and_units(self):
        out = X.parse_pf_tables(SYNTH_ROW)
        recs = out['records']
        self.assertEqual([r['fields']['borrower'] for r in recs], ['SYNTH조합1', 'SYNTH조합2'])
        self.assertEqual(recs[0]['fields']['balance'], '1,000')       # 기말을 쓴다(기초 아님)
        self.assertEqual(recs[0]['fields']['loan_type'], 'ABSTB')
        self.assertEqual(recs[0]['unit'], '백만원')
        self.assertEqual(recs[1]['fields']['region'], 'SYNTH시')
        self.assertEqual(out['unparsed'][0]['reason'], 'cell_count_short')  # 칸이 모자란 행은 밀어 맞추지 않는다
        self.assertEqual(out['r12_filtered'], 1)                            # R12 holdout 이름 행 제외

    def test_transposed_layout_and_period(self):
        recs = X.parse_pf_tables(SYNTH_T)['records']
        cur = [r for r in recs if r['period'] == 'current']
        prior = [r for r in recs if r['period'] == 'prior']
        self.assertEqual(len(cur), 2)
        self.assertEqual(cur[1]['fields']['loan_type'], 'PF Loan, ABSTB')
        self.assertEqual(cur[1]['column'], 2)
        self.assertEqual(len(prior), 1)
        self.assertEqual(X.row_key(cur[0]['fields']), 'SYNTH갑|22.05~26.07')
        self.assertEqual(X.row_key(cur[1]['fields']), 'SYNTH을|24.06~26.12')

    def test_multi_row_header_fails_closed(self):
        out = X.parse_pf_tables(SYNTH_MULTI)
        self.assertEqual(out['records'], [])
        self.assertEqual(out['unparsed'][0]['reason'], 'multi_row_header')

    def test_parse_cell(self):
        self.assertEqual(X.parse_cell('(10,000)', 'int'), -10000)
        self.assertIsNone(X.parse_cell('-', 'int'))
        self.assertIsNone(X.parse_cell('', 'int'))
        self.assertEqual(X.extract_spec(['자금보충 | 2022년 2월 16일 | x'], {'row': r'(\d{4})년 (\d+)월 (\d+)일', 'parse': 'date_kr'}), ('2022-02-16', 1))


class Checks(unittest.TestCase):
    SYNTH_V = {'E002': 100, 'E003': 130, 'E007': 65, 'E008': 65, 'E009': 50, 'E013': 39, 'E014': 30, 'E015': 13, 'E016': 10, 'E012': 65000,
               'E018': -13, 'E026': 150, 'E027': 140, 'E028': 182, 'E029': 147, 'E030': 177, 'E031': 148, 'E032': 178, 'E033': 136, 'E034': 136,
               'E035': 180, 'E038': 136, 'E039': 148, 'E043': 190, 'E044': 200, 'E045': 190, 'E046': 260, 'E049': 2008500, 'E051': 175000000,
               'E052': 175000000, 'E055': 210, 'E056': 175, 'E057': 175, 'E060': 202, 'E061': 101, 'E062': 14, 'E063': 2, 'E064': 8}

    def test_synthetic_checks(self):
        c = {x['check_id']: x for x in c3_checks.checks(self.SYNTH_V, 1545000, {'guaranteed': 1545})}
        self.assertEqual(c['K01']['status'], 'derived_match')   # 비율 역산은 derived
        self.assertEqual(c['K07']['status'], 'match')
        self.assertEqual(c['K08']['status'], 'inequality_ok')     # 부등식은 일치로 세지 않는다
        self.assertEqual(c['K11']['status'], 'match')
        self.assertEqual(c['K13']['status'], 'conflict')
        self.assertEqual(c['K22']['status'], 'match')

    def test_real_results(self):
        self.assertEqual(RESULT['dev_spec']['ok'], RESULT['dev_spec']['n'])
        st = {c['check_id']: c['status'] for c in RESULT['checks']}
        self.assertEqual(st['K11'], 'mismatch')
        self.assertEqual(st['K13'], 'conflict')
        self.assertEqual(st['K20'], 'match')
        self.assertEqual(sum(RESULT['check_status_count'].values()), len(RESULT['checks']))


class Outputs(unittest.TestCase):
    def test_holdout_recorded_as_failed(self):
        h = RESULT['holdout_first_run']
        self.assertEqual(h['n'], 186)
        self.assertEqual(h['ok'], 0)
        self.assertFalse(h['rule_changed_after_holdout'])
        self.assertEqual(h['summary'] if 'summary' in h else FIRST['summary'], FIRST['summary'])

    def test_case_verdicts(self):
        cases = list(csv.DictReader(open(ROOT / 'case_matrix.csv', encoding='utf-8')))
        slot = [c for c in cases if c['counts_as_case'] == 'True']
        self.assertEqual(len(slot), 6)
        self.assertEqual(RESULT['slot_verdict_count'], {'supported': 1, 'conditional': 3, 'not_supported': 0, 'unavailable': 2})
        self.assertEqual(RESULT['event_counts']['site_level_performance_accuracy'], 'not_measured')

    def test_verdicts_follow_fixed_criteria(self):
        self.assertTrue(all(r['consistent'] for r in RESULT['criteria_consistency']), RESULT['criteria_consistency'])
        self.assertEqual(RESULT['event_counts']['actual_guarantee_performance_company_level_observed'], 0)

    def test_observation_contract(self):
        for o in OBS:
            self.assertIn(o['evidence_status'], ENUM)
            if o['field'].startswith('guarantee') or o['field'].startswith('guaranteed') or o['field'] in ('limit', 'guaranteed', 'completion_amount'):
                self.assertIsNone(o['outstanding_amount'], o['obs_id'])   # 보증은 차입금에 넣지 않는다
            if o['value'] is None:
                self.assertIn(o['evidence_status'], ENUM)

    def test_no_key_in_outputs(self):
        key = os.environ.get('DART_API_KEY') or os.environ.get('OPENDART_API_KEY') or os.environ.get('DART_KEY')
        for p in ROOT.glob('*'):
            if p.is_file():
                text = p.read_text(encoding='utf-8', errors='ignore')
                self.assertNotIn('crtfc_key=', text)
                if key:
                    self.assertNotIn(key, text)

    def test_request_rule(self):
        rs = RESULT['request_stats']
        self.assertEqual(rs['gap_rule_violations_5s'], 0)
        self.assertEqual(rs['failures'], 0)


if __name__ == '__main__':
    unittest.main()
