"""Offline provenance and claim-boundary checks for the bounded official follow-up."""
import hashlib
import json
import subprocess
from decimal import Decimal
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
ARCHIVE_COMMIT = "d495398392d7189924ad128ebbc2ce16bc5c81e6"


def load(name):
    return json.loads((HERE / 'reports' / name).read_text(encoding='utf8'))


class OfficialResolutionTests(unittest.TestCase):
    def setUp(self):
        self.report = load('official_case_resolution.json')
        self.sources = load('official_resolution_sources.json')

    def test_closed_population_and_measurements_unchanged(self):
        self.assertEqual({1481, 447, 1443, 691, 1317},
                         {c['source_row'] for c in self.report['cases']})
        for path, expected in self.report['closed_measurement_sha256'].items():
            result = subprocess.run(
                ['git', '-C', str(ROOT), 'show', f'{ARCHIVE_COMMIT}:{path}'],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
            )
            self.assertEqual(0, result.returncode,
                             f'Archived Git blob unavailable: {ARCHIVE_COMMIT}:{path}; '
                             f'{result.stderr.decode("utf-8", errors="replace").strip()}')
            self.assertEqual(expected, hashlib.sha256(result.stdout).hexdigest(), path)

    def test_resolved_access_preserves_failed_handler_evidence(self):
        events = {e['event_id']: e for e in self.sources['events']}
        self.assertEqual(5, len(self.report['retrieval_blockers']))
        for item in self.report['retrieval_blockers']:
            self.assertEqual('retrieval_resolved', item['retrieval_state'])
            self.assertFalse(item['active_access_blocker'])
            self.assertEqual([500, 500], [e['http_status'] for e in item['original_POST_observations']])
            self.assertEqual('unknown', item['server_root_cause'])
            self.assertFalse(item['verification_promotion'])
            source = events[item['successful_alternative_event']]
            self.assertEqual(200, source['http_status'])
            self.assertEqual(item['successful_original_sha256'], source['sha256'])

    def test_partial_table_cannot_become_complete_membership(self):
        data = load('official_partial_parcel_crosscheck.json')
        self.assertEqual(37, len(data['records']))
        self.assertEqual(37, len({r['pnu'] for r in data['records']}))
        self.assertEqual(Decimal('7155.9'), sum(Decimal(r['listed_area_m2']) for r in data['records']))
        self.assertEqual(Decimal('6842.6'), Decimal(data['published_zone_area_m2']) - Decimal(data['listed_residential_area_m2']))
        for key in ('returned_features', 'exact_address_matches', 'valid_geometries', 'positive_area_intersections'):
            self.assertEqual(37, data[key])
        self.assertIsNone(data['whole_site_complete'])
        self.assertEqual('blocked', data['complete_schedule_validator']['state'])
        self.assertIsNone(data['complete_schedule_validator']['complete'])

    def test_lineage_sources_exist_without_assumed_legal_effect(self):
        events = {e['event_id'] for e in self.sources['events']}
        for node in self.report['lineage']:
            self.assertIsNone(node['effective_at'])
            self.assertTrue(set(node['source_events']) <= events)
        cases = {c['source_row']: c for c in self.report['cases']}
        self.assertIsNone(cases[447]['official_registry']['project_id'])
        self.assertEqual('missing_official_id', cases[447]['primary_blocker'])
        for row in (1443, 691, 1317):
            self.assertEqual('conflicting_version', cases[row]['primary_blocker'])

    def test_no_activation_or_confirmed_absence_from_missing_evidence(self):
        for case in self.report['cases']:
            self.assertFalse(case['confirmed_absence'])
            self.assertFalse(case['official_boundary_verified'])
            self.assertFalse(case['complete_schedule_verified'])
            self.assertFalse(case['rule_activation'])
            self.assertEqual('needs_expert', case['legal_verdict'])
            for field in ('product_geometry', 'product_parcel_ids', 'legal_site_area_m2'):
                self.assertIsNone(case[field])
        self.assertFalse(self.report['product_claims_activated'])

    def test_execution_accounting_and_feedback_scope(self):
        new = [e for e in self.sources['events'] if e['acquisition_scope'] == 'new']
        self.assertEqual(32, len(new))
        self.assertEqual(30, sum(e.get('http_status') == 200 for e in new))
        entries = {e['id']: e for e in load('error_feedback.json')['entries']}
        for key in ('R8C-08', 'R8C-11'):
            self.assertEqual('RESOLVED', entries[key]['status'])
        for i in range(1, 6):
            self.assertEqual('BLOCKED', entries[f'R8E-{i:02}']['status'])


if __name__ == '__main__':
    unittest.main()
