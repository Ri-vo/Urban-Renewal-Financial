"""Independent checks with historical notice facts and explicitly synthetic controls."""
from dataclasses import replace
from fractions import Fraction
import unittest

from services.screening_adapter import ScreeningService
from services.screening_adapter.ratio_evidence import (
    RatioEvidence, arithmetic, compare_editions, compare_limit,
)


WONDAE_NOTICE = 'https://eum.go.kr/web/gs/gv/gvGosiDet.jsp?seq=626458'
NEUNGGOK_NOTICE = ('https://www.goyang.go.kr/news/user/bbs/BD_selectBbs.do'
                   '?q_bbsCode=1032&q_bbscttSn=20210722172240340&q_pClCode=')
FAR = 'far_counted_floor_area_over_site_area'
BCR = 'footprint_over_site_area'


class RatioEvidenceTests(unittest.TestCase):
    def setUp(self):
        # Wondae p. 4 publishes plan limits. The assumed approval and
        # limit-binding metadata exercise comparison logic only.
        self.wondae = RatioEvidence(
            site_id='fixture:wondae-2ga', metric='FAR', scope='A2', definition=FAR,
            edition='2023-215', reference_date='2023-10-30', source=WONDAE_NOTICE,
            approved_value='403.50', plan_limit='404.00', limit_source=WONDAE_NOTICE,
            limit_edition='2023-215', limit_applies_to_edition='2023-215',
            limit_date='2023-10-30', limit_kind='plan_limit', limit_scope='A2', limit_definition=FAR,
            source_verified=True, limit_source_verified=True, far_category_resolved=True,
        )
        # Goyang Official Gazette 1787, PDF p. 144 §사. Parcel limit is a control.
        self.neunggok = RatioEvidence(
            site_id='fixture:neunggok-2', metric='BCR', scope='project_aggregate', definition=BCR,
            edition='2021-271', reference_date='2021-07-23', source=NEUNGGOK_NOTICE,
            approved_value='18.44', legal_site_area='102128.70', building_footprint='18834.76',
            gross_floor_area='439709.78', plan_limit='30', limit_source=NEUNGGOK_NOTICE,
            limit_edition='2021-271', limit_applies_to_edition='2021-271',
            limit_date='2021-07-23', limit_kind='plan_limit', limit_scope='parcel-1', limit_definition=BCR,
            source_verified=True, limit_source_verified=True,
        )

    def assertUnresolved(self, result, reason):
        self.assertEqual(result, dict(state='non_comparable', reason=reason, delta=None))

    def test_wondae_a2_incompatible_far_limit_definitions(self):
        self.assertUnresolved(compare_limit(replace(self.wondae, limit_definition='gross_area_over_site_area')),
                              'incompatible_limit_definition')
        self.assertEqual(compare_limit(self.wondae)['delta'], '-0.50')

    def test_wondae_a1_ordinance_baseline_and_incentive_are_distinct(self):
        a1 = replace(self.wondae, scope='A1', limit_scope='A1', approved_value='252.50', plan_limit='250')
        self.assertUnresolved(compare_limit(replace(a1, limit_kind='ordinance_baseline')),
                              'incompatible_limit_definition')
        self.assertUnresolved(compare_limit(replace(a1, plan_limit='3', limit_kind='incentive')),
                              'incompatible_limit_definition')
        effective = replace(a1, plan_limit='253.00', limit_edition='fixture:separate-plan-limit-document')
        self.assertEqual(compare_limit(effective)['delta'], '-0.50')
        self.assertUnresolved(compare_limit(replace(effective, limit_applies_to_edition='other')),
                              'incompatible_edition')
        self.assertUnresolved(compare_limit(replace(effective, limit_source=None)), 'applicable_limit_unverified')

    def test_neunggok_aggregate_bcr_vs_parcel_limit(self):
        self.assertUnresolved(compare_limit(self.neunggok), 'incompatible_scope')
        self.assertEqual(arithmetic(self.neunggok)['calculated_percent'], '18.44')
        same_scope = replace(self.neunggok, limit_scope='project_aggregate')
        self.assertEqual(compare_limit(same_scope)['delta'], '-11.56')

    def test_neunggok_total_gfa_is_not_a_far_numerator(self):
        far = replace(self.neunggok, metric='FAR', definition=FAR, approved_value='264.96')
        unresolved = arithmetic(far)
        self.assertEqual(unresolved['reason'], 'far_floor_area_missing')
        self.assertIsNone(unresolved['calculated_percent'])
        synthetic = replace(far, legal_site_area='10000', far_floor_area='26496')
        control = arithmetic(synthetic)
        self.assertEqual(control['calculated_percent'], '264.96')
        self.assertEqual(Fraction(control['exact_fraction']), Fraction('264.96'))
        self.assertEqual(arithmetic(replace(synthetic, far_floor_area='26495'))['calculated_percent'], '264.95')

    def test_limit_guard_requires_evidence_and_dated_compatible_scope(self):
        base = self.wondae
        for changes, reason in (
            ({'source': ''}, 'source_edition_or_scope_unverified'),
            ({'reference_date': ''}, 'source_edition_or_scope_unverified'),
            ({'source_verified': False}, 'applicable_limit_unverified'),
            ({'limit_source_verified': False}, 'applicable_limit_unverified'),
            ({'limit_source': None}, 'applicable_limit_unverified'),
            ({'limit_date': None}, 'applicable_limit_unverified'),
            ({'limit_edition': None}, 'applicable_limit_unverified'),
            ({'limit_applies_to_edition': 'other'}, 'incompatible_edition'),
            ({'limit_kind': 'ordinance_baseline'}, 'incompatible_limit_definition'),
            ({'limit_definition': 'gross_area_over_site_area'}, 'incompatible_limit_definition'),
            ({'limit_scope': 'district'}, 'incompatible_scope'),
            ({'plan_limit': None}, 'value_missing'),
        ):
            with self.subTest(changes=changes):
                self.assertUnresolved(compare_limit(replace(base, **changes)), reason)
        self.assertEqual(compare_limit(base), dict(state='comparable', reason=None, delta='-0.50'))

    def test_l4_wondae_a2_each_candidate_is_blocked(self):
        for candidate in ('400', '405', '800'):
            with self.subTest(candidate=candidate):
                item = replace(self.wondae, approved_value='404', plan_limit=candidate,
                               far_category_resolved=False)
                self.assertUnresolved(compare_limit(item), 'far_unit_inconsistency')

    def test_l4_wondae_a1_ordinance_is_not_plan_limit(self):
        item = replace(self.wondae, scope='A1', limit_scope='A1', approved_value='253',
                       plan_limit='250', limit_kind='ordinance_baseline')
        self.assertUnresolved(compare_limit(item), 'incompatible_limit_definition')
        self.assertEqual((item.approved_value, item.plan_limit), ('253', '250'))
        self.assertEqual(int(item.approved_value) - int(item.plan_limit), 3)

    def test_l4_neunggok_bcr_preserves_aggregate_and_per_lot_values(self):
        item = replace(self.neunggok, plan_limit='60')
        self.assertUnresolved(compare_limit(item), 'incompatible_scope')
        result = arithmetic(item)
        self.assertEqual((result['approved_value'], result['plan_limit'], result['calculated_percent']),
                         ('18.44', '60', '18.44'))

    def test_l4_neunggok_total_gfa_never_used_for_far(self):
        item = replace(self.neunggok, metric='FAR', definition=FAR,
                       gross_floor_area='439709.775', far_floor_area=None)
        result = arithmetic(item)
        self.assertEqual(result['reason'], 'far_floor_area_missing')
        self.assertIsNone(result['far_floor_area'])
        self.assertIsNone(result['calculated_percent'])
        self.assertEqual(round(Fraction(item.gross_floor_area) * 100 / Fraction(item.legal_site_area), 2),
                         Fraction('430.54'))

    def test_l4_real_sites_are_not_registered_as_legal_rules(self):
        service = ScreeningService()
        for site, rule in (('fixture:wondae-2ga', 'SC-04'),
                           ('fixture:neunggok-2', 'SC-03'),
                           ('fixture:neunggok-2', 'SC-04')):
            with self.subTest(site=site, rule=rule):
                result = service.evaluate({'site_id': site}, rule)
                self.assertEqual(result['state'], 'unknown')
                self.assertEqual(result['outcome'], 'unknown')
                self.assertEqual(result['errors'], ['unsupported_scope'])
                self.assertIsNone(result['result'])
                self.assertEqual(result['rule_scope']['active_real_rules'], 0)
                self.assertFalse(result['hold']['legal_approval'])

    def test_dated_edition_comparison_checks_source_site_scope_and_definition(self):
        newer = replace(self.wondae, edition='fixture:verified-later-edition', reference_date='2024-01-01',
                        approved_value='404.00')
        self.assertEqual(compare_editions(self.wondae, newer)['delta'], '0.50')
        for changes in ({'site_id': 'other'}, {'scope': 'A1'}, {'definition': BCR}):
            self.assertUnresolved(compare_editions(self.wondae, replace(newer, **changes)),
                                  'incompatible_scope_or_definition')
        self.assertUnresolved(compare_editions(self.wondae, replace(newer, edition='')),
                              'source_edition_or_scope_unverified')
