"""Offline NED boundary contract and failure tests; no real HTTP."""
import json
import unittest
from unittest.mock import patch
from services.review_ui import atlas_redevelopment as api

QUERY = 'bbox=126.85,37.50,126.86,37.51&zoom=17'
def feature(coords=None):
    return {'type':'Feature', 'id':'dt_d029.fid-1', 'properties':{'src_objectid':12, 'manage_no':'test-id'},
            'geometry':{'type':'Polygon','coordinates':[coords or [[126.851,37.501],[126.852,37.501],[126.852,37.502],[126.851,37.502],[126.851,37.501]]]}}
def payload(features, **kwargs):
    return {'type':'FeatureCollection','crs':{'type':'name','properties':{'name':'urn:ogc:def:crs:EPSG::4326'}},'features':features, **kwargs}
class Response:
    status_code=200
    def __init__(self, data): self.data=json.dumps(data).encode()
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def iter_content(self,*args): yield self.data

class ReferenceBoundaryTest(unittest.TestCase):
    @patch.object(api, 'vworld_credentials', return_value=('secret-value', 'http://localhost'))
    def test_valid_source_and_axes(self, credentials):
        with patch.object(api.requests,'get',return_value=Response(payload([feature()],numberMatched=1))) as get:
            result=api.query(QUERY)
        self.assertEqual(result['state'],'ok')
        self.assertEqual(len(result['features']),1)
        self.assertIsNone(result['features'][0]['properties']['linked_site_id'])
        self.assertEqual(get.call_args.kwargs['params']['bbox'],'37.5,126.85,37.51,126.86,EPSG:4326')
        self.assertNotIn('secret-value',json.dumps(result))
    @patch.object(api, 'vworld_credentials', return_value=('secret-value', 'http://localhost'))
    def test_reversed_invalid_truncated_and_provider_error(self, credentials):
        bad=feature([[37.501,126.851],[37.501,126.852],[37.502,126.852],[37.501,126.851]])
        for data, state in [(payload([feature(),bad]),'partial'),(payload([feature()],numberMatched=101),'partial'),({'error':'provider'},'query_failed'),(payload([]),'ok')]:
            with self.subTest(state=state), patch.object(api.requests,'get',return_value=Response(data)):
                self.assertEqual(api.query(QUERY)['state'],state)
    @patch.object(api, 'vworld_credentials', return_value=('secret-value', 'http://localhost'))
    def test_network_failure_is_sanitized(self, credentials):
        with patch.object(api.requests, 'get', side_effect=api.requests.Timeout('secret-value')):
            result = api.query(QUERY)
        self.assertEqual(result['state'], 'query_failed')
        self.assertNotIn('secret-value', json.dumps(result))

    def test_missing_credential_zoom_and_bad_query(self):
        with patch.object(api,'vworld_credentials',return_value=(None,'http://localhost')):
            self.assertEqual(api.query(QUERY)['state'],'unavailable')
        self.assertEqual(api.query('bbox=126.8,37.4,127.0,37.6&zoom=10')['state'],'zoom_in_required')
        with self.assertRaises(ValueError): api.query('bbox=bad&zoom=17')

if __name__ == '__main__': unittest.main()
