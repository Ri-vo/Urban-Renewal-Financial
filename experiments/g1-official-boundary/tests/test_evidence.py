import csv
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
spec = importlib.util.spec_from_file_location('g1_validate', ROOT / 'validate_gis.py')
gis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gis)


def read(name):
    return json.loads((ROOT / 'reports' / name).read_text(encoding='utf8'))


class EvidenceTests(unittest.TestCase):
    def test_independent_pnu_examples(self):
        for lot, expected in [('148-1', '1153010600101480001'),
                              ('172-205', '1153010600101720205'),
                              ('산30-22', '1153010600200300022')]:
            self.assertEqual(gis.pnu_from_lot(lot), expected)
        self.assertEqual(gis.pnu_from_lot('148'), '1153010600101480000')

    def test_invalid_lot_rejected(self):
        for lot in ['-1', 'abc', '0', '10000-1', '148-10000', '148-1-2']:
            with self.assertRaises(ValueError):
                gis.pnu_from_lot(lot)

    def test_crosswalk_is_dated_official_sample(self):
        with (ROOT / 'reports/parcel_crosswalk.csv').open(encoding='utf8', newline='') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(row['pnu'], gis.pnu_from_lot(row['lot']))
            self.assertEqual(row['membership_as_of'], '2021-04-14')
            self.assertEqual(row['wfs_exact_count'], '1')
            self.assertIn('2021-793', row['official_parcel_ref'])
            self.assertEqual(row['current_membership'], 'null')
            self.assertEqual(row['area_relative_error'], 'null')

    def test_wfs_provenance_and_redaction(self):
        entries = read('wfs_manifest.json')
        self.assertEqual(len(entries), 3)
        for e in entries:
            self.assertEqual(e['params']['key'], '[REDACTED]')
            self.assertIn(e['candidate_pnu'], e['params']['filter'])
            self.assertEqual(e['http_status'], 200)
            self.assertEqual(e['outcome'], 'success')
            self.assertEqual(e['record_count'], 1)
            self.assertRegex(e['saved_sha256'], r'^[a-f0-9]{64}$')

    def test_fallback_does_not_activate_geometry(self):
        d = read('g1_dataevidence.json')
        for key in ['boundary_geometry', 'area_relative_error', 'current_site_membership', 'commercial_reuse_approved']:
            self.assertIsNone(d[key])
        for key in ['geometry', 'parcel_ids', 'legal_site_area_m2', 'authoritative_rule']:
            self.assertIsNone(d['fields'][key]['value'])
            self.assertEqual(d['fields'][key]['evidence']['status'], 'unknown')
        self.assertFalse(d['parcel_geometry_exported'])
        self.assertFalse(d['followup']['request_submitted'])
        self.assertEqual(set(d['handoff']), {'X1', 'B1', 'DEV2'})

    def test_b1_field_compatibility(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((REPO / 'services/data_adapter/schema.json').read_text(encoding='utf8'))
        field_schema = {'$schema': schema['$schema'], '$defs': schema['$defs'], '$ref': '#/$defs/field'}
        validator = Draft202012Validator(field_schema)
        d = read('g1_dataevidence.json')
        for field in list(d['fields'].values()) + list(d['parcel_exact_match_count_fields'].values()):
            validator.validate(field)

    def test_nonpublic_approval_does_not_imply_boundary_change(self):
        d = read('approval_2026_metadata.json')
        self.assertEqual(d['document_no'], '도시개발과-8442')
        self.assertEqual(d['disclosure_status'], '비공개')
        self.assertEqual(d['original_text_available'], 'N')
        self.assertEqual(d['public_file_list'], [])
        self.assertIsNone(d['changes'])
        self.assertIsNone(d['boundary_changed'])

    def test_restricted_diagnostics_are_not_legal_area_truth(self):
        d = read('geometry_diagnostics.json')
        self.assertFalse(d['restricted_geometry_exported'])
        self.assertEqual(len(d['boundaries']), 2)
        for b in d['boundaries']:
            self.assertEqual(b['source_crs_epsg'], 5174)
            self.assertTrue(b['is_valid'])
            self.assertIsNone(b['legal_area_relative_error'])
            self.assertIsNone(b['legal_boundary_effective_at'])
        self.assertTrue(d['boundary_snapshot_comparison']['topologically_equal'])
        self.assertEqual(len(d['parcels']), 3)
        for p in d['parcels']:
            self.assertEqual(p['exact_pnu_count'], 1)
            self.assertIsNone(p['geometry_effective_at'])

    def test_source_manifest_and_no_geometry_publication(self):
        entries = {e['name']: e for e in read('source_access_manifest.json')}
        self.assertEqual(entries['2014.pdf']['status'], 500)
        self.assertEqual(entries['2014.pdf']['content_type'], 'text/html; charset=euc-kr')
        self.assertEqual(entries['2025-2.hwp']['sha256'], 'e7aac8696f7c57dfc6ea9fd0fe1f2b76c0429005661132d7a8a1f8cf0e7d260c')
        self.assertEqual(entries['seoul3480.pdf']['sha256'], '3dadcba08d26723ad08298ffc0609f1f0ca66a60a0568e45f1a014b8f87b0632')
        for file in ROOT.rglob('*'):
            self.assertNotIn(file.suffix.lower(), {'.zip', '.shp', '.dbf', '.shx', '.geojson', '.pdf', '.hwp'})


if __name__ == '__main__':
    unittest.main()
