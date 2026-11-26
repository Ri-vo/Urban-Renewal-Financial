"""R10-B1 오프라인 결정적 시험. 네트워크·원문(RAW 폴더) 없이 돈다.

합성(synthetic) 입력은 이름에 SYNTH를 붙였다. 실제 값 검증은 validation_results.json(원문 실행 결과)의 정합성만 본다.
"""
import csv
import hashlib
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from doc_text import to_lines, find  # noqa: E402
from extract import balances, guarantee_limit, maturity, extract  # noqa: E402
import ledger  # noqa: E402
from cases import CASES  # noqa: E402
from dart_fetch import sanitize  # noqa: E402
import pipeline  # noqa: E402

# 1차 동결(E001~E062, 파서 실행 전): 67effdeabd2e8dcfcaf89e3e2a0fb9f0b5c5175ce033ca6de3c7d66e10220621
# 2차 동결(E063~E071 추가, 해당 규칙 작성 전): 아래 값
FROZEN_EXPECTED_SHA = '7a818503a7a2fd12d2efd332772b97d853198a389dc66c4ba63269f17faba402'

SYNTH_XML = """<DOCUMENT><P>(단위: 천원)</P><TABLE><TR><TH>분류</TH><TH>대출잔액</TH></TR>
<TR><TE>기타사업</TE><TE>경기 합성시</TE><TE>주상복합</TE><TE>본PF</TE><TE>자금보충</TE><TE>150,000</TE><TE>100%</TE>
<TE>140,000</TE><TE>140,000</TE><TE>N ㈜합성시행</TE><TE>140,000</TE><TE>40,000</TE><TE>24.04~ 28.06</TE><TE>28.06.15</TE></TR>
</TABLE><P>(*1) 전기말 대출잔액 40,000천원은 브릿지론 대출잔액으로 2024년 4월 15일 본PF로 전환되었습니다.</P></DOCUMENT>"""

def _lf(data):
    """체크아웃 줄바꿈 설정(core.autocrlf)과 무관하게 비교하도록 CRLF를 LF로 맞춘다(11-26)."""
    return data.replace(b'\r\n', b'\n')


class DocText(unittest.TestCase):
    def test_rows_become_pipe_lines(self):
        lines = to_lines(SYNTH_XML)
        self.assertEqual(lines[0], '(단위: 천원)')
        self.assertTrue(lines[2].startswith('기타사업 | 경기 합성시 | 주상복합 | 본PF'))
        self.assertIn('2024년 4월 15일 본PF로 전환', lines[3])
        self.assertEqual([h[0] for h in find(lines, '본PF로 전환')], [4])


class Extract(unittest.TestCase):
    SYNTH_HL = '기타사업 | 경기 합성시 | 주상복합 | 본PF | 자금보충 | 150,000 | 100% | 140,000 | 140,000 | N ㈜합성시행 | 140,000 | 40,000 | 24.04~ 28.06 | 28.06.15 | PF Loan'
    SYNTH_KIND = '본PF | PF 1 | 경기 합성시 | 주상복합 | 자금보충 | 150,000 | 1.0000 | 148,640 | 148,640 | 148,640 | 40,000 | N ㈜합성시행 | 24.04~28.06 |  | 2028-06-15'
    SYNTH_NEW = 'PF 7 | 서울 합성구 | 주상복합 | 자금보충 | 200,000 | 1.00 | 190,500 | 190,500 | N | (주)합성 | 190,500 | 24.07 ~ 29.01 | 2029-01-15'
    SYNTH_PRIOR_FIRST = '경기도 합성시 | 공동주택 | 본PF | 일반보증 | 108,000 | 1.0000 | 108,000 | 합성조합 | 무 | 증권회사 | 0 | 90,000 | 26.05.22 - 28.05.22 | 2028-05-04'
    SYNTH_UNTIL_START = '정비사업 | 대구 합성구 | 공동주택 | 브릿지론 | 연대보증 | 4,988 | 100% | 4,988 | 4,988 | N 합성조합 | 4,988 | 4,988 | 21.07~ 공사착공시 | 공사착공시'

    def cells(self, line):
        return [c.strip() for c in line.split(' | ')]

    def test_two_balance_formats(self):
        self.assertEqual(balances(self.cells(self.SYNTH_HL), 2, 'current_first'), {'current': 140000, 'prior': 40000})
        self.assertEqual(balances(self.cells(self.SYNTH_KIND), 2, 'current_first'), {'current': 148640, 'prior': 40000})

    def test_single_balance_and_prior_first(self):
        self.assertEqual(balances(self.cells(self.SYNTH_NEW), 1, 'current_first'), {'current': 190500})
        self.assertEqual(balances(self.cells(self.SYNTH_PRIOR_FIRST), 2, 'prior_first'), {'current': 90000, 'prior': 0})
        self.assertEqual(balances(self.cells(self.SYNTH_UNTIL_START), 2, 'current_first')['current'], 4988)

    def test_limit_and_maturity(self):
        self.assertEqual(guarantee_limit(self.cells(self.SYNTH_HL)), 150000)
        self.assertEqual(guarantee_limit(self.cells(self.SYNTH_PRIOR_FIRST)), 108000)
        self.assertEqual(maturity(self.cells(self.SYNTH_HL)), '2028-06-15')
        self.assertEqual(maturity(self.cells(self.SYNTH_KIND)), '2028-06-15')

    def test_missing_row_fails_closed(self):
        with self.assertRaises(LookupError):
            extract(['무관한 줄'], {'row': '없는 사업지', 'method': 'limit'})
        with self.assertRaises(ValueError):
            balances(['숫자 없음'], 2, 'current_first')

    def test_conversion_footnote(self):
        lines = to_lines(SYNTH_XML)
        spec = {'row': '브릿지론 대출잔액으로', 'method': 'conversion_footnote'}
        self.assertEqual(extract(lines, dict(spec, which='date')), ('2024-04-15', 'L4'))
        self.assertEqual(extract(lines, dict(spec, which='amount')), (40000, 'L4'))


def _obs(case, facility, field, as_of, value, unit='KRW_thousand'):
    return {'case_id': case, 'facility_id': facility, 'field': field, 'as_of_date': as_of,
            'value': value, 'unit': unit, 'source_location': 'L1'}


class LedgerSynthetic(unittest.TestCase):
    def test_conflict_and_not_measured(self):
        obs = [
            _obs('SYNTH', 'B', 'outstanding_amount', '2023-12-31', 100),
            _obs('SYNTH', 'B', 'outstanding_amount', '2024-06-30', 120),
            _obs('SYNTH', 'B', 'maturity_date', '2024-06-30', '2024-07-12', 'date'),
            _obs('SYNTH', 'P', 'conversion_date', '2024-09-30', '2024-07-15', 'date'),
            _obs('SYNTH', 'P', 'converted_amount_stated', '2024-09-30', 100),
            _obs('SYNTH', 'P', 'outstanding_amount', '2024-09-30', 300),
        ]
        out = ledger.conversion_checks(obs, 'SYNTH', 'B', 'P')
        self.assertEqual(out['stated_vs_prior_year_end']['status'], 'pass')
        self.assertEqual(out['stated_vs_last_pre_conversion']['status'], 'conflict')
        self.assertEqual(out['conversion_vs_bridge_maturity']['days_conversion_minus_maturity'], 3)
        self.assertEqual(out['pf_minus_stated']['use_of_difference'], 'unknown')
        self.assertEqual(out['refinancing_conservation']['status'], 'not_measured')
        self.assertFalse(out['same_day_borrow_repay_assumed'])

    def test_no_conversion_observed(self):
        self.assertEqual(ledger.conversion_checks([], 'SYNTH', 'B', 'P')['status'], 'not_measured')


class CommittedOutputs(unittest.TestCase):
    def load(self, name):
        return json.loads((ROOT / name).read_text(encoding='utf-8'))

    def test_expected_values_frozen(self):
        body = (ROOT / 'expected_values.csv').read_bytes().replace(b'\r\n', b'\n')
        self.assertEqual(hashlib.sha256(body).hexdigest(), FROZEN_EXPECTED_SHA)

    def test_validation_consistency(self):
        res = self.load('validation_results.json')
        with open(ROOT / 'expected_values.csv', encoding='utf-8', newline='') as fh:
            n = len(list(csv.DictReader(fh)))
        self.assertEqual(res['denominator_expected_fields'], n)
        self.assertEqual(res['value_matches'], sum(r['value_match'] for r in res['rows']))
        self.assertEqual(res['expected_values_sha256'], FROZEN_EXPECTED_SHA)
        den = res['real_case_denominator']
        counted = [c for c in CASES if c['counts_as_candidate']]
        self.assertEqual(den['supported_real_conversions'], sum(c['verdict'] == 'supported' for c in counted))
        self.assertEqual(den['supported_conservative_excluding_caveats'],
                         sum(c['verdict'] == 'supported' and not c.get('caveat_flags') for c in counted))
        self.assertEqual(den['synthetic_cases'], 0)
        # 단서 있는 사례를 빼면 목표 3건에 못 미친다는 사실을 함께 남긴다
        self.assertEqual(den['target_met_conservative'], den['supported_conservative_excluding_caveats'] >= 3)
        self.assertIn('B1-06b', den['caveat_cases'])
        self.assertEqual(den['refinancing_conservation_error_rate'], 'not_measured')
        for chk in res['ledger_checks']:
            self.assertEqual(chk['refinancing_conservation']['status'], 'not_measured')
            self.assertFalse(chk['same_day_borrow_repay_assumed'])

    def test_observations_contract(self):
        obs = self.load('observations.json')['observations']
        for o in obs:
            self.assertIn(o['evidence_status'], ('observed', 'unknown', 'derived'))
            if o['evidence_status'] == 'unknown':
                self.assertIsNone(o['value'])
            self.assertNotEqual(o['field'], 'commitment_amount')  # 보증한도를 약정액으로 쓰지 않음
            self.assertTrue(o['source_version'].startswith('sha256:'))
        self.assertTrue(any(o['field'] == 'guarantee_limit' for o in obs))
        case_ids = {c['case_id'] for c in CASES}
        self.assertTrue({o['case_id'] for o in obs} <= case_ids)  # 사례 키가 case_matrix와 같다
        self.assertTrue(all(o['borrower_id'] for o in obs))

    def test_case_tables_regenerate_identically(self):
        with tempfile.TemporaryDirectory() as tmp:
            pipeline.write_case_tables(Path(tmp))
            for name in ('case_matrix.csv', 'coverage_gap.csv'):
                self.assertEqual(_lf((Path(tmp) / name).read_bytes()), _lf((ROOT / name).read_bytes()), name)

    def test_verdict_values(self):
        allowed = {'supported', 'conditional', 'not_supported', 'unavailable'}
        self.assertEqual(len([c for c in CASES if c['counts_as_candidate']]), 6)
        for c in CASES:
            self.assertIn(c['verdict'], allowed)
            if c['verdict'] != 'supported':
                self.assertIsNone(c['conversion_date'])  # 전환 미확인 사례에 전환일을 채우지 않음
        self.assertEqual(len({c['case_id'] for c in CASES}), len(CASES))

    def test_no_secret_in_tree(self):
        self.assertEqual(sanitize('https://x/api/list.json?crtfc_key=SECRET&corp_code=1'),
                         'https://x/api/list.json?corp_code=1')
        key = os.environ.get('DART_API_KEY') or os.environ.get('OPENDART_API_KEY') or os.environ.get('DART_KEY')
        for path in ROOT.rglob('*'):
            if path.is_file() and path.suffix in ('.py', '.csv', '.json', '.md'):
                text = path.read_text(encoding='utf-8')
                self.assertNotRegex(text, r'crtfc_key=[0-9a-f]{8,}', str(path))
                if key:
                    self.assertNotIn(key, text, str(path))


if __name__ == '__main__':
    unittest.main()
