import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from applyhome import NOTICE, capture, decode_page
from supply import (active_supply_events, anchor_lot, month, normalize_model, normalize_notice,
                    occupancy_match, provider_key, supply_balance, units)


class ApplyHomeTests(unittest.TestCase):
    def test_page_counts_and_shape(self):
        envelope = {'page': 2, 'perPage': 2, 'matchCount': 3, 'totalCount': 10,
                    'currentCount': 1, 'data': [{}]}
        self.assertEqual(decode_page(envelope, 2, 2), [{}])
        for patch in ({'data': 'no'}, {'data': []}, {'page': 1},
                      {'currentCount': 0}, {'matchCount': 11}, {'perPage': True}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                decode_page(envelope | patch, 2, 2)

    def test_401_has_no_rows_or_provider_message(self):
        response = Mock(status_code=401, content=b'body with test-secret')
        response.json.return_value = {'code': -401, 'msg': 'test-secret'}
        session = Mock()
        session.get.return_value = response
        result = capture(session, 'test-secret', NOTICE, {}, 10, 2)
        self.assertFalse(result['complete'])
        self.assertEqual(result['pages'][0]['provider_code'], -401)
        self.assertNotIn('test-secret', str(result))
        session.get.assert_called_once()

    def test_changing_page_total_is_incomplete(self):
        session = Mock()
        envelopes = [
            {'page': 1, 'perPage': 1, 'currentCount': 1, 'totalCount': 3,
             'matchCount': 2, 'data': [{}]},
            {'page': 2, 'perPage': 1, 'currentCount': 1, 'totalCount': 3,
             'matchCount': 3, 'data': [{}]},
        ]
        responses = []
        for envelope in envelopes:
            response = Mock(status_code=200, content=b'body')
            response.json.return_value = envelope
            responses.append(response)
        session.get.side_effect = responses
        result = capture(session, 'test-secret', NOTICE, {}, 1, 3)
        self.assertFalse(result['complete'])
        self.assertEqual(result['pages'][-1]['error'], 'match_count_changed')


class SupplyTests(unittest.TestCase):
    def test_ids_units_and_area(self):
        row = {'HOUSE_MANAGE_NO': '0001', 'PBLANC_NO': '0010', 'MODEL_NO': '02',
               'HOUSE_TY': '059.9445A', 'SUPLY_AR': '82.4368', 'SUPLY_HSHLDCO': 0,
               'SPSPLY_HSHLDCO': '', 'LTTOT_TOP_AMOUNT': '56320'}
        self.assertEqual(normalize_model(row), {
            'key': ('0001', '0010', '02'), 'exclusive_m2': Decimal('59.9445'),
            'supply_m2': Decimal('82.4368'), 'general_units': 0, 'special_units': None,
            'max_advertised_price_krw': 563_200_000,
        })
        self.assertIsNone(provider_key(row | {'PBLANC_NO': 10}))
        for missing in (None, '', '-', True, -1, 1.5):
            self.assertIsNone(units(missing))

    def test_notice_temporal_fields_are_distinct(self):
        row = {'RCRIT_PBLANC_DE': '2025-07-01', 'RCEPT_BGNDE': '2025-07-08',
               'SUBSCRPT_RCEPT_BGNDE': '2025-07-07', 'MVN_PREARNGE_YM': '202808',
               'CNTRCT_CNCLS_BGNDE': '2025-02-30'}
        initial = normalize_notice(row, follow_up=False)
        follow_up = normalize_notice(row, follow_up=True)
        self.assertEqual(initial['subscription_start'], '2025-07-08')
        self.assertEqual(follow_up['subscription_start'], '2025-07-07')
        self.assertEqual(follow_up['expected_move_month'], '2028-08')
        self.assertIsNone(follow_up['contract_start'])
        self.assertIsNone(month('2027-00'))

    def test_occupancy_states_and_anchor(self):
        scope = {'names': ['공식 단지'], 'addresses': ['서울 구로구 고척동 148-1번지 일원'],
                 'expected_month': '2028-08', 'coverage': ('2026-07', '2028-06')}
        exact = {'아파트명': '공식단지', '주소': '서울특별시 구로구 고척동 148-1'}
        wrong = exact | {'주소': '서울특별시 구로구 고척동 148'}
        self.assertEqual(anchor_lot('경기 과천시 별양동 7-0'), '경기도 과천시 별양동 7')
        self.assertEqual(occupancy_match(None, **scope), ('unavailable', []))
        self.assertEqual(occupancy_match([], **scope), ('out_of_coverage', []))
        self.assertEqual(occupancy_match([exact], **scope), ('candidate', [exact]))
        self.assertEqual(occupancy_match([exact, wrong], **scope), ('ambiguous', [exact, wrong]))
        self.assertEqual(occupancy_match([], **(scope | {'expected_month': None})), ('unmatched', []))

    def test_lineage_rejects_stale_and_unresolved_revisions(self):
        initial = {'id': 'I', 'kind': 'initial', 'units': 576}
        remaining = {'id': 'R', 'kind': 'remaining', 'units': 39}
        resupply = {'id': 'S', 'kind': 'resupply', 'units': 2}
        fixed = {'id': 'R2', 'kind': 'corrected', 'replaces': 'R', 'units': 37}
        cancel = {'id': 'I2', 'kind': 'cancelled', 'replaces': 'I'}
        events = [initial, remaining, resupply, fixed, fixed]
        self.assertEqual(supply_balance(events), 576)
        self.assertEqual(active_supply_events(events)['R2'], ('remaining', 37))
        self.assertEqual(supply_balance(events + [cancel]), 0)
        self.assertEqual(supply_balance([initial, {'id': 'I2', 'kind': 'corrected',
                                                   'replaces': 'I', 'units': 550}]), 550)
        self.assertIsNone(supply_balance([initial, fixed]))
        self.assertIsNone(supply_balance(events + [fixed | {'units': 40}]))
        self.assertIsNone(supply_balance([resupply]))
