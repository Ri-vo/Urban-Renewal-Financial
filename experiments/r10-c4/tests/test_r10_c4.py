"""R10-C4 오프라인 결정적 시험. 네트워크·원문 캐시 없이 돈다. 합성 입력은 SYNTH."""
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
sys.path.insert(0, str(ROOT.parent / 'r10-c3'))
import c4_checks  # noqa: E402
from c4_specs import SPECS  # noqa: E402
from c3_specs import SPECS as C3_SPECS  # noqa: E402

ENUM = {'observed', 'derived', 'assumed', 'unknown'}
FREEZE = json.loads((ROOT / 'freeze_log.json').read_text(encoding='utf-8'))['steps']
RESULT = json.loads((ROOT / 'validation_results.json').read_text(encoding='utf-8'))
OBS = json.loads((ROOT / 'observations.json').read_text(encoding='utf-8'))['observations']
REG = json.loads((ROOT / 'holdout_registry.json').read_text(encoding='utf-8'))
C3REG = json.loads((ROOT.parent / 'r10-c3' / 'holdout_registry.json').read_text(encoding='utf-8'))
FIRST = json.loads((ROOT / 'holdout_first_run.json').read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()


class FreezeOrder(unittest.TestCase):
    def test_hashes(self):
        latest = {}
        for s in FREEZE:
            latest.update(s['files'])
        for name, digest in latest.items():
            path = ROOT / name if (ROOT / name).exists() else ROOT.parent / 'r10-c3' / name
            self.assertEqual(sha(path), digest, name)

    def test_order_and_separation(self):
        at = {s['step']: datetime.fromisoformat(s['at']) for s in FREEZE}
        self.assertLess(at[1], at[2])
        self.assertLess(at[2], at[3])
        self.assertLess(at[3], at[4])
        self.assertLess(at[4], datetime.fromisoformat(FIRST['run_at']))
        self.assertNotEqual(REG['filings'][0]['rcept_no'], C3REG['filings'][0]['rcept_no'])  # C3·C4 holdout은 다른 공시
        dev_sources = {s[:14] for s, _ in SPECS.values()} | {s[:14] for s, _ in C3_SPECS.values()}
        self.assertNotIn(REG['filings'][0]['rcept_no'], dev_sources)


class Checks(unittest.TestCase):
    SYNTH = {'F002': 30, 'F003': 25, 'F005': '2025-06-05', 'F007': '2025-12-05', 'F008': '2026-05-04', 'F010': -25, 'F012': 90, 'F013': 108,
             'F015': '26.05.22 - 28.05.22', 'F018': 108, 'F020': 108000, 'F022': 70000, 'F023': 84000, 'F035': 70, 'F037': 672, 'F038': 560,
             'F044': 40, 'F046': 40000, 'F047': '24.04.15', 'F048': '2024년 4월 15일 본PF로 전환', 'F051': 1645, 'F052': '2022-10-28', 'F055': 1708,
             'F059': 1644, 'F066': '만기가 2027년 5월 30일로'}

    def test_synthetic(self):
        c = {x['check_id']: x for x in c4_checks.checks(self.SYNTH, {'E066': '2027-05-30'})}
        self.assertEqual(c['L03']['status'], 'match')
        self.assertEqual(c['L04']['observed'], 2)
        self.assertEqual(c['L06']['observed'], 18)
        self.assertEqual(c['L07']['status'], 'match')
        self.assertEqual(c['L08']['status'], 'match')
        self.assertEqual(c['L12']['status'], 'conflict')
        self.assertEqual(c['L14']['observed'], -1)
        self.assertEqual(c['L17']['status'], 'match')

    def test_dedupe_counts_once(self):
        d = {x['facility_id']: x for x in c4_checks.dedupe(self.SYNTH)}
        self.assertEqual(d['BD-BR']['counted_as'], 1)
        self.assertEqual(d['BD-BR']['double_count_if_summed_kcw'], 80000)


class Outputs(unittest.TestCase):
    def test_results(self):
        self.assertEqual(RESULT['dev_spec']['ok'], RESULT['dev_spec']['n'])
        h = RESULT['holdout_first_run']
        self.assertEqual((h['ok'], h['n']), (15, 40))
        self.assertEqual(h['field_accuracy_on_found_rows']['accuracy'], 1.0)
        self.assertFalse(h['rule_changed_after_holdout'])
        self.assertEqual(RESULT['refinancing_counts']['executed_observed'], 1)
        self.assertEqual(RESULT['slot_verdict_count'], {'supported': 2, 'conditional': 3, 'not_supported': 0, 'unavailable': 1})

    def test_verdicts_follow_fixed_criteria(self):
        self.assertTrue(all(r['consistent'] for r in RESULT['criteria_consistency']), RESULT['criteria_consistency'])

    def test_cases(self):
        cases = list(csv.DictReader(open(ROOT / 'case_matrix.csv', encoding='utf-8')))
        self.assertEqual(len(cases), 6)
        self.assertEqual({c['case_id'] for c in cases}, {'C4-C02', 'C4-C05', 'C4-C04', 'C4-C13', 'C4-C15', 'C4-C14'})

    def test_observation_contract(self):
        for o in OBS:
            self.assertIn(o['evidence_status'], ENUM)
            if o['field'] in ('guarantee_limit', 'guaranteed_amount', 'guaranteed_amount_kcw', 'guaranteed', 'limit'):
                self.assertIsNone(o['outstanding_amount'])

    def test_no_key(self):
        key = os.environ.get('DART_API_KEY') or os.environ.get('OPENDART_API_KEY') or os.environ.get('DART_KEY')
        for p in ROOT.glob('*'):
            if p.is_file():
                t = p.read_text(encoding='utf-8', errors='ignore')
                self.assertNotIn('crtfc_key=', t)
                if key:
                    self.assertNotIn(key, t)


if __name__ == '__main__':
    unittest.main()
