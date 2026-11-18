"""Reproduce the source matrix and dictionary from captured official catalogue metadata."""
import json
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run import ROOT, table
from processing.normalize import FIELDS


def main():
    rows = []
    sources = [('OA-22856','https://data.seoul.go.kr/dataList/OA-22856/F/1/datasetView.do','B','file_download_and_parse_success','reference_snapshot_2026-03-31_and_2026-06-30'),
               ('15123899','https://www.data.go.kr/data/15123899/openapi.do','C','WFS_WMS_key_missing','no_real_features'),
               ('15123895','https://www.data.go.kr/data/15123895/openapi.do','D','VWorld_auth_probe_key_missing','layer_and_scope_not_verified'),
               ('15123973','https://www.data.go.kr/data/15123973/openapi.do','D','VWorld_auth_probe_key_missing','layer_and_scope_not_verified'),
               ('15134735','https://www.data.go.kr/data/15134735/openapi.do','D','HTTP401_service_code20','new_PK_and_lot_relations_not_verified'),
               ('15126469','https://www.data.go.kr/data/15126469/openapi.do','D','HTTP401_service_code20','Guro_11530_202606_no_trade_response')]
    for source_id,url,fallback,result,note in sources:
        metadata = {}
        if source_id != 'OA-22856':
            path = ROOT/'data/raw'/('catalog-'+source_id+'.txt')
            text = path.read_text(encoding='utf8')
            for block in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', text, re.S):
                try:
                    candidate = json.loads(block)
                    if isinstance(candidate, dict) and candidate.get('@type') == 'Dataset':
                        metadata = candidate
                except ValueError:
                    pass
        license_info = metadata.get('license', {})
        rows.append({'source_id':source_id,'catalogue_url':url,'title':metadata.get('name','서울특별시 도시정비사업 통계'),
                     'access_result':result,'fallback':fallback,
                     'catalogue_license':license_info.get('name','이용허락범위 제한 없음' if source_id=='OA-22856' else 'unknown') if isinstance(license_info,dict) else str(license_info),
                     'legal_accuracy':'not_verified_reference_only',
                     'commercial_redistribution':'catalogue_claim_only_operation_terms_not_verified',
                     'authentication':'none_public_file' if source_id=='OA-22856' else 'key_required_absent',
                     'quota':'not_applicable_download' if source_id=='OA-22856' else 'not_verified',
                     'operation_approval':'not_applicable_download' if source_id=='OA-22856' else 'not_verified',
                     'freshness':note,'owner':'R3','notes':'manual_fallback_file_not_yet_obtained' if fallback=='C' else note})
    table(ROOT/'reports/source_matrix-initial.csv',rows)
    dictionary = []
    headers = ['CODE','순번','자치구','구역명','위치1(지번주소)','위치2(도로명주소)','사업방법:공공/민간','사업방법:일반/재촉지구','사업유형','사업추진단계','기존가구수(멸실량)',
               '구역지정:최초','구역지정:변경최종','추진위원회','조합설립인가','건축심의','사업시행인가:최초','사업시행인가:변경최종','관리처분:최초','관리처분:변경최종',
               '이주:시작','이주:종료','착공','건립세대수:총합계','건립세대수:분양','건립세대수:임대']
    for i,(field,header) in enumerate(zip(FIELDS,headers),1):
        dictionary.append({'source_id':'OA-22856','raw_field':header,'position_1_based':i,'normalized_field':field,
                           'type':'date_or_source_value' if 12 <= i <= 23 else ('integer_or_source_value' if i in (2,11,24,25,26) else 'string_or_source_value'),
                           'unit':'households' if i in (11,24,25,26) else ('date' if 12<=i<=23 else ''),
                           'null_policy':'None/blank/-/미정 -> null; original strings preserved in raw_values',
                           'join_role':'provider_project_id_not_PNU' if field=='source_code' else 'attribute',
                           'evidence':'observed_raw;normalized_derived','crs':'not_present'})
    for source,raw,canonical,unit,role in [
        ('parcel','pnu','pnu','','exact_19_digit_key_syntax_not_existence'),
        ('parcel/zone','geometry','geometry','metres_after_explicit_projection','spatial_intersection'),
        ('building','mgmBldrgstPk','building_pk','','provider_PK_not_PNU'),
        ('building','sigunguCd/bjdongCd/platGbCd/bun/ji','pnus','','only_independently_validated_components'),
        ('market','dealAmount','amount_krw','10000_KRW_to_KRW','district_and_month_only'),
        ('market','cdealType/cdealDay','cancelled','','exclude_cancelled')]:
        dictionary.append({'source_id':source,'raw_field':raw,'position_1_based':'','normalized_field':canonical,'type':'candidate_schema',
                           'unit':unit,'null_policy':'unknown_not_zero','join_role':role,'evidence':'NOT_OBSERVED_SCHEMA_CANDIDATE','crs':'must_be_explicit_for_geometry'})
    table(ROOT/'reports/data_dictionary-initial.csv',dictionary)


if __name__=='__main__':
    main()
