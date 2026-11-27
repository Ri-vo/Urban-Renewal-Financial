"""R10-B 종합 오프라인 시험: 종합 수치가 B1·B2 산출물에서 결정적으로 다시 계산되는지 본다."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import rb_summary  # noqa: E402

RESULT = json.loads((ROOT / 'validation_results.json').read_text(encoding='utf-8'))

def _lf(data):
    """체크아웃 줄바꿈 설정(core.autocrlf)과 무관하게 비교하도록 CRLF를 LF로 맞춘다(11-26)."""
    return data.replace(b'\r\n', b'\n')


class Summary(unittest.TestCase):
    def setUp(self):
        self.b1, self.b2, self.v1, self.v2 = rb_summary.load()
        self.slots = rb_summary.slot_table(self.b1, self.b2)
        self.extra = rb_summary.out_of_slot(self.b1, self.b2)

    def test_fifteen_slots_one_status_each(self):
        self.assertEqual([r['slot'] for r in self.slots], [f'B{i:02d}' for i in range(1, 16)])
        self.assertEqual(len({r['case_id'] for r in self.slots}), 15)
        c = RESULT['counts']
        self.assertEqual(sum(c['by_primary_class'].values()), 15)

    def test_counts_recomputed_from_subtasks(self):
        self.assertEqual(rb_summary.counts(self.slots, self.extra, self.v1), RESULT['counts'])
        c = RESULT['counts']
        self.assertEqual(c['normal_conversion_in_15_slots'], 2)
        self.assertEqual(c['normal_conversion_incl_out_of_slot_fixed_criteria'], self.v1['real_case_denominator']['supported_real_conversions'])
        self.assertEqual(c['normal_conversion_incl_out_of_slot_conservative'],
                         self.v1['real_case_denominator']['supported_conservative_excluding_caveats'])
        self.assertEqual(c['delay_extension_failure_in_15_slots']['conversion_failed_explicit'], 0)
        self.assertEqual(c['synthetic_cases'], 0)

    def test_b06_is_yangji5_not_yangji7(self):
        b06 = next(r for r in self.slots if r['slot'] == 'B06')
        self.assertEqual(b06['case_id'], 'B2-06')
        self.assertIn('B1-06b', [r['case_id'] for r in self.extra])

    def test_mb1_same_day_and_missing(self):
        rows = {r['case_id']: r for r in RESULT['mb1_link']}
        self.assertEqual(rows['B1-01']['mb1_condition'], 'no_flag')       # 0일
        self.assertEqual(rows['B1-02']['mb1_condition'], 'review_risk')   # +3일, 그래도 정상 전환
        self.assertEqual(rows['B2-05']['mb1_condition'], 'not_evaluable_missing_date')

    def test_outputs_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            rb_summary.write_csv(Path(tmp) / 'case_matrix.csv', self.slots + self.extra)
            self.assertEqual(_lf((Path(tmp) / 'case_matrix.csv').read_bytes()), _lf((ROOT / 'case_matrix.csv').read_bytes()))


if __name__ == '__main__':
    unittest.main()
