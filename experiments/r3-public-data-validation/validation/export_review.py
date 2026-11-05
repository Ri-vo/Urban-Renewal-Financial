"""Publish bounded redacted evidence, current metrics and explicit unresolved causes."""
import hashlib
import csv
import json
import shutil
import sys
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run import ROOT,dump,table
from processing.normalize import aggregate_market
from validation.review_market import items_from_body


def main():
    run=ROOT/'runs/review-20261105';report=ROOT/'reports/review-20261105'
    api_manifests={}
    for file in ('market_manifest.json','parcel_manifest.json','parcel_prefix_manifest.json','alternative_manifest.json','bonbun_inspection_manifest.json','zero_subnumber_manifest.json'):
        entries=json.loads((run/'reports'/file).read_text(encoding='utf8'))
        if isinstance(entries,dict):entries=[entries]
        for e in entries:
            body=(run/'data/raw'/e['saved_path']).read_bytes()
            assert hashlib.sha256(body).hexdigest()==e['saved_sha256']
            sample=ROOT/'data/samples'/('review-'+e['saved_path'])
            sample.write_bytes(body);e['sample_path']='data/samples/'+sample.name
        dump(report/file,entries);api_manifests[file]=entries
    market=api_manifests['market_manifest.json'];items=[]
    for e in market:items.extend(items_from_body((ROOT/e['sample_path']).read_bytes()))
    aggregate=aggregate_market(items,'11530','202606')
    full_row_counts=Counter(json.dumps(r,sort_keys=True) for r in items)
    result={'data_id':'15126469','service':'RTMSDataSvcAptTrade','region':'11530','period':'202606',
            'reported_total':market[0]['total_count'],'retrieved_items':len(items),
            'pagination_complete':len(items)==market[0]['total_count'] and all(e['total_count']==market[0]['total_count'] for e in market),
            'aggregate':aggregate,'identical_row_excess':sum(n-1 for n in full_row_counts.values() if n>1),
            'deduplication':'none; identical contracts need not be errors; no transaction id in source',
            'source_reference_date':None,'retrieved_at':market[-1]['retrieved_at'],
            'applicability':'B_district_month_comparison_only;not_parcel_value_new_sale_price_or_PF_revenue'}
    dump(report/'market_aggregate.json',result)
    dump(ROOT/'data/processed/market_district_observed_sample.json',{'summary':result,'sample_records':items[:5]+[r for r in items if r.get('cdealType') or r.get('cdealDay')],
         'sample_selection':'first5_plus_all_cancellation_rows;not_random','all_records_in':'data/samples/review-market-*.xml'})
    original=json.loads((ROOT/'reports/localhost-20261105/pnu_lookup_audit.json').read_text(encoding='utf8'))
    exact=api_manifests['parcel_manifest.json'];prefix=api_manifests['parcel_prefix_manifest.json'];alternative=api_manifests['alternative_manifest.json']
    diagnosis=[]
    for old in original:
        candidate=old['candidate_pnu'];sub=[e for e in exact if e['candidate_pnu']==candidate and e['layer']=='lp_pa_cbnd_bubun'][0]
        other=[e for e in exact if e['candidate_pnu']==candidate and e['layer']=='lp_pa_cbnd_bonbun'][0]
        prefix_entry=next((e for e in prefix if e['pnu_prefix']==candidate[:15]),None)
        children=[]
        if prefix_entry:
            children=[f['properties']['pnu'] for f in json.loads((ROOT/prefix_entry['sample_path']).read_text(encoding='utf8'))['features']]
        alt=next((e for e in alternative if e.get('candidate_pnu')==candidate),None)
        diagnosis.append({'candidate_pnu':candidate,'original_exact_count':old['exact_match_count'],
                          'current_bubun_count':sub['record_count'],'alternative_data_count':alt['record_count'] if alt else None,
                          'bonbun_error':other['service_code'],'same_main_number_current_pnus':children,
                          'confirmed':'exact_lookup_success' if sub['record_count'] else 'current_exact_pnu_no_hit_on_both_routes;not_geometry_unavailability',
                          'hypothesis':None if sub['record_count'] else 'historical_lot_change_or_source_key_staleness;unproven',
                          'remaining':'independent_dated_land_register/movement_crosswalk' if not sub['record_count'] else 'site_membership_not_verified',
                          'owner_dependency':'R3_GIS;P1_source_provenance;Guro_cadastral_source',
                          'site_membership':'not_verified;not_selected_from_202_parcel_list'})
    dump(report/'pnu_diagnosis.json',diagnosis)
    documents=json.loads((run/'reports/document_manifest.json').read_text(encoding='utf8'))
    documents+=json.loads((run/'reports/document_get_manifest.json').read_text(encoding='utf8'))
    gazette=json.loads((run/'reports/gazette_manifest.json').read_text(encoding='utf8'))
    documents.append({'name':'seoul3480.pdf',**gazette,'reviewed_pdf_pages':[84,85,86,87,88,89,90,91,92,93],
                      'boundary_drawing_pdf_page':90,'printed_page':89,'not_machine_georeferenced':True})
    replay=ROOT/'runs/review-documents-20261105/reports/document_manifest.json'
    if replay.exists():documents.extend(json.loads(replay.read_text(encoding='utf8')))
    dump(report/'source_documents.json',documents)
    # Only boundary drawing thumbnails, never the whole gazette or personal-address HWP text.
    dest=ROOT/'data/samples/review-gocheok-boundary-2018.png'
    shutil.copyfile(run/'data/raw/seoul3480-90.png',dest)
    metrics=[{'metric':'market_request_success','numerator':len(market),'denominator':len(market),'value':1,'scope':'Guro_11530/202606','note':'HTTP200/result000;four_pages'},
             {'metric':'market_page_retrieval_fraction','numerator':len(items),'denominator':result['reported_total'],'value':len(items)/result['reported_total'],'scope':'same_query_API_total','note':'not_all_market_population_coverage'},
             {'metric':'market_eligible_fraction','numerator':aggregate['valid_count'],'denominator':len(items),'value':aggregate['valid_count']/len(items),'scope':'same_query','note':'cancelled6;invalid0'},
             {'metric':'cross_source_PNU_lookup','numerator':sum(d['current_bubun_count']>0 for d in diagnosis),'denominator':len(diagnosis),'value':sum(d['current_bubun_count']>0 for d in diagnosis)/len(diagnosis),'scope':'fixed9_control_candidates','note':'not_3/202_site_coverage'},
             {'metric':'district_geometry_coverage','numerator':None,'denominator':None,'value':None,'scope':'Gocheok4_reported202','note':'no_enumerated_current_202_PNU_population_or_georeferenced_polygon'}]
    table(report/'quality_metrics.csv',metrics)
    dump(report/'review_summary.json',{'market':result,'pnu_exact_matches':3,'pnu_candidates':9,
         'district_reported_parcel_count':202,'district_area_m2_2025':42207.9,'district_boundary_drawing_available':True,
         'district_current_pnu_list_available':False,'district_georeferenced_polygon_available':False,
         'vworld_authentication_blocked':False,'r3_done':False,'status':'IN_PROGRESS',
         'reason':'Source access and bounded samples verified; historical crosswalk, complete district identity and independently validated integration remain research/implementation work.'})
    initial_matrix=ROOT/'reports/source_matrix-initial.csv'
    if not initial_matrix.exists():shutil.copyfile(ROOT/'reports/source_matrix.csv',initial_matrix)
    sources=[
        {'source_id':'OA-22856','access':'verified_XLSX_2_versions','scope':'Seoul_472_and_496_rows','fallback':'B','licence':'catalogue_unrestricted','operation_status':'not_applicable_file','remaining':'current_site_boundary_not_in_statistics'},
        {'source_id':'15123899','access':'verified_VWorld_domain_localhost','scope':'fixed9_PNU_3_exact_hits_6_empty','fallback':'conditional_reference_not_general_A','licence':'catalogue_claim_only_not_legal_accuracy','operation_status':'commercial_operation_not_verified','remaining':'dated_source_PNU_crosswalk;full_Gocheok4_membership'},
        {'source_id':'15123895','access':'verified_13_urban_zone_features','scope':'bbox_of_3_control_parcels','fallback':'conditional_reference;legal_Screening_D','licence':'catalogue_claim_only','operation_status':'not_verified','remaining':'overlap_legal_scope_and_dates;not_all_regulations'},
        {'source_id':'15123973','access':'verified_normal_NOT_FOUND_0','scope':'same_control_bbox_only','fallback':'no_feature_display;not_no_regulation','licence':'catalogue_claim_only','operation_status':'not_verified','remaining':'official_plan_scope_and_source_reference'},
        {'source_id':'15134735','access':'verified_10_records','scope':'Gocheok_first_page_of_2978','fallback':'B_dong_reference;site_C_pending_verification','licence':'catalogue_unrestricted_claim','operation_status':'technical_access_verified_account_metadata_not_inspected','remaining':'full_site_building_join_and_historic_components'},
        {'source_id':'15126469','access':'verified_HTTP200_result000_4_pages','scope':'Guro11530_202606_302_rows_296_eligible_6_cancelled','fallback':'B_district_month_only','licence':'catalogue_unrestricted_claim','operation_status':'technical_access_verified_account_metadata_not_inspected','remaining':'production_adapter_downstream;not_price_or_PF_truth'},
    ]
    table(ROOT/'reports/source_matrix.csv',sources);table(report/'source_matrix.csv',sources)
    dictionary_path=ROOT/'reports/data_dictionary.csv';archive=ROOT/'reports/data_dictionary-initial.csv'
    if not archive.exists():shutil.copyfile(dictionary_path,archive)
    dictionary=list(csv.DictReader(archive.open(encoding='utf-8-sig')))
    for row in dictionary:
        if row['source_id']=='OA-22856':continue
        row['evidence']='observed_source_fields;canonical_transforms_derived;no_independent_legal_validation'
        if row['normalized_field']=='geometry':row['crs']='observed/requested_EPSG4326;explicit_transform_to_EPSG5179'
    table(dictionary_path,dictionary)
    print({'market_records':len(items),'valid':aggregate['valid_count'],'cancelled':aggregate['cancelled_count'],'exact_pnu_matches':3,'district_done':False})


if __name__=='__main__':main()
