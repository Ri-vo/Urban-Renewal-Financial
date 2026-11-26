"""R10-B2 오프라인 결정적 시험. 네트워크·원문(RAW 폴더) 없이 돈다.

합성 입력은 이름에 SYNTH를 붙였다. 실제 값 검증은 validation_results.json(원문 실행 결과)의 정합성만 본다.
"""
import csv
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parent / 'r10-b1'))

from doc_text import to_lines  # noqa: E402
import b2_extract as bx  # noqa: E402
import b2_ledger  # noqa: E402
import b2_cases  # noqa: E402
import b2_specs  # noqa: E402
from b2_holdout_specs import HOLDOUT_SPECS  # noqa: E402

def _lf(data):
    """체크아웃 줄바꿈 설정(core.autocrlf)과 무관하게 비교하도록 CRLF를 LF로 맞춘다(11-26)."""
    return data.replace(b'\r\n', b'\n')


def sha(path, first_lines=None):
    data = Path(path).read_bytes().replace(b'\r\n', b'\n')
    if first_lines:
        data = b'\n'.join(data.split(b'\n')[:first_lines]) + b'\n'
    return hashlib.sha256(data).hexdigest()


FREEZE = json.loads((ROOT / 'freeze_log.json').read_text(encoding='utf-8'))
STEPS = {s['step']: s for s in FREEZE['steps']}
RESULT = json.loads((ROOT / 'validation_results.json').read_text(encoding='utf-8'))
OBS = json.loads((ROOT / 'observations.json').read_text(encoding='utf-8'))['observations']

SYNTH_NOTICE = """<P>정정신고(보고)</P><TABLE>
<TR><TD>4. 기타 투자판단과 관련한 중요사항</TD><TD>3. 일부(9,000백만원) 상환 후, 차입기간 연장(12개월)</TD><TD>3. 일부(1,000백만원) 상환 후, 차입기간 연장(6개월)</TD></TR></TABLE>
<TABLE><TR><TD>1. 차입내역</TD><TD>차입금액(원)</TD><TD>11,000,000,000</TD></TR>
<TR><TD>차입기간</TD><TD>차입일</TD><TD>2030-01-02</TD></TR><TR><TD>상환일</TD><TD>-</TD></TR>
<TR><TD>4. 기타 투자판단과 관련한 중요사항</TD><TD>3. 합성 브릿지 만기도래에 따라 일부(1,000백만원) 상환 후, 차입기간 연장(6개월)의 건. 2030.02.03. 2.5억원을 추가 상환</TD></TR>
</TABLE>"""

SYNTH_LENDERS = """<TABLE>
<TR><TD>단기차입금</TD><TD>합성신용협동조합</TD><TD>-</TD><TD>-</TD><TD>-</TD><TD>4,000</TD></TR>
<TR><TD>둘째신용협동조합</TD><TD>-</TD><TD>-</TD><TD>-</TD><TD>1,000</TD></TR></TABLE><P>(2) 장기</P><TABLE>
<TR><TD>장기차입금</TD><TD>합성신용협동조합(*1)</TD><TD>6.50%</TD><TD>2031-05-17</TD><TD>3,900</TD><TD>-</TD><TD>만기일시상환</TD></TR>
<TR><TD>둘째신용협동조합(*1)</TD><TD>6.50%</TD><TD>2031-05-17</TD><TD>1,000</TD><TD>-</TD></TR>
<TR><TD>합 계</TD><TD>4,900</TD><TD>-</TD></TR></TABLE>"""


class Freeze(unittest.TestCase):
    def test_criteria_and_registry_unchanged(self):
        self.assertEqual(sha(ROOT / 'b2_criteria.json'), STEPS[1]['sha256'])
        self.assertEqual(sha(ROOT / 'holdout_registry.json'), STEPS[2]['sha256'])

    def test_expected_values_frozen_in_two_steps(self):
        # 1차: dev 97행(헤더 포함 98줄)은 규칙 작성 전, 2차: holdout 18행 추가 뒤 전체
        self.assertEqual(sha(ROOT / 'expected_values.csv', first_lines=98), STEPS[3]['sha256'])
        self.assertEqual(sha(ROOT / 'expected_values.csv'), STEPS[5]['sha256'])

    def test_rules_unchanged_since_holdout(self):
        files = STEPS[4]['files']
        for name, digest in files.items():
            self.assertEqual(sha(ROOT / name), digest, name)

    def test_holdout_specs_use_only_frozen_constants(self):
        registry = json.loads((ROOT / 'holdout_registry.json').read_text(encoding='utf-8'))
        receipts = {f['rcept_no'] for f in registry['filings']}
        self.assertEqual({s[4][:14] for s in HOLDOUT_SPECS}, receipts)
        dev_receipts = {s[4][:14] for s in b2_specs.SPECS}
        self.assertFalse(receipts & dev_receipts)


class NoticeRules(unittest.TestCase):
    lines = to_lines(SYNTH_NOTICE)

    def test_last_block_wins_over_correction_table(self):
        spec = dict(b2_specs.REPAID)
        self.assertEqual(bx.extract(self.lines, spec)[0], 1_000_000_000)
        first = dict(spec, last=False)
        self.assertEqual(bx.extract(self.lines, first)[0], 9_000_000_000)  # 정정표 정정전 칸(오답)

    def test_amount_dates_and_dash(self):
        self.assertEqual(bx.extract(self.lines, b2_specs.AMOUNT)[0], 11_000_000_000)
        self.assertEqual(bx.extract(self.lines, b2_specs.START)[0], '2030-01-02')
        self.assertIsNone(bx.extract(self.lines, b2_specs.MATURITY)[0])  # '-' → None
        self.assertEqual(bx.extract(self.lines, b2_specs.EXT_MONTHS)[0], 6)

    def test_korean_money_units(self):
        self.assertEqual(bx.korean_money('4.4', '억'), 440_000_000)
        self.assertEqual(bx.korean_money('20.3', '억원'), 2_030_000_000)
        self.assertEqual(bx.korean_money('6,000', '백만원'), 6_000_000_000)
        spec = {'row': b2_specs.OTHER, 'method': 'regex_money', 'pattern': r'\d{4}\.\d{2}\.\d{2}\. ([\d.]+)(억)원을 추가 상환', 'last': True}
        self.assertEqual(bx.extract(self.lines, spec)[0], 250_000_000)

    def test_fail_closed(self):
        with self.assertRaises(LookupError):
            bx.extract(['무관한 줄'], b2_specs.AMOUNT)
        with self.assertRaises(ValueError):
            bx.extract(['4. 기타 투자판단과 관련한 중요사항 | 상환 문구 없음'], b2_specs.REPAID)


class TableRules(unittest.TestCase):
    def test_lender_sum_skips_undated_table(self):
        lines = to_lines(SYNTH_LENDERS)
        spec = {'method': 'lender_sum', 'names': '신용협동조합', 'which': 'current'}
        self.assertEqual(bx.extract(lines, spec)[0], 4_900)
        self.assertEqual(bx.extract(lines, dict(spec, which='prior'))[0], 0)  # '-' → 0
        rate = {'method': 'lender_row', 'names': '신용협동조합', 'row_name': '합성신용', 'field': 'rate'}
        self.assertEqual(bx.extract(lines, rate)[0], '6.50%')

    def test_flow_period_number_after(self):
        flow = ['합성조합 | 합성저축 | 브릿지대출 | 4,918 | 4,918 | (25) | (25) | 4,893 | 4,893']
        self.assertEqual(bx.extract(flow, {'row': '^합성조합', 'method': 'flow_change'})[0], -25)
        row = ['서울합성구 | 업무시설 | 브릿지론 | 연대보증 | 100,800 | 100 | 100,800 | ㈜합성 | 종속기업 | 금융회사 | 68,681 | 67,939 | 25.11.19~27.11.19 | - | -']
        self.assertEqual(bx.extract(row, {'row': '^서울합성구', 'method': 'period_range'})[0], '2025-11-19~2027-11-19')
        self.assertEqual(bx.extract(row, {'row': '^서울합성구', 'method': 'number_after', 'keyword': '연대보증'})[0], 100800)
        self.assertEqual(bx.extract(row, {'row': '^서울합성구', 'method': 'balance', 'which': 'current'})[0], 68681)


class Ledger(unittest.TestCase):
    @staticmethod
    def synth(field, as_of, value, unit='KRW', doc='SYNTH'):
        return {'case_id': 'B2-05', 'facility_id': 'DI-BRIDGE', 'field': field, 'as_of_date': as_of, 'value': value,
                'unit': unit, 'source_document_id': doc, 'split': 'dev', 'event_date': None}

    def test_principal_chain_pass_fail(self):
        obs = [self.synth('borrowing_amount', '2030-01-01', 100), self.synth('borrowing_amount', '2031-01-01', 90),
               self.synth('repayment_stated_amount', '2031-01-01', 10), self.synth('borrowing_amount', '2032-01-01', 85),
               self.synth('repayment_stated_amount', '2032-01-01', 4)]
        chain = b2_ledger.principal_chain(obs)
        self.assertEqual([c['status'] for c in chain], ['pass', 'fail'])
        self.assertEqual(chain[1]['residual_krw'], 1)

    def test_mb1_flag_counterexamples(self):
        self.assertEqual(b2_ledger.mb1_flag('2027-11-19', '2027-06-10'), 'no_flag')
        self.assertEqual(b2_ledger.mb1_flag('2027-06-10', '2027-06-10'), 'no_flag')  # 같은 날은 위험 아님(명시 조건 >)
        self.assertEqual(b2_ledger.mb1_flag('2027-06-10', '2027-06-11'), 'review_risk')
        self.assertEqual(b2_ledger.mb1_flag('2028-05-17', None), 'not_evaluable_missing_date')


class RealRunConsistency(unittest.TestCase):
    def test_accuracy_and_holdout_first_run(self):
        self.assertEqual(RESULT['dev']['value_matches'], RESULT['dev']['denominator_expected_fields'])
        self.assertEqual(RESULT['holdout']['denominator_expected_fields'], 18)
        self.assertEqual(RESULT['holdout']['value_matches'], RESULT['holdout_first_run']['holdout']['value_matches'])
        self.assertEqual(RESULT['holdout']['locator_matches'], RESULT['holdout_first_run']['holdout']['locator_matches'])
        self.assertEqual(RESULT['extraction_errors'], [])

    def test_denominators_and_not_measured(self):
        d = RESULT['real_case_denominator']
        self.assertEqual(d['slots_in_denominator'], d['supported'] + d['conditional'] + d['not_supported'] + d['unavailable'])
        self.assertEqual(d['conversion_failed_real_n'], 0)
        self.assertEqual(d['conversion_failed_error_rate'], 'not_measured')
        self.assertEqual(d['synthetic_cases'], 0)
        self.assertEqual(RESULT['ledger_checks']['summary']['interest_fee_conservation'], 'not_measured')

    def test_observations_have_provenance_and_no_assumed(self):
        self.assertTrue(OBS)
        for o in OBS:
            self.assertIn(o['evidence_status'], ('observed', 'derived', 'unknown'))
            if o['value'] is not None:
                self.assertTrue(o['source_location'].startswith('L'))
                self.assertTrue(o['source_version'].startswith('sha256:'))

    def test_case_tables_regenerate_deterministically(self):
        import b2_pipeline
        with tempfile.TemporaryDirectory() as tmp:
            b2_pipeline.write_case_tables(Path(tmp))
            for name in ('case_matrix.csv', 'coverage_gap.csv'):
                self.assertEqual(_lf((Path(tmp) / name).read_bytes()), _lf((ROOT / name).read_bytes()), name)

    def test_every_case_has_verdict_from_criteria(self):
        allowed = set(json.loads((ROOT / 'b2_criteria.json').read_text(encoding='utf-8'))['case_verdicts'])
        for c in b2_cases.CASES:
            self.assertIn(c['verdict'], allowed)


class Secrets(unittest.TestCase):
    def test_no_key_in_outputs(self):
        key = next((os.environ[k] for k in ('DART_API_KEY', 'OPENDART_API_KEY', 'DART_KEY') if os.environ.get(k)), None)
        for path in list(ROOT.rglob('*')) + list((ROOT.parent / 'r10-b').rglob('*')):
            if path.is_file() and path.suffix in ('.csv', '.json', '.md', '.py'):
                text = path.read_text(encoding='utf-8')
                if key:
                    self.assertNotIn(key, text, str(path))
        with open(ROOT / 'source_manifest.csv', encoding='utf-8') as fh:
            for row in csv.DictReader(fh):
                self.assertNotIn('crtfc_key', row['api_url_sanitized'])


if __name__ == '__main__':
    unittest.main()
