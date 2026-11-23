from copy import deepcopy
from fractions import Fraction
import unittest
from unittest.mock import patch

from services.data_adapter.service import digest, read_json
from services.review_ui.buildinghub_history import compare_snapshots
from services.review_ui.legal_history import GOCHEOK_QUERY, HUB_BASELINE, HUB_CURRENT
from services.review_ui.legal_notices import attach_legal_notices
from services.review_ui.selection import select_source
from services.review_ui.sources import inspect


SITE = 'seoul:OA-22856:1081'


class LegalHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = inspect('recorded')['response']
        cls.evidence = cls.source['legal_notice_evidence']
        cls.history = cls.evidence['history']
        cls.old = [page for page in read_json(HUB_BASELINE)['events']
                   if page['case'] == 'gocheok_children' and page['operation'] == 'housing_building']
        cls.new = [page for page in read_json(HUB_CURRENT)['pages'] if page['operation'] == 'housing_building']

    def test_legacy_payload_and_original_notice_provenance(self):
        self.assertEqual(len(self.evidence['notices']), 2)
        self.assertEqual([(x['edition'], x['publication_date'], x['pdf_page'], x['section'])
                          for x in self.history['notices']],
                         [('2018-257', '2018-12-20', 20, '7'), ('2022-121', '2022-07-21', 33, '6'),
                          ('2025-134', '2025-08-14', 4, '6')])
        self.assertEqual(self.evidence['version'], digest({key: value for key, value in self.evidence.items()
                                                           if key != 'version'}))

    def test_between_edition_deltas_and_attribution_boundaries(self):
        first, later = self.history['edition_comparisons']
        self.assertEqual(first['delta']['gross_floor_area_m2'], '2042.7969')
        self.assertEqual(first['delta']['building_footprint_m2'], '162.4127')
        self.assertEqual(first['delta']['building_coverage_ratio_pct'], '0.48')
        self.assertEqual(first['attributed_approval'], '2022-121')
        self.assertEqual(later['delta']['gross_floor_area_m2'], '0.8762')
        self.assertEqual(later['delta']['building_footprint_m2'], '61.6360')
        self.assertEqual(later['delta']['floor_area_ratio_pct'], '0.00')
        self.assertIsNone(later['attributed_approval'])
        self.assertEqual([row['section'] for row in self.history['explicit_changes']], ['8', '8'])

    def test_nonpublic_and_missing_original_maintain_unknown_effective_dates(self):
        events = self.history['events']
        self.assertEqual([x['date'] for x in events if x['id'] is None],
                         ['2024-09-23', '2025-01-14', '2025-02-28', '2025-03-17'])
        self.assertTrue(all(x['document_status'] == 'original_not_obtained' for x in events if x['id'] is None))
        self.assertEqual(events[-1]['id'], '도시개발과-8442')
        self.assertEqual(events[-1]['document_status'], 'official_nonpublic')
        self.assertEqual(events[-1]['date_kind'], 'production')
        self.assertIsNone(events[-1]['effective_date'])
        self.assertIsNone(self.evidence['change_record']['change_details'])

    def test_bcr_original_figures_and_far_publication(self):
        bcr = [row for row in self.history['ratios'] if row['metric'] == 'BCR']
        # Fraction oracle takes the transcribed PDF table values directly.
        for row, site, footprint, expected in zip(bcr, ('33672.8', '33672.80', '33672.80'),
                                                  ('6596.28', '6758.6927', '6820.3287'),
                                                  ('19.59', '20.07', '20.25')):
            self.assertEqual(Fraction(row['exact_fraction']), 100 * Fraction(footprint) / Fraction(site))
            self.assertEqual(row['approved_value'], expected)
            self.assertEqual(row['calculated_percent'], expected)
        for row in (row for row in self.history['ratios'] if row['metric'] == 'FAR'):
            self.assertEqual(row['approved_value'], '269.80')
            self.assertEqual(row['reason'], 'far_floor_area_missing')
            self.assertIsNone(row['calculated_percent'])
            self.assertIsNone(row['limit_comparison']['delta'])

    def test_buildinghub_original_captures(self):
        hub = self.history['buildinghub']
        records = {row['operation']: row for row in hub['comparisons']}
        self.assertEqual(records['housing_approval']['counts'], [1, 1])
        self.assertEqual(records['housing_building']['counts'], [29, 29])
        self.assertEqual(records['building_permit']['counts'], [7, 8])
        self.assertEqual(records['permit_building']['counts'], [17, 18])
        self.assertEqual(records['building_permit']['modified'], [
            dict(record_id='1000000000000000888615', fields={'crtnDay': ['2026-02-11', '2026-10-13']})])
        self.assertEqual(records['building_permit']['raw_date_coverage'], [False, True])
        self.assertEqual(records['building_permit']['added'], ['1000000000000001043652'])
        self.assertEqual(records['permit_building']['added'], ['1000000000000002130073'])
        self.assertTrue(all(row['official_amendment'] is None and row['collection_complete'] == [True, True]
                            for row in records.values()))
        self.assertEqual(hub['reconciliation']['candidate_gross_delta_m2'], '16.3370')
        self.assertEqual(hub['reconciliation']['buildinghub_m2']['vlRatEstmTotArea'], '90848.5408')
        self.assertEqual(hub['reconciliation']['state'], 'unresolved')

    def test_partial_different_scope_and_reverse_time_suppress_diffs(self):
        changed_query = deepcopy(self.new)
        for page in changed_query:
            page['params']['ji'] = '0002'
        for before, after, reason in (
                (self.old[:1], self.new, 'incomplete_collection'),
                (self.old, changed_query, 'incompatible_query_scope'),
                (self.new, self.old, 'capture_order_unverified'),
                ([], self.new, 'missing_capture')):
            with self.subTest(reason=reason):
                result = compare_snapshots(before, after, 'housing_building')
                self.assertEqual(result['reason'], reason)
                for key in ('counts', 'added', 'removed', 'modified', 'official_amendment'):
                    self.assertIsNone(result[key])

    def test_rejects_two_compatible_collections_from_a_different_parcel(self):
        earlier, later = deepcopy(self.old), deepcopy(self.new)
        for page in earlier + later:
            page['params']['ji'] = '0002'
            for row in page['records']:
                row['pnu'] = '1153010600101480002'
        result = compare_snapshots(earlier, later, 'housing_building', expected_query=GOCHEOK_QUERY)
        self.assertEqual(result['reason'], 'incompatible_query_scope')
        self.assertIsNone(result['counts'])

    def test_detects_removed_id_area_and_raw_date_changes(self):
        earlier, later = deepcopy(self.new), deepcopy(self.new)
        for page in later:
            page['retrieved_at'] = '2026-11-23T10:00:00+00:00'
        row = later[0]['records'][0]
        row['values']['archArea'] = '0.001'
        row['raw_dates']['crtnDay'] = 'invalid-new-raw-date'
        removed = later[-1]['records'].pop()
        for page in later:
            page['pagination']['total'] -= 1
        result = compare_snapshots(earlier, later, 'housing_building')
        self.assertEqual(result['removed'], [removed['record_id']])
        self.assertEqual(result['raw_date_coverage'], [True, True])
        self.assertEqual(result['modified'][0]['fields'], {
            'archArea': [earlier[0]['records'][0]['values']['archArea'], '0.001'],
            'crtnDay': ['20260831', 'invalid-new-raw-date'],
        })

    def test_invalid_identity_and_stale_source_do_not_retain_evidence(self):
        for key in ('retrieval', 'reference'):
            source = deepcopy(self.source)
            source['freshness'][key] = 'stale'
            self.assertNotIn('legal_notice_evidence', attach_legal_notices(source))
        source = deepcopy(self.source)
        source['records'] = [row for row in source['records'] if row['site_id'] != SITE]
        self.assertNotIn('legal_notice_evidence', attach_legal_notices(source))
        source = deepcopy(self.source)
        source['legal_notice_evidence']['source_snapshot'] = '0' * 64
        with patch('services.review_ui.selection.inspect', return_value={'response': source}):
            selected, _ = select_source(dict(source_case='recorded', source_snapshot=source['snapshot_id'],
                                             site_id=SITE, use_fallback=False, confirm_assumptions=True))
        self.assertNotIn('legal_notice_evidence', selected)
