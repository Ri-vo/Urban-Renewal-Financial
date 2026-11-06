"""Synthetic independent geometry oracles and real report safety/contract checks."""
import copy
import hashlib
import json
import math
import sys
import tempfile
import unittest
import csv
import io
import zipfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
from acquisition import city_params, land_params, parcel_params, read_env, request, sanitize
from pipeline import (outcome, geometry_check, overlap, parcel_check,
                      land_attributes, response_crs, compare_parcel_sets, transfer)
from inventory import catalog, history
from feedback import validate, render
from shapely.geometry import box, mapping
from shapely.ops import transform
from pyproj import Transformer
import jsonschema

PNU = '1153010600101480001'
CRS = {'type': 'name', 'properties': {'name': 'EPSG:4326'}}


def feature(geometry=None, value=PNU):
    return {'type': 'Feature', 'id': 'synthetic.1', 'properties': {'pnu': value},
            'geometry': mapping(box(126.9, 37.5, 126.91, 37.51)) if geometry is None else geometry}


def collection(features):
    return json.dumps({'type': 'FeatureCollection', 'crs': CRS, 'features': features})


class TransferTests(unittest.TestCase):
    def test_attribute_json_is_not_geometry(self):
        raw = json.dumps({'landUses': {'field': [{'pnu': PNU, 'cnflcAt': '3'}], 'totalCount': '1'}})
        self.assertEqual(outcome(200, raw.encode(), 'land_attributes')['outcome'], 'success')
        self.assertNotIn('geometry', land_attributes(raw, PNU)[0])

    def test_empty_and_truncated_attributes(self):
        for rows, total, expected in [([], 0, 'empty'), ([], 1, 'invalid_schema'), ([{'pnu': PNU}], 2, 'success')]:
            d = json.dumps({'landUses': {'field': rows, 'totalCount': total}}).encode()
            self.assertEqual(outcome(200, d, 'land_attributes')['outcome'], expected)
        self.assertTrue(outcome(200, json.dumps({'landUses': {'field': [{}], 'totalCount': 2}}).encode(), 'land_attributes')['truncated'])

    def test_pnu_mismatch_rejected(self):
        with self.assertRaises(ValueError):
            land_attributes(json.dumps({'landUses': {'field': [{'pnu': 'other'}]}}), PNU)

    def test_errors_are_not_empty(self):
        for code, expected in [('INVALID_KEY', 'invalid_credentials'), ('INCORRECT_KEY', 'credential_or_domain_mapping_rejected'),
                               ('PARAM_REQUIRED', 'request_parameter_error'), ('OVER_REQUEST_LIMIT', 'quota_exceeded'),
                               ('SYSTEM_ERROR', 'provider_service_failure')]:
            data = json.dumps({'response': {'status': 'ERROR', 'error': {'code': code}}}).encode()
            self.assertEqual(outcome(200, data, 'land_attributes')['failure_category'], expected)
        self.assertEqual(outcome(403, b'{}', 'features')['failure_category'], 'permission_denied')
        self.assertEqual(outcome(503, b'{}', 'features')['failure_category'], 'provider_http_failure')

    def test_unknown_json_fails_closed(self):
        self.assertEqual(outcome(200, b'{"rows": []}', 'land_attributes')['outcome'], 'invalid_schema')

    def test_explicit_response_crs(self):
        with self.assertRaises(ValueError):
            response_crs('{"features": []}', 'EPSG:4326')
        with self.assertRaises(ValueError):
            response_crs(collection([]), 'EPSG:5179')

    def test_exact_pnu_and_duplicate(self):
        self.assertTrue(parcel_check(collection([feature()]), PNU, 'EPSG:4326')[0]['matched'])
        for rows in ([], [feature(value='other')], [feature(), feature()]):
            self.assertFalse(parcel_check(collection(rows), PNU, 'EPSG:4326')[0]['matched'])

    def test_fixed_projected_area_oracle(self):
        # Independent 10m x 20m rectangle in metre CRS; not legal parcel ground truth.
        diagnostic, _ = geometry_check(mapping(box(950000, 1950000, 950010, 1950020)), 'EPSG:5179')
        self.assertTrue(diagnostic['valid'])
        self.assertEqual(diagnostic['area_m2'], 200)

    def test_invalid_geometry_and_axis(self):
        examples = [None, {'type': 'Point', 'coordinates': [127, 37]},
            {'type': 'Polygon', 'coordinates': []},
            {'type': 'Polygon', 'coordinates': [[[127,37],[128,38],[128,37],[127,38],[127,37]]]},
            mapping(box(37, 127, 38, 128)),
            {'type': 'Polygon', 'coordinates': [[[127,37],[127.1,37],[float('nan'),37.1],[127,37]]] }]
        for g in examples:
            self.assertFalse(geometry_check(g, 'EPSG:4326')[0]['valid'])
        self.assertFalse(geometry_check(mapping(box(127,37,128,38)), 'nonsense')[0]['valid'])

    def test_overlap_disjoint_touch_partial_hole(self):
        project = Transformer.from_crs(5179, 4326, always_xy=True).transform
        a = transform(project, box(950000, 1950000, 950010, 1950020))
        cases = [('partial', box(950005,1950000,950015,1950020), 100),
                 ('disjoint', box(950100,1950000,950110,1950020), 0)]
        for _, b, expected in cases:
            result = overlap(a, [feature(mapping(b))], 'EPSG:5179')[0]
            self.assertAlmostEqual(result['intersection_area_m2'], expected, places=4)
        # Same XY shapes avoid reprojection noise for touch-only semantics.
        a = box(127,37,127.01,37.01)
        self.assertEqual(overlap(a,[feature(mapping(box(127.01,37,127.02,37.01)))],'EPSG:4326')[0]['relation'], 'touch_only')
        hole = {'type':'Polygon','coordinates':[[[127,37],[127.03,37],[127.03,37.03],[127,37.03],[127,37]],
            [[127.005,37.005],[127.005,37.025],[127.025,37.025],[127.025,37.005],[127.005,37.005]]]}
        self.assertEqual(overlap(box(127.01,37.01,127.02,37.02),[feature(hole)],'EPSG:4326')[0]['relation'], 'disjoint')

    def test_versioned_schedule_required(self):
        self.assertIsNone(compare_parcel_sets([PNU], None)['complete'])
        self.assertIsNone(compare_parcel_sets([PNU], [PNU], boundary_version='a', schedule_version='b')['complete'])
        self.assertTrue(compare_parcel_sets([PNU], [PNU], boundary_version='a', schedule_version='a')['complete'])
        self.assertFalse(compare_parcel_sets([PNU], [PNU,PNU], boundary_version='a', schedule_version='a')['complete'])
        self.assertEqual(compare_parcel_sets([], [PNU], boundary_version='a', schedule_version='a')['missing'], [PNU])

    def test_request_parameter_contracts(self):
        self.assertIn(PNU, parcel_params(PNU)['filter'])
        self.assertEqual(land_params(PNU)['numOfRows'], '100')
        self.assertEqual(city_params((127,37,128,38))['bbox'], '37,127,38,128,EPSG:4326')
        for builder in (parcel_params,land_params):
            with self.assertRaises(ValueError):builder('invalid')

    def test_no_live_by_default(self):
        with patch('acquisition.requests.get') as get:
            with self.assertRaises(ValueError):request('wfs', {}, 'features', 'unused', {})
            get.assert_not_called()

    def test_secret_redaction_recursive_encoded(self):
        value = {'nested': ['secret/a+b', 'secret%2Fa%2Bb'], 'error': 'key=secret'}
        result = json.dumps(sanitize(value, ['secret/a+b']))
        self.assertNotIn('secret/a+b', result)
        self.assertNotIn('secret%2Fa%2Bb', result)

    def test_env_does_not_mutate_or_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'config'
            text = 'v_world_api="one"\nv_world_api_ground=two\nv_world_api_legal=three\n'
            path.write_text(text)
            self.assertEqual(read_env(path)['v_world_api_ground'], 'two')
            self.assertEqual(path.read_text(), text)
            path.write_text('a=1\na=2')
            with self.assertRaises(ValueError):read_env(path)

    def test_transport_mapping_and_echo_redaction(self):
        credentials = {'v_world_api':'synthetic-one', 'v_world_api_ground':'synthetic-two', 'v_world_api_legal':'synthetic-three'}
        response = SimpleNamespace(content=b'{"response":{"status":"ERROR","error":{"code":"INVALID_KEY","text":"synthetic-two"}}}', status_code=200, headers={})
        with tempfile.TemporaryDirectory() as tmp, patch('acquisition.requests.get', return_value=response) as get:
            path=Path(tmp)/'response'
            result=request('land',land_params(PNU),'land_attributes',path,credentials,enable_live=True)
            self.assertEqual(get.call_args.kwargs['params']['key'],'synthetic-two')
            self.assertEqual(get.call_args.kwargs['params']['domain'],'http://localhost')
            self.assertFalse(get.call_args.kwargs['allow_redirects'])
            self.assertNotIn('synthetic-two',path.read_text())
            self.assertNotIn('synthetic-two',json.dumps(result))
            with self.assertRaises(FileExistsError):request('land',{},'land_attributes',path,credentials,enable_live=True)
            self.assertEqual(get.call_count,1)

    def test_capture_timeout_never_prints_request_url(self):
        import requests
        with tempfile.TemporaryDirectory() as tmp, patch('acquisition.requests.get', side_effect=requests.Timeout('key=synthetic-secret')):
            result=request('wfs',{},'features',Path(tmp)/'r',{'v_world_api':'synthetic-secret'},enable_live=True)
            self.assertEqual(result['failure_category'],'timeout')
            self.assertNotIn('synthetic-secret',json.dumps(result))

    def test_r6_parser_reused(self):
        report = catalog(ROOT/'experiments/r6-nationwide-catalog/raw/molit.csv')
        self.assertTrue(report['identical_to_r6'])
        self.assertEqual(report['rows'], 1566)

    def test_real_reports_claim_and_b1_schema(self):
        report = json.loads((HERE/'reports/transfer.json').read_text(encoding='utf8'))
        schema = json.loads((ROOT/'services/data_adapter/schema.json').read_text(encoding='utf8'))
        validator = jsonschema.Draft202012Validator({'$ref':'#/$defs/field','$defs':schema['$defs']})
        self.assertEqual(len([c for c in report['cases'] if c['role']=='holdout']), 2)
        for c in report['cases']:
            self.assertFalse(c['rule_activation'])
            self.assertEqual(c['legal_verdict'], 'needs_expert')
            self.assertIsNone(c['claims']['official_boundary']['value'])
            self.assertIsNone(c['claims']['complete_pnu_membership']['value'])
            for value in c['data_evidence'].values():validator.validate(value)
        self.assertEqual(report['metrics']['authoritative_boundary_success']['numerator'], 0)
        daeheung = next(c for c in report['cases'] if c['case_id']=='daeheung2')
        self.assertEqual(daeheung['claims']['inferred_intersection']['features'][0]['relation'], 'disjoint')

    def test_missing_apis_never_promote(self):
        case = json.loads((HERE/'holdouts.json').read_text(encoding='utf8'))['cases'][1]
        result = transfer(case, {}, {})
        self.assertEqual(result['claims']['cadastral_geometry']['state'], 'blocked')
        self.assertIsNone(result['data_evidence']['parcel_ids']['value'])

    def test_holdout_protocol_hash(self):
        report=json.loads((HERE/'reports/transfer.json').read_text(encoding='utf8'))
        self.assertEqual(report['holdouts_sha256'],hashlib.sha256((HERE/'holdouts.json').read_bytes()).hexdigest())

    def test_feedback_register_cannot_fail_untested_service(self):
        register=json.loads((HERE/'reports/error_feedback.json').read_text(encoding='utf8'))
        validate(register)
        self.assertEqual((HERE/'ERROR_FEEDBACK.md').read_text(encoding='utf8'),render(register))
        broken=copy.deepcopy(register)
        broken['entries'][0].update(status='FAILED',actually_tested=False)
        with self.assertRaises(ValueError):validate(broken)
        self.assertFalse(any(e['user_intervention']['required_now'] for e in register['entries']))

    def test_history_closed_identifiers_and_empty_rows_are_not_repaired(self):
        fields=['고유번호','법정동코드','대장구분코드','토지이동사유코드','토지이동일자','데이터기준일자','원천시도시군구코드']
        text=io.StringIO();writer=csv.writer(text);writer.writerow(fields)
        for value,flag in [(PNU,'1'),(PNU[:10]+'8'+PNU[11:],'8'),('','')]:
            writer.writerow([value,'1153010600',flag,'30','2026-11-04','2026-11-04','11530'])
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'source.zip'
            with zipfile.ZipFile(path,'w') as archive:archive.writestr('history.csv',text.getvalue().encode('cp949'))
            result=history(path,[PNU])['members'][0]
            self.assertEqual(result['rows'],3)
            self.assertEqual(result['valid_pnu_syntax_rows'],1)
            self.assertEqual(result['closed_register_identifiers'],1)
            self.assertEqual(result['blank_identifiers'],1)
            self.assertEqual(result['queried_sample_pnu_event_counts'][PNU],1)


if __name__ == '__main__':
    unittest.main()
