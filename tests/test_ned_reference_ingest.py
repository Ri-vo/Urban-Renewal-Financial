"""Essential targeted NED collection regression checks."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from services.source_geo import ned_reference_ingest as ned
from tests.test_atlas_redevelopment import feature, payload


class NedReferenceIngestTest(unittest.TestCase):
    def test_resume_deduplicates_provider_object_across_extents(self):
        points = {'a': [126.851, 37.501], 'b': [126.852, 37.502], 'c': [126.881, 37.501]}
        bounds = list(ned.extents(points.values()))
        self.assertEqual(len(bounds), 2)
        polygon = feature([[126.85, 37.50], [126.89, 37.50], [126.89, 37.51],
                           [126.85, 37.51], [126.85, 37.50]])
        observations = []
        for index, extent in enumerate(bounds):
            polygon['id'] = f'dt_d029.fid-{index}'
            observations.append(ned.atlas_redevelopment.decode(
                json.dumps(payload([polygon])).encode(), extent, http_status=200,
                observation='live', include_source_ids=True))
        with TemporaryDirectory() as directory, patch.object(
            ned.atlas_redevelopment, 'query',
            side_effect=[observations[0], {'state': 'query_failed'}, observations[1]],
        ) as query:
            directory = Path(directory)
            stats, _ = ned.collect(directory, points, fetch=True)
            self.assertEqual(stats['failed_queries'], 1)
            stats, records = ned.collect(directory, points, fetch=True)
            self.assertEqual(query.call_count, 3)
            self.assertEqual((stats['collected'], stats['duplicates'], len(records)), (2, 1, 1))
            record, = records.values()
            self.assertEqual(record['attributes']['src_objectid'], 12)
            self.assertIsNone(record['attributes']['linked_site_id'])
            self.assertEqual(ned.collect(directory, points), (stats, records))

    def test_confirmed_empty_response_does_not_allow_unverified_geometry(self):
        extent = (126.84, 37.48, 126.88, 37.52)
        empty = payload([], crs=None, totalFeatures=0, numberMatched=0, numberReturned=0)
        for response, state in [(empty, 'ok'), ({**empty, 'features': [feature()]}, 'query_failed'),
                                ({**empty, 'numberMatched': 1}, 'query_failed')]:
            result = ned.atlas_redevelopment.decode(
                json.dumps(response).encode(), extent, http_status=200, observation='live',
                include_source_ids=True)
            self.assertEqual(result['state'], state)
