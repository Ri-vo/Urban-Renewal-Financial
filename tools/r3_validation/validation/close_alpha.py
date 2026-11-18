"""Offline closure of the revised Alpha contract. Never calls a public-data API."""
import argparse
import csv
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
import jsonschema
from pyproj import Transformer
from shapely.geometry import mapping,shape
from shapely.ops import transform
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run import ROOT,dump,table
from acquisition.http import classify
from processing.normalize import parse_workbook,normalize_buildings,aggregate_market,spatial_join
from validation.review_market import items_from_body

VERSION='r3-alpha-validation-v1'
REPORT=ROOT/'reports/closure-20261105'
G1='https://app.notion.com/p/40ffdcc06fc781bc9654f4030c94f6fa'


def read(path):return json.loads((ROOT/path).read_text(encoding='utf8'))


def verify_manifest(path):
    entries=read(path);verified=[]
    for e in entries:
        if not e.get('sample_path'):continue
        body=(ROOT/e['sample_path']).read_bytes()
        assert hashlib.sha256(body).hexdigest()==e['saved_sha256'],e['sample_path']
        assert classify(e['http_status'],body,e['kind'])['outcome']==e['outcome'],e['source']
        verified.append(e['sample_path'])
    return entries,verified


def evidence(value,status,source,scope,unit=None,reference=None,entry=None,record=None,limitations=()):
    entry=entry or {}
    return {'value':value,'evidence':{'status':'unknown' if value is None else status,'source_id':source,
            'source_url':entry.get('endpoint'),'reference_date':reference,'retrieved_at':entry.get('retrieved_at'),
            'spatial_scope':scope,'unit':unit,'transformation_version':VERSION,
            'source_version':'R3-recorded-through-87be0fc','source_record_id':record,
            'response_sha256':entry.get('response_sha256'),'saved_sha256':entry.get('saved_sha256'),
            'limitations':list(limitations)}}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--oa-raw-root',type=Path)
    args=parser.parse_args()
    manifest_paths=['reports/quoted-20261105/raw_manifest.json','reports/localhost-20261105/raw_manifest.json',
                    'reports/review-20261105/market_manifest.json','reports/review-20261105/parcel_manifest.json',
                    'reports/review-20261105/parcel_prefix_manifest.json','reports/review-20261105/alternative_manifest.json',
                    'reports/review-20261105/bonbun_inspection_manifest.json','reports/review-20261105/zero_subnumber_manifest.json']
    verified=[];manifests={}
    for path in manifest_paths:
        entries,paths=verify_manifest(path);manifests[path]=entries;verified.extend(paths)
    oa_manifest=read('reports/raw_manifest.json');oa=[]
    for seq,expected in [('1',472),('2',496)]:
        entry=next(e for e in oa_manifest if e['source']=='OA-'+seq)
        outcome={'source':'OA-'+seq,'recorded_success':entry['outcome']=='success','expected_rows':expected,
                 'response_sha256':entry['response_sha256'],'raw_replayed_now':False}
        if args.oa_raw_root:
            path=args.oa_raw_root/entry['saved_path']
            assert hashlib.sha256(path.read_bytes()).hexdigest()==entry['saved_sha256']
            rows,_=parse_workbook(path,'2026-03-31' if seq=='1' else '2026-06-30')
            assert len(rows)==expected
            outcome.update(raw_replayed_now=True,parsed_rows=len(rows))
        oa.append(outcome)
    building=read('data/processed/building_dong_observed_sample.json')
    building_entry=next(e for e in manifests[manifest_paths[0]] if e['source']=='building-gocheok-dong')
    raw_building=(ROOT/building_entry['sample_path']).read_bytes()
    items=[{c.tag:(c.text or '') for c in item} for item in ET.fromstring(raw_building).iter('item')]
    normalized=normalize_buildings(items,building_entry)
    assert len(normalized)==10 and len({r['pnu'] for r in normalized})==9
    for actual,stored in zip(normalized,building['records']):
        for field in ('building_pk','pnu','road_address','site_area_m2'):assert actual[field]==stored[field]
    market_entries=manifests['reports/review-20261105/market_manifest.json'];market_items=[]
    for e in market_entries:market_items.extend(items_from_body((ROOT/e['sample_path']).read_bytes()))
    market=aggregate_market(market_items,'11530','202606')
    assert len(market_items)==302 and all(e['total_count']==302 for e in market_entries)
    assert (market['valid_count'],market['cancelled_count'],market['invalid_count'])==(296,6,0)
    sample=read('data/processed/localhost_parcel_zone_sample.json');parcels=sample['parcels']
    zone_body=read(sample['urban_zones'][0]['geometry_source'])
    zones=zone_body['response']['result']['featureCollection']['features']
    converter=Transformer.from_crs('EPSG:4326','EPSG:5179',always_xy=True)
    projected=lambda g:mapping(transform(converter.transform,shape(g)))
    joined=spatial_join([{**p,'geometry':projected(p['geometry']),'crs':'EPSG:5179'} for p in parcels],
                        [{'zone_id':z.get('id',str(i)),'geometry':projected(z['geometry']),'crs':'EPSG:5179'} for i,z in enumerate(zones)],'EPSG:5179')
    assert len(joined)==3 and all(r['zones'] for r in joined)
    for actual,stored in zip(joined,sample['intersections']):assert abs(actual['area_m2']-stored['area_m2'])<1e-6
    dump(REPORT/'offline_verification.json',{'public_data_api_calls':0,'verified_response_bodies':len(verified),
         'unique_body_paths':len(set(verified)),'oa':oa,'building_records':len(normalized),'building_zero_site_area':sum(r['site_area_m2']==0 for r in normalized),
         'building_road_address_present':sum(r['road_address'] is not None for r in normalized),
         'market':market,'market_pages':len(market_entries),'market_query_total':302,
         'parcel_geometry_valid':sum(shape(p['geometry']).is_valid for p in parcels),'parcel_geometry_n':len(parcels),
         'zone_geometry_valid':sum(shape(z['geometry']).is_valid for z in zones),'zone_geometry_n':len(zones),
         'join_crs':'EPSG:5179','source_crs':'EPSG:4326','sample_intersections_replayed':len(joined),
         'unavailable_metrics':{'independent_pnu_match':'no_independent_site_truth;G1_scope',
           'site_spatial_coverage':'control9_is_not_official202_population;G1_scope',
           'area_relative_error':'no_same_meaning_date_independent_area;G1_scope',
           'api_source_freshness':'source_as_of_missing;record_creation_or_query_month_not_update_date'}})
    sources=list(csv.DictReader((ROOT/'reports/source_matrix.csv').open(encoding='utf-8-sig')))
    for row in sources:
        row['catalogue_url']=('https://data.seoul.go.kr/dataList/OA-22856/F/1/datasetView.do' if row['source_id']=='OA-22856'
                              else 'https://www.data.go.kr/data/'+row['source_id']+'/openapi.do')
        row['remaining_scope']='nonblocking_G1_or_consumer_adoption;production_conditions_before_launch'
        row.update(development_access='observed_sample_success',development_approval='technical_response_verified;account_console_not_inspected',
                   production_approval='unverified',production_quota='unverified',cache_redistribution='unverified_for_production',
                   restriction_owner='service_account_owner+B1_data_governance',verify_before='before_production_launch_or_public_redistribution',
                   alpha_allowed='internal_recorded_reference_sample_only',production_publish_enabled='false')
        if row['source_id']=='OA-22856':
            row.update(development_approval='public_file_no_API_key_required',production_approval='catalogue_unrestricted;deployment_use_review_pending',
                       production_quota='not_applicable_file;download_policy_unverified')
        if row['source_id'] in ('15123899','15123895'):row['fallback']='A_conditional_bounded_reference;C_missing_site_boundary;D_legal_decision'
        if row['source_id']=='15123973':row['development_access']='observed_normal_empty';row['fallback']='D_no_feature_display;C_official_manual_input'
    table(ROOT/'reports/source_matrix.csv',sources);table(REPORT/'source_matrix.csv',sources)
    dictionary=list(csv.DictReader((ROOT/'reports/data_dictionary.csv').open(encoding='utf-8-sig')))
    for row in dictionary:
        if row['source_id']!='OA-22856' and row['normalized_field']!='geometry':row['crs']='not_applicable'
        if row['normalized_field']=='geometry':row.update(unit='degree_coordinates_EPSG4326;area_m2_only_after_EPSG5179',type='GeoJSON_geometry')
        if row['source_id']=='building' and row['normalized_field']=='pnus':row['join_role']='provider_components_to_derived_PNU;not_independent_existence_or_site_membership'
    table(ROOT/'reports/data_dictionary.csv',dictionary)
    site=read('data/processed/atlas_contract_sample.json')['site'];oa_e=next(e for e in oa_manifest if e['source']=='OA-2')
    parcel=parcels[0];parcel_e=next(e for e in manifests[manifest_paths[1]] if e.get('candidate_pnu')==parcel['pnu'])
    site_fields={'site_name':evidence(site['site_name'],'observed','OA-22856','project_statistics_row',reference='2026-06-30',entry=oa_e,record='1081'),
                 'parcel_ids':evidence(None,'unknown','OA-22856','official_Gocheok4',limitations=['not_in_statistics;G1']),
                 'geometry':evidence(None,'unknown','OA-22856','official_Gocheok4',limitations=['no_validated_official_site_polygon;G1']),
                 'legal_site_area_m2':evidence(None,'unknown',None,'official_Gocheok4','m2',limitations=['legal_area_not_R3_assertion;G1']),
                 'authoritative_rule':evidence(None,'unknown',None,'official_Gocheok4',limitations=['reference_zone_not_legal_rule']),
                 'land_price_krw_m2':evidence(None,'unknown',None,'parcel','KRW/m2',limitations=['market_aggregate_not_land_price']),
                 'development_revenue_krw':evidence(None,'unknown',None,'project','KRW',limitations=['transaction_price_not_PF_revenue'])}
    market_fields={name:evidence(value,'derived','15126469','district11530/contract202606',unit,reference='2026-06',
                    entry={'endpoint':market_entries[0]['endpoint'],'retrieved_at':market_entries[-1]['retrieved_at']},record='11530/202606',
                    limitations=['derived_from_four_pages;hashes_in_reports/review-20261105/market_manifest.json','not_new_sale_site_price_or_revenue'])
                   for name,value,unit in [('valid_count',296,'transactions'),('cancelled_count',6,'transactions'),('median_amount_krw',market['median_amount_krw'],'KRW')]}
    fields={'site':site_fields,'parcel':{'pnu':evidence(parcel['pnu'],'observed','15123899','bounded_reference_parcel',entry=parcel_e,record=parcel['pnu'],limitations=['provider_assertion;not_site_membership']),
                'geometry':evidence(parcel['geometry'],'observed','15123899','bounded_reference_parcel',entry=parcel_e,record=parcel['pnu'],limitations=['EPSG4326;reference_not_survey'])},
            'building':{'pnu':evidence(normalized[0]['pnu'],'derived','15134735','Gocheok_first_page',entry=building_entry,record=normalized[0]['building_pk'],limitations=['derived_from_provider_components;not_official_site_identity']),
                        'site_area_m2':evidence(normalized[0]['site_area_m2'],'observed','15134735','building_register','m2',entry=building_entry,record=normalized[0]['building_pk'],limitations=['zero_is_observed_not_unknown;not_development_land_area'])},
            'market':market_fields,'unavailable':{name:evidence(None,'unknown',None,'not_measured',limitations=[reason]) for name,reason in read('reports/closure-20261105/offline_verification.json')['unavailable_metrics'].items()}}
    b1_schema=json.loads((ROOT.parents[1]/'services/data_adapter/schema.json').read_text(encoding='utf8'))
    validator=jsonschema.Draft202012Validator({'$ref':'#/$defs/field','$defs':b1_schema['$defs']})
    for group in fields.values():
        for field in group.values():validator.validate(field)
    policies={'candidate_list':{'class':'B','allowed':'dated_statistics_list','forbidden':'coordinates_or_current_status_inference'},
              'parcel_reference':{'class':'A','allowed':'only_returned_valid_reference_geometry_with_source_and_scope','forbidden':'whole_district_or_legal_accuracy_claim'},
              'zone_reference':{'class':'A','allowed':'bounded_reference_overlay_preserve_multiple_intersections','forbidden':'automatic_legal_zoning_decision'},
              'market_summary':{'class':'B','allowed':'district_contract_month_eligible_trade_summary','forbidden':'new_sale_price_land_price_PF_revenue'},
              'missing_official_site':{'class':'C','allowed':'authorized_official_manual_input;otherwise_hide','forbidden':'invented_or_nearest_polygon'},
              'legal_decision_and_missing_source':{'class':'D','allowed':'disabled_or_unknown','forbidden':'null_to_zero_safe_compliant'}}
    dump(ROOT/'data/processed/r3_alpha_handoff.json',{'contract_version':VERSION,'field_schema':'services/data_adapter/schema.json#/$defs/field',
         'purpose':'R3 validation handoff;not_a_B1_service_response_or_global_X1_schema_change','consumers':['B1','X1','DEV2'],
         'consumer_adoption':'B1_existing_vendor_not_modified;new_market_sample_handoff_for_followup_adoption',
         'field_examples':fields,'policies':policies,'production_enabled':False,
         'error_scenarios':{'auth_error':'observed_historical_401_403_and_domainless_key_error;explicit_recorded_fallback_or_disable',
             'empty':'observed_WFS_zero_and_land_use_NOT_FOUND;not_no_regulation',
             'malformed_response':'observed_header00_body_without_totalCount;never_valid_zero',
             'service_timeout':'observed_HTTP503_code05;not_transport_timeout',
             'transport_timeout':'synthetic_transport_test_only;no_live_claim',
             'partial':'observed3_of9_lookup;never_force_match_remaining6',
             'stale':'clock_policy_tested_by_B1;source_reference_unknown_stays_unknown'},
         'g1_handoff':{'task':G1,'evidence':'reports/review-20261105/pnu_diagnosis.json;source_documents.json',
                       'items':['official_site_boundary_and_date','reported202_population_identity','bounded_history_for_unmatched6','legal_area_or_zoning_truth'],
                       'blocks_r3':False}})
    assert all(s['restriction_owner'] and s['verify_before'] and s['production_publish_enabled']=='false' for s in sources)
    criterion_rows=[{'criterion':c['id'],'name':c['name'],'status':'PASS','evidence':refs} for c,refs in zip(read('config/alpha_acceptance.json')['criteria'],[
        'offline_verification.json;historical_and_current_manifests','offline_verification.json;quoted_building_and_review_market_metrics',
        'source_matrix.csv;unverified_owner_and_before_production_gate','../../data/processed/r3_alpha_handoff.json;B1_field_schema_validated',
        'test_results.txt;G1_handoff_nonblocking'])]
    dump(REPORT/'acceptance.json',{'disposition':'ACCEPT','r3_revised_scope_complete':True,'criteria':criterion_rows,
         'public_data_api_calls_this_review':0,'g1_completion_required':False,'production_permissions_asserted':False,
         'merge_gate':'separate_scope_security_regression_and_GitHub_CI_gate;not_G1','historical_HOLD':'superseded_by_revised_scope_only'})
    table(REPORT/'acceptance.csv',criterion_rows)
    print({'disposition':'ACCEPT','criteria':'5/5_PASS','public_data_API_calls':0,'verified_bodies':len(verified)})


if __name__=='__main__':main()
