"""Targeted tests for bounded DART/KIND cost & duration integration."""
import json
import unittest
from pathlib import Path

from services.source_geo.batch_identification import identify
from services.source_geo.redevelopment_ingest import ingest_opendart_disclosures

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = ROOT / 'experiments' / 'dart-cost-duration-integration'


class DartCostDurationIntegrationTests(unittest.TestCase):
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

    def test_artifact_integrity_and_coverage_metrics(self):
        disclosures = json.loads((ARTIFACT_DIR / 'disclosures.json').read_text(encoding='utf8'))
        report = json.loads((ARTIFACT_DIR / 'coverage_report.json').read_text(encoding='utf8'))
        self.assertEqual(len(disclosures['records']), 89)
        self.assertEqual(report['ur_disclosures_clean'], 89)
        self.assertEqual(report['unique_projects'], 81)
        self.assertEqual(report['parsing_accuracy_over_89']['parsed_ok'], 89)
        self.assertEqual(report['matching_molit_1566']['in_scope_53']['matched'], 34)
        self.assertEqual(report['matching_urf_regional_catalog_1689']['in_scope_53']['matched'], 27)

    def test_ingest_opendart_disclosures_writes_snapshot_and_rows(self):
        executed = []

        class FakeCursor:
            rowcount = 89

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
        self.assertEqual(result['records'], 89)
        self.assertEqual(result['inserted'], 89)
        self.assertEqual(len(executed[1][2]), 89)


if __name__ == '__main__':
    unittest.main()
