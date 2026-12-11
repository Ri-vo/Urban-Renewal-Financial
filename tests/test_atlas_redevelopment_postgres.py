"""Stored NED read contract; no live provider calls."""
import json
import unittest
from unittest.mock import patch

from services.review_ui import atlas_redevelopment_postgres as api
from tests.test_atlas_redevelopment import QUERY, feature

POINT = QUERY + '&point=126.8515,37.5015'


def row(key='ref', hit=True, version='version'):
    return (key, {'source_version': version}, json.dumps(feature()['geometry']), hit,
            'snapshot', {'observed_at': '2026-12-12', 'response_sha256': 'digest'})


class StoredBoundaryTest(unittest.TestCase):
    def test_single_candidate_and_ambiguity(self):
        with patch.object(api, 'connection') as connection:
            db = connection.return_value.__enter__.return_value
            db.execute.return_value.fetchone.return_value = ('stored-edition',)
            for rows, candidate in [([row()], {'boundary_id': 'ref', 'source_version': 'version'}),
                                    ([row(), row('other')], None),
                                    ([row(), row(version='older')], None),
                                    ([row(hit=False)], None)]:
                db.execute.return_value.fetchall.return_value = rows
                reply = api.query(POINT)
                self.assertEqual(reply['candidate'], candidate)
                self.assertEqual(reply['coverage'], 'unknown')
                self.assertEqual(reply['dataset_edition'], 'stored-edition')
                self.assertTrue(reply['window_exhaustive'])
                self.assertEqual(reply['provenance']['observation'], 'recorded')
                self.assertTrue(all(f['properties']['linked_site_id'] is None for f in reply['features']))

    def test_limit_and_missing_data(self):
        with patch.object(api, 'connection') as connection:
            db = connection.return_value.__enter__.return_value
            db.execute.return_value.fetchone.return_value = ('stored-edition',)
            db.execute.return_value.fetchall.return_value = [row(str(i), i == 0) for i in range(api.MAX_FEATURES + 1)]
            reply = api.query(POINT)
            self.assertEqual(reply['state'], 'partial')
            self.assertIsNone(reply['candidate'])
            self.assertFalse(reply['window_exhaustive'])
            self.assertEqual(len(reply['features']), api.MAX_FEATURES)
            db.execute.return_value.fetchall.return_value = []
            for exists, state in [(True, 'ok'), (False, 'unavailable')]:
                db.execute.return_value.fetchone.side_effect = [('stored-edition',), (exists,)]
                self.assertEqual(api.query(QUERY)['state'], state)

    def test_exact_lookup_filters_before_limit(self):
        with patch.object(api, 'connection') as connection:
            db = connection.return_value.__enter__.return_value
            db.execute.return_value.fetchone.return_value = ('stored-edition',)
            db.execute.return_value.fetchall.return_value = [row()]
            reply = api.query(QUERY, boundary_id='ref', source_version='version')
            sql, params = db.execute.call_args.args
            self.assertIn("r.attributes->>'source_version'=%s", sql)
            self.assertEqual(params[-5:-1], ('ref', 'ref', 'version', 'version'))
            self.assertEqual(len(reply['features']), 1)

    def test_invalid_point_and_zoom_do_not_query(self):
        with patch.object(api, 'connection') as connection:
            with self.assertRaises(ValueError):
                api.query(QUERY + '&point=0,0')
            self.assertEqual(api.query(QUERY.replace('zoom=17', 'zoom=10'))['state'], 'zoom_in_required')
            connection.assert_not_called()
