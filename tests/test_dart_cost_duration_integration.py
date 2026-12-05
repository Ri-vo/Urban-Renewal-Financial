"""Targeted tests for nationwide DART/KIND cost & duration integration and latest-valid filtering."""
import json
import unittest
from pathlib import Path

from services.review_ui.disclosure_comparison import RETAINED_CONTRACTS
from services.source_geo.batch_identification import identify
from services.source_geo.redevelopment_ingest import ingest_opendart_disclosures

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'experiments' / 'dart-cost-duration-integration'


class NationwideDartIntegrationTests(unittest.TestCase):
    def test_identify_matches_opendart_disclosure_via_association_and_zone(self):
        catalog = [{
            'snapshot_id': 'urf:regional-catalog:test',
            'source_row': 42,
            'project_name': '광안A',
            'jurisdiction': ('부산광역시', '수영구'),
            'project_type': '1)재개발(주택정비)',
            'addresses': [],
        }]
        obs = [{
            'dataset': 'opendart:contract-disclosures',
            'edition': 'opendart:test',
            'record_id': '20261204800323',
            'names': ('광안A구역 재개발사업', '광안A구역 재개발정비사업조합'),
            'jurisdiction': ('부산광역시', '수영구'),
            'source_status': 'disclosure_available',
            'observation': {
                'project_name': '광안A구역 재개발사업',
                'source_site': '부산광역시 수영구 광안A구역 재개발사업',
                'borrower': '광안A구역 재개발정비사업조합',
            },
            'provenance': {'receipt_no': '20261204800323'},
        }]
        res = identify(catalog, obs)['results']
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]['status'], 'candidate')
        self.assertEqual(res[0]['candidates'][0]['catalog_id'], 'urf:regional-catalog:test:42')
        self.assertEqual(res[0]['candidates'][0]['method'], 'association_project_label')

    def test_retained_contracts_sql_excludes_superseded_and_terminated(self):
        self.assertIn("COALESCE(d.attributes->>'classification', '') <> 'termination'", RETAINED_CONTRACTS)
        self.assertIn("COALESCE((d.attributes->>'is_latest_valid')::boolean, true)", RETAINED_CONTRACTS)

    def test_nationwide_artifact_integrity_and_coverage_metrics(self):
        disclosures = json.loads((ARTIFACT_DIR / 'disclosures.json').read_text(encoding='utf8'))
        report = json.loads((ARTIFACT_DIR / 'coverage_report.json').read_text(encoding='utf8'))
        records = disclosures['records']
        self.assertEqual(len(records), 405)
        self.assertEqual(report['ur_disclosures_parsed'], 405)
        self.assertEqual(sum(1 for r in records if r['is_latest_valid']), report['latest_valid_disclosures'])
        self.assertEqual(report['latest_valid_disclosures'], 321)
        self.assertEqual(report['historical_superseded_disclosures'], 84)
        self.assertEqual(report['molit_1566_coverage']['unique_catalog_projects_matched'], 142)
        self.assertEqual(report['urf_regional_1689_coverage']['unique_catalog_projects_matched'], 111)

    def test_ingest_opendart_disclosures_supersedes_prior_snapshots_and_preserves_rows(self):
        executed = []

        class FakeCursor:
            rowcount = 405

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def execute(self, sql, params=None):
                executed.append(('execute', sql, params))

            def executemany(self, sql, batch):
                executed.append(('executemany', sql, list(batch)))

        class FakeTx:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

        class FakeConn:
            def transaction(self):
                return FakeTx()

            def cursor(self):
                return FakeCursor()

        result = ingest_opendart_disclosures(FakeConn(), ARTIFACT_DIR / 'disclosures.json')
        self.assertTrue(result['snapshot_id'].startswith('opendart:contract-disclosures:'))
        self.assertEqual(result['records'], 405)
        self.assertEqual(result['inserted'], 405)
        self.assertTrue(any("SET status='superseded'" in sql for kind, sql, _ in executed if kind == 'execute'))


if __name__ == '__main__':
    unittest.main()
