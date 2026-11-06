"""Independent offline contracts; live measurements are recorded evidence, not mocks."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
import measure as m
import samples as sample_runner
from pipeline import geometry_check, compare_parcel_sets, outcome


class CoverageContracts(unittest.TestCase):
    def test_sample_auth_stops_followups_and_http500_is_not_empty(self):
        for status,expected_calls in ((401,1),(500,3)):
            with self.subTest(status=status),tempfile.TemporaryDirectory(dir=m.ROOT/'.test-tmp') as tmp:
                exports={}
                def capture(path,value):
                    if Path(path).name=='sample_measurements.json': exports.update(value)
                with patch.object(sample_runner,'cache_request',return_value=({'outcome':'http_error','http_status':status,'failure_category':'provider_http_failure' if status==500 else 'authentication_rejected'},False)) as transport,patch.object(sample_runner,'dump',side_effect=capture):
                    sample_runner.run(Path(tmp),{},live=False)
                self.assertEqual(transport.call_count,expected_calls)
                self.assertEqual(exports['results'][0]['state'],'failure')
                self.assertNotIn('empty',exports['results'][0]['reason'])
                if status==401: self.assertEqual(exports['results'][-1]['state'],'untested')

    def test_empty_null_crs_and_nonempty_bad_crs_remain_distinct(self):
        protocol=copy.deepcopy(m.load(HERE/'protocol.json'))
        protocol['scan'].update(max_requests=2,max_depth=0)
        with tempfile.TemporaryDirectory(dir=m.ROOT/'.test-tmp') as tmp:
            private=Path(tmp); exports={}
            body={'type':'FeatureCollection','crs':None,'features':[]}
            (private/'body.json').write_text(json.dumps(body),encoding='utf8')
            def fake(*a,**kw):
                entry={'outcome':'empty','saved_path':'body.json','record_count':0,'total_count':0,
                       'params':m.city_params(protocol['scan']['bbox_xy'])}
                a[1]['requests']['synthetic']=[entry]
                return entry,False
            real_dump=m.dump
            def capture(path,value):
                if Path(path).name=='thematic_inventory.json': exports.update(value)
            with patch.object(m,'cache_request',side_effect=fake),patch.object(m,'dump',side_effect=capture):
                m.scan(private,protocol,{},enable_live=False)
            self.assertTrue(exports['envelope_complete'])
            self.assertEqual(exports['unique_objects'],0)
            body['features']=[{'type':'Feature','id':'test.1','properties':{},'geometry':None}]
            (private/'body.json').write_text(json.dumps(body),encoding='utf8')
            with patch.object(m,'cache_request',side_effect=fake),patch.object(m,'dump',side_effect=capture):
                m.scan(private,protocol,{},enable_live=False)
            self.assertFalse(exports['envelope_complete'])
            self.assertEqual(exports['leaves'][0]['reason'],'geometry_crs_schema_mismatch')

    def test_hit_count_larger_than_response_is_never_complete(self):
        protocol=copy.deepcopy(m.load(HERE/'protocol.json'))
        protocol['scan'].update(max_requests=2,max_depth=0)
        with tempfile.TemporaryDirectory(dir=m.ROOT/'.test-tmp') as tmp:
            private=Path(tmp); exports={}
            (private/'body.json').write_text(json.dumps({'type':'FeatureCollection','features':[]}),encoding='utf8')
            with patch.object(m,'cache_request',return_value=({'outcome':'success','saved_path':'body.json','total_count':2},False)),patch.object(m,'dump',side_effect=lambda p,v: exports.update(v) if Path(p).name=='thematic_inventory.json' else None):
                m.scan(private,protocol,{},enable_live=False)
            self.assertFalse(exports['envelope_complete'])
            self.assertEqual(exports['leaves'][0]['state'],'blocked')

    def test_fixed_population_and_original_types(self):
        rows=m.catalog()
        self.assertEqual(len(rows),1566)
        self.assertEqual((rows[0]['source_row'],rows[-1]['source_row']),(2,1567))
        self.assertEqual(len({r['raw']['사업유형'] for r in rows}),5)
        self.assertEqual(len({r['raw']['현 사업추진단계'] for r in rows}),7)

    def test_independent_denominators_and_no_stage_inference(self):
        rows=[{'stages':{s:m.stage() for s in m.STAGES}} for _ in range(4)]
        rows[0]['stages']['cadastral']=m.stage('success','synthetic',True)
        rows[1]['stages']['cadastral']=m.stage('failure','synthetic',True)
        rows[2]['stages']['cadastral']=m.stage('blocked','synthetic',True)
        result=m.count_stages(rows)
        self.assertEqual(result['cadastral']['conditional_pass_rate'],1/3)
        self.assertEqual(result['cadastral']['tested_pass_rate'],1/2)
        self.assertEqual(result['cadastral']['overall_catalog_coverage'],1/4)
        self.assertIsNone(result['official_boundary']['conditional_pass_rate'])
        self.assertEqual(result['urban_object']['success'],0)

    def test_absent_official_ids_are_not_invented(self):
        rows=m.load(HERE/'reports/coverage_matrix.json')
        byid={r['source_row']:r for r in rows}
        self.assertIsNone(byid[447]['stages']['official_id']['official_id'])
        self.assertEqual(byid[447]['stages']['official_id']['reason'],'conflicting_project_name_and_type')
        self.assertEqual(byid[1481]['stages']['official_id']['official_id'],'BARA_0000000000524')

    def test_invalid_geometry_fails_closed(self):
        for geometry in (None, {'type':'Point','coordinates':[127,37]},
                         {'type':'Polygon','coordinates':[[[127,37],[128,38],[127,38],[128,37],[127,37]]]}):
            check,geom=geometry_check(geometry,'EPSG:4326')
            self.assertFalse(check['valid']); self.assertIsNone(geom)

    def test_version_and_absent_complete_schedule(self):
        value='1153010600101480001'
        for official,a,b in ((None,'v1','v1'),([value],'v1','v2'),([value],None,None)):
            result=compare_parcel_sets([value],official,boundary_version=a,schedule_version=b)
            self.assertEqual(result['state'],'blocked'); self.assertIsNone(result['complete'])

    def test_http_auth_quota_and_empty_are_distinct(self):
        self.assertEqual(outcome(500,b'server','features')['failure_category'],'provider_http_failure')
        self.assertEqual(outcome(403,b'denied','features')['failure_category'],'permission_denied')
        body=json.dumps({'type':'FeatureCollection','features':[]}).encode()
        self.assertEqual(outcome(200,body,'features')['outcome'],'empty')
        auth=b'<ServiceExceptionReport><ServiceException code="INVALID_KEY">bad</ServiceException></ServiceExceptionReport>'
        quota=auth.replace(b'INVALID_KEY',b'OVER_REQUEST_LIMIT')
        self.assertNotEqual(outcome(200,auth,'features').get('failure_category'),
                            outcome(200,quota,'features').get('failure_category'))

    def test_resume_and_tampered_private_capture(self):
        with tempfile.TemporaryDirectory(dir=m.ROOT/'.test-tmp') as tmp:
            private=Path(tmp); cp={'requests':{}}
            def fake(service,params,kind,output,credentials,enable_live):
                output.write_bytes(b'{}')
                return {'outcome':'success','saved_path':output.name,'saved_sha256':m.digest(b'{}')}
            with patch.object(m,'request',side_effect=fake) as transport:
                m.cache_request(private,cp,'city',{'x':1},'features',{})
                entry,called=m.cache_request(private,cp,'city',{'x':1},'features',{},enable_live=False)
                self.assertFalse(called); self.assertEqual(transport.call_count,1)
                (private/entry['saved_path']).write_bytes(b'tampered')
                with self.assertRaisesRegex(ValueError,'hash drift'):
                    m.cache_request(private,cp,'city',{'x':1},'features',{})

    def test_offline_missing_checkpoint_never_calls_api(self):
        with tempfile.TemporaryDirectory(dir=m.ROOT/'.test-tmp') as tmp,patch.object(m,'request') as transport:
            with self.assertRaisesRegex(ValueError,'missing required checkpoint'):
                m.cache_request(Path(tmp),{'requests':{}},'city',{},'features',{},enable_live=False)
            transport.assert_not_called()

    def test_failure_retry_is_bounded(self):
        with tempfile.TemporaryDirectory(dir=m.ROOT/'.test-tmp') as tmp,patch.object(m,'request',return_value={'outcome':'transport_error'}) as transport:
            cp={'requests':{}}
            for _ in range(4): m.cache_request(Path(tmp),cp,'city',{},'features',{},retry=True)
            self.assertEqual(transport.call_count,2)

    def test_all_catalog_rows_accounted_and_safety_held(self):
        rows=m.load(HERE/'reports/coverage_matrix.json')
        self.assertEqual(len({r['catalog_id'] for r in rows}),1566)
        for row in rows:
            self.assertIsNone(row['product_geometry']); self.assertIsNone(row['parcel_ids'])
            self.assertIsNone(row['legal_site_area_m2']); self.assertFalse(row['rule_enabled'])
            self.assertEqual(row['legal_verdict'],'needs_expert')
            for name in ('official_boundary','complete_pnu'):
                self.assertNotEqual(row['stages'][name]['state'],'success')
        summary=m.load(HERE/'reports/summary.json')
        for name,value in summary['stages'].items():
            self.assertEqual(sum(value[s] for s in ('success','failure','blocked','untested')),1566)
        self.assertEqual(summary['stages']['official_id']['success'],5)
        self.assertEqual(summary['stages']['cadastral']['success'],3)
        self.assertEqual(summary['stages']['urban_object']['success'],3)

    def test_holdouts_frozen_with_coverage_and_no_prior_case_leakage(self):
        protocol=m.load(HERE/'protocol.json'); samples=protocol['holdouts']
        frozen_hash=m.digest((HERE/'protocol.json').read_bytes())
        self.assertEqual(frozen_hash,m.load(HERE/'source_manifest.json')['protocol_sha256'])
        self.assertEqual(frozen_hash,m.load(HERE/'reports/sample_measurements.json')['input_hashes']['protocol.json'])
        self.assertEqual(frozen_hash,m.load(HERE/'reports/request_manifest.json')['protocol_sha256'])
        self.assertEqual({x['source_row'] for x in samples},{1481,447,1443,691,1317})
        for i in range(3): self.assertEqual(len({x['stratum'][i] for x in samples}),3)
        self.assertFalse(set(protocol['excluded_rows'])&{x['source_row'] for x in samples})
        earliest=min(e['requested_at'] for h in m.load(HERE/'reports/request_manifest.json')['requests'].values() for e in h)
        self.assertLess(protocol['frozen_at'],earliest)

    def test_region_type_stage_totals_and_source_not_covered(self):
        import csv
        with (HERE/'reports/coverage_summaries.csv').open(encoding='utf8',newline='') as f: rows=list(csv.DictReader(f))
        for dimension in ('province','type','project_stage','region_type_stage'):
            chosen=[r for r in rows if r['dimension']==dimension and r['stage']=='catalogued']
            self.assertEqual(sum(int(r['population_n']) for r in chosen),1566)
        self.assertTrue(all(x['state']=='catalog_not_covered' for x in m.load(HERE/'reports/summary.json')['outside_population']))


if __name__=='__main__': unittest.main()
