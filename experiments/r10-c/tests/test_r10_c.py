"""R10-C 종합 오프라인 시험. 하위 산출물(r10-c1~c4)만 읽는다(원문 캐시 불필요)."""
import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import rc_summary as R  # noqa: E402

RESULT = json.loads((ROOT / 'validation_results.json').read_text(encoding='utf-8'))
FREEZE = json.loads((ROOT / 'freeze_log.json').read_text(encoding='utf-8'))['steps']


class Summary(unittest.TestCase):
    def test_expected_frozen_before_code(self):
        digest = hashlib.sha256((ROOT / 'expected_values.csv').read_bytes().replace(b'\r\n', b'\n')).hexdigest()
        self.assertEqual(digest, FREEZE[-1]['files']['expected_values.csv'])

    def test_deterministic_rerun(self):
        cells = R.matrix()
        agg = R.aggregate(cells)
        self.assertEqual(json.loads(json.dumps(agg, ensure_ascii=False)), RESULT['family_aggregate'])

    def test_expected_and_pointers(self):
        self.assertEqual(RESULT['expected_ok'], RESULT['expected_n'])
        self.assertEqual(RESULT['pointer_check']['missing'], [])

    def test_slot_denominator(self):
        for fam, v in RESULT['family_aggregate'].items():
            self.assertEqual(sum(v[s] for s in R.STATUSES), 15, fam)
        self.assertEqual(len(R.SLOTS), 15)

    def test_shared_facilities_counted_once(self):
        shared = RESULT['facilities_shared_across_tasks']
        self.assertEqual(shared['ESC-BR2'], ['r10-c1', 'r10-c2'])
        self.assertEqual(len(set(RESULT['facilities_in_slots'])), len(RESULT['facilities_in_slots']))
        self.assertNotIn('TY-CO', RESULT['facilities_in_slots'])

    def test_yangji_scope(self):
        self.assertNotIn('양지5', ''.join(name for name, _, _ in R.SLOTS.values()))
        self.assertIn('C2-YJ5', [o['case_id'] for o in RESULT['off_slot_candidates']])

    def test_status_mapping_enum(self):
        obs = json.loads((ROOT / 'observations.json').read_text(encoding='utf-8'))['observations']
        self.assertTrue(all(o['evidence_status'] in {'observed', 'derived', 'assumed', 'unknown'} for o in obs))
        undated = [o for o in obs if o['evidence_status_child'] == 'observed_undated']
        self.assertTrue(undated and all(o['mapping_flag'].startswith('undated') for o in undated))

    def test_escalante_conflicts_listed_without_cause(self):
        self.assertEqual(len(RESULT['escalante_conflicts']), 3)
        self.assertTrue(all(c['status'] == 'conflict' for c in RESULT['escalante_conflicts']))


if __name__ == '__main__':
    unittest.main()
