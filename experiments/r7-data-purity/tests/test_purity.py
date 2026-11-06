import copy
import hashlib
import importlib.util
import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('r7_purity', ROOT / 'purity.py')
purity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(purity)


class PurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry, cls.sources = purity.load_packet()

    def case(self, cid='gaepo', changes=None):
        case = copy.deepcopy(next(c for c in self.registry['cases'] if c['id'] == cid))
        if changes:
            changes(case)
        return purity.assess(case, self.sources[case['source_id']], date(2026, 11, 6))

    def assert_inactive(self, result):
        for key in ['geometry', 'pnu', 'legal_area_m2', 'bcr_limit', 'far_limit']:
            self.assertIsNone(result[key], key)
        self.assertIs(result['rule_activation'], False)
        self.assertIs(result['product_activation'], False)
        self.assertEqual(result['legal_verdict'], 'needs_expert')

    def test_three_documentary_truth_cases(self):
        # Independently read official notice headers, not generated expectations.
        expected = {'gaepo': ('서울특별시 강남구', '2023-07-27', '서울특별시 고시 제2023-310호'),
                    'yeongtong': ('경기도 수원시', '2026-01-26', '경기도 수원시 고시 제2026-24호'),
                    'sajik': ('충청북도 청주시', '2016-01-15', '충청북도 청주시 고시 제2016-12호')}
        for cid, (jur, published, notice) in expected.items():
            with self.subTest(cid=cid):
                r = self.case(cid)
                self.assertEqual(r['jurisdiction'], jur)
                self.assertEqual(r['source']['published_at'], published)
                self.assertEqual(r['source']['notice_id'], notice)
                self.assertEqual(r['identity_status'], 'identity_verified')
                self.assertEqual(r['identity_scope'], 'dated_document_only')
                self.assertEqual(r['identity']['grade'], 'C')
                self.assert_inactive(r)

    def test_catalog_line_number_and_identity_oracle(self):
        expected = {'gaepo': (762, '개포주공5단지'), 'yeongtong': (26, '영통2구역(매탄주공4,5단지)'),
                    'sajik': (1558, '사직1')}
        for c in self.registry['cases']:
            row, name = expected[c['id']]
            self.assertEqual(c['catalog']['physical_csv_line'], row)
            self.assertEqual(c['catalog']['raw_fields']['구역명칭'], name)

    def test_same_name_other_jurisdiction_does_not_merge(self):
        r = self.case('sajik', lambda c: c.update(jurisdiction='부산광역시 동래구'))
        self.assertEqual(r['identity_status'], 'unverified')
        self.assertIn('jurisdiction_mismatch', r['identity_reasons'])
        self.assertEqual(r['catalog']['state'], 'limited')
        self.assert_inactive(r)

    def test_conflicting_identity_cannot_be_asserted_verified(self):
        r = self.case(changes=lambda c: c.update(identity_conflict=True))
        self.assertEqual(r['identity']['state'], 'blocked')
        self.assert_inactive(r)

    def test_name_geocoding_is_not_official_identity(self):
        r = self.case(changes=lambda c: c.update(identity_review='name_geocoded'))
        self.assertEqual(r['identity_status'], 'unverified')
        self.assert_inactive(r)

    def test_wrong_neighboring_project_rejected(self):
        r = self.case(changes=lambda c: c.update(official_name_anchor='개포주공6,7단지'))
        self.assertIn('official_name_mismatch', r['identity_reasons'])

    def test_source_date_mismatch_and_future_date(self):
        for value, reason in [('2023-07-28', 'notice_date_mismatch'), ('2027-01-01', 'invalid_source_time'),
                              (None, 'invalid_source_time')]:
            r = self.case(changes=lambda c: c['notice'].update(published_at=value))
            self.assertIn(reason, r['identity_reasons'])
            self.assert_inactive(r)

    def test_wrong_notice_version_rejected(self):
        r = self.case(changes=lambda c: c['notice'].update(id='서울특별시 고시 제2014-87호'))
        self.assertIn('notice_identity_mismatch', r['identity_reasons'])

    def test_pdf_map_not_vector_parcel_crosswalk(self):
        r = self.case('yeongtong')
        self.assertIn('raster_not_georeferenced_polygon', r['spatial']['reason_codes'])
        self.assertEqual(r['spatial']['grade'], 'D')
        self.assert_inactive(r)

    def test_wrong_polygon_pnu_area_and_flags_cannot_promote(self):
        def inject(c):
            c['spatial'].update(geometry={'type': 'Point', 'coordinates': [127, 37]}, pnu='1153010600100010003',
                                crs='EPSG:4326', legal_area_m2=42207.9, latest_boundary=True, verified=True)
            c['notice'].update(latest_verified=True, legal_effective_at=c['notice']['published_at'])
            c.update(rule_activation=True, bcr_limit=50, far_limit=300)
        r = self.case('yeongtong', inject)
        self.assertIn('unreviewed_pnu_rejected', r['spatial']['reason_codes'])
        self.assertIn('unreviewed_geometry_rejected', r['spatial']['reason_codes'])
        self.assertIn('unreviewed_effective_date_rejected', r['legal']['reason_codes'])
        self.assert_inactive(r)

    def test_management_notice_not_plan_change(self):
        r = self.case(changes=lambda c: c['notice'].update(kind='management_disposition_approval'))
        self.assertIn('notice_kind_mismatch', r['legal']['reason_codes'])
        self.assert_inactive(r)

    def test_historical_article_number_not_current_quantitative_rule(self):
        r = self.case('sajik')
        self.assertIn('historical_notice_only', r['legal']['reason_codes'])
        self.assertIn('transitional_rules_unverified', r['legal']['reason_codes'])
        self.assertIsNone(r['source']['legal_effective_at'])
        self.assert_inactive(r)

    def test_seoul_rule_not_copied_to_suwon(self):
        r = self.case('yeongtong', lambda c: c.update(rule_jurisdiction='서울특별시 강남구'))
        self.assertIn('cross_jurisdiction_rule_rejected', r['legal']['reason_codes'])

    def test_restricted_unknown_rights_block_identity_display(self):
        for rights in ['unknown', 'noncommercial_no_derivatives', None]:
            r = self.case(changes=lambda c: c.update(usage_rights=rights))
            self.assertEqual(r['identity']['grade'], 'D')
            self.assertIn('rights_unverified', r['identity_reasons'])
            self.assertEqual(r['catalog']['state'], 'limited')

    def test_hash_line_locator_and_authority_drift_fail_before_report(self):
        for mutation in ['raw', 'line', 'authority', 'binding', 'empty_anchors', 'missing_jurisdiction', 'catalog_binding']:
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory(dir=ROOT) as temp:
                target = Path(temp)
                self.assertTrue(target.resolve().is_relative_to(ROOT.resolve()))
                shutil.copytree(ROOT / 'raw', target / 'raw')
                for name in ['reviews.json', 'source_manifest.json']:
                    shutil.copyfile(ROOT / name, target / name)
                if mutation == 'raw':
                    with (target / 'raw/gaepo.html').open('ab') as f:
                        f.write(b' changed')
                elif mutation == 'authority':
                    m = json.loads((target / 'source_manifest.json').read_text(encoding='utf-8'))
                    m[0]['url'] = 'https://untrusted.example/573482'
                    (target / 'source_manifest.json').write_text(json.dumps(m), encoding='utf-8')
                else:
                    packet = copy.deepcopy(self.registry)
                    if mutation == 'line':
                        packet['cases'][0]['catalog']['physical_csv_line'] += 1
                    elif mutation == 'empty_anchors':
                        packet['cases'][0]['source_anchors'] = []
                    elif mutation == 'missing_jurisdiction':
                        packet['cases'].pop()
                    elif mutation == 'catalog_binding':
                        packet['cases'][0]['catalog']['snapshot_sha256'] = '0' * 64
                    else:
                        packet['cases'][0]['source_sha256'] = '0' * 64
                    (target / 'reviews.json').write_text(json.dumps(packet), encoding='utf-8')
                with self.assertRaises(ValueError):
                    purity.report(target)

    def test_live_failure_manifest_does_not_confuse_http_with_format(self):
        items = json.loads((ROOT / 'attachment_manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(len(items), 6)
        self.assertEqual(sum(i['acquired_expected_format'] for i in items), 1)
        self.assertEqual(sum(i['status'] == 500 for i in items), 5)
        self.assertEqual(next(i for i in items if i['acquired_expected_format'])['sha256'],
                         '081b8c2a78e4e61aa28d2d305728a26b88e60f1d6f1e3b8f85fb5cb2ed9dcf77')
        error = (ROOT / 'raw/download_error.html').read_bytes()
        self.assertEqual(hashlib.sha256(error).hexdigest(), 'ae5b2d94e48f4a007214bd09348915e86be6b41dd17e9d6743a2c02f54f1a85f')
        self.assertFalse(error.startswith(b'%PDF'))

    def test_saved_report_replays_exactly(self):
        saved = json.loads((ROOT / 'reports/results.json').read_text(encoding='utf-8'))
        self.assertEqual(saved, purity.report())
        self.assertEqual((saved['denominator'], saved['jurisdictions'], saved['dated_identity_verified']), (3, 3, 3))
        self.assertEqual((saved['spatial_verified'], saved['quantitative_legal_verified']), (0, 0))


if __name__ == '__main__':
    unittest.main()
