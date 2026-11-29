import os
from pathlib import Path
import tempfile
import unittest
from decimal import Decimal
from unittest.mock import patch

from applyhome import (APPLYHOME_KEY, COMPETITION_KEY, GENERAL_COMPETITION, SPECIAL_COMPETITION,
                       capture_plan)
from competition import (capture_rows, distinct_rows, normalize_general, normalize_special,
                         parse_rate)


class CompetitionCredentialTests(unittest.TestCase):
    def test_shared_key_and_separate_routes(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            env = Path(directory, 'test.env')
            env.write_text('data_go_api=legacy%2Bkey\nAPPLYHOME_API_KEY=new%2Bkey\n',
                           encoding='utf-8')
            supply_key, supply = capture_plan('supply', env)
            competition_key, competition = capture_plan('competition', env)
            self.assertEqual(supply_key, 'legacy+key')
            self.assertEqual(competition_key, 'new+key')
            self.assertTrue(all(not case[0].startswith('ApplyhomeInfoCmpetRtSvc/')
                                for case in supply.values()))
            self.assertEqual({case[0] for case in competition.values()},
                             {GENERAL_COMPETITION, SPECIAL_COMPETITION})
            self.assertTrue(SPECIAL_COMPETITION.endswith('/getAPTSpsplyReqstStus'))

    def test_no_competition_fallback_and_process_environment(self):
        with patch.dict(os.environ, {'DATA_GO_KR_SERVICE_KEY': 'only-supply'}, clear=True):
            with self.assertRaisesRegex(ValueError, 'APPLYHOME_API_KEY is missing'):
                capture_plan('competition', None)
            os.environ[APPLYHOME_KEY] = 'competition%2Fkey%3D'
            self.assertEqual(capture_plan('competition', None)[0], 'competition/key=')
            self.assertEqual(os.environ['DATA_GO_KR_SERVICE_KEY'], 'only-supply')

    def test_original_credentials_take_precedence_for_their_own_scopes(self):
        with patch.dict(os.environ, {'DATA_GO_KR_SERVICE_KEY': 'supply%2Bkey',
                                     COMPETITION_KEY: 'competition%2Bkey',
                                     APPLYHOME_KEY: 'shared%2Bkey'}, clear=True):
            self.assertEqual(capture_plan('supply', None)[0], 'supply+key')
            self.assertEqual(capture_plan('competition', None)[0], 'competition+key')
            self.assertEqual(capture_plan('market-models', None)[0], 'shared+key')


class CompetitionContractTests(unittest.TestCase):
    def test_missing_rate_is_distinct_from_zero_and_shortfall(self):
        for value, state, ratio, shortfall in [
            ('0.00', 'ratio', Decimal('0.00'), None),
            ('(△25)', 'shortfall', None, 25),
            ('-', 'not_published', None, None),
            ('', 'unavailable', None, None),
            (None, 'unavailable', None, None),
        ]:
            with self.subTest(value=value):
                self.assertEqual(parse_rate(value), dict(raw=value, state=state, ratio=ratio,
                                                         shortfall_units=shortfall))

    def test_composite_keys_include_scope_and_disallow_duplicates(self):
        notice = {'HOUSE_MANAGE_NO': '0123', 'PBLANC_NO': '0456', 'HOUSE_TY': '059.9445A'}
        a = notice | {'MODEL_NO': '01', 'SUBSCRPT_RANK_CODE': 1, 'RESIDE_SECD': '01',
                      'REQ_CNT': '0', 'CMPET_RATE': '-'}
        b = a | {'RESIDE_SECD': '02', 'REQ_CNT': '5'}
        self.assertEqual(len(distinct_rows([a, b], normalize_general)), 2)
        self.assertEqual(normalize_general(a)['key'], ('0123', '0456', '01', 1, '01'))
        self.assertEqual(normalize_general(a)['applications'], 0)
        self.assertEqual(normalize_general(b)['applications'], 5)
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            distinct_rows([a, a], normalize_general)
        special = normalize_special(notice | {'SPSPLY_HSHLDCO': 0, 'CRSPAREA_MNYCH_CNT': 0})
        self.assertEqual(special['key'], ('0123', '0456', '059.9445A'))
        self.assertEqual(special['special_supply_units'], 0)
        self.assertEqual(special['categories']['MNYCH']['applications_by_region'],
                         {'CRSPAREA': 0, 'CTPRVN': None, 'ETC_AREA': None})

    def test_complete_empty_and_failed_capture_are_distinct(self):
        page = {'rows': [], 'matchCount': 0}
        self.assertEqual(capture_rows({'complete': True, 'pages': [page]}), ('no_rows', []))
        self.assertEqual(capture_rows({'complete': False, 'pages': [page]}), ('unavailable', []))
