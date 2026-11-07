"""Reinspect retained originals and publish a bounded real-site evidence packet.

No network. Requires the original local RG2 PDF and previously captured legal
responses; public fixtures/results can be verified without those private inputs.
"""
from copy import deepcopy
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

from legal_api import normalize
from real_site import HERE

PDF_SHA='21d75fb25edf3376b35c2c5b989ead1fd5fa2819584dd408fb6e08a0eb62fac4'
ORIGINALS=Path('E:/algorithm/hw/Urban-Renewal-Financial/tmp/rg2-bcr')
GAPS=[
 ('B1','Same-version legal site-area ledger, statutory exclusions and Lot1/legal-site correspondence'),
 ('B2','Aggregate legally counted building footprint and FAR-counted GFA; per-building inclusion/exclusion schedule'),
 ('B3','BCR/FAR-relevant omitted decision book, drawings and attached conditions; notice PDF p20 verifies omission'),
 ('B4','Bounded subsequent amendment/correction chronology through assessment date; no absence inferred'),
 ('B5','Relevant application/review/approval event dates and design version, distinct from plan notice'),
 ('B6','Evidence-supported applicability/exclusion of relevant strengthening, relaxation and incentive pathways'),
 ('B7','Controlling historical editions/transitions linked to B5 events; notice-date candidate editions alone insufficient'),
 ('I1','No real-project legal oracle or approved RG3 ActivationRecord; current B2 real-rule activation API absent'),
]


def write(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')


def main():
    from pypdf import PdfReader
    pdf=next((ORIGINALS/'aug-week2').glob('*제2026-94호*'))
    assert hashlib.sha256(pdf.read_bytes()).hexdigest()==PDF_SHA
    reader=PdfReader(pdf)
    pages=[1,2,7,16,20]
    excerpt='\n'.join('PDF PAGE '+str(n)+'\n'+reader.pages[n-1].extract_text() for n in pages)
    (HERE/'fixtures/mm7_notice_excerpt.txt').write_text(excerpt,encoding='utf8',newline='\n')
    inspected=datetime.now(timezone.utc).isoformat()
    sources=[dict(id='mm7-notice-2026-94',source_uri='https://news.seoul.go.kr/citybuild/files/2026/08/6a869c854ef2f9.97797245.zip',
        locator='2026-94 / 면목7 PDF member pp1,2,7,16,20; Lot1 row; 25-page original',
        sha256=PDF_SHA,reference_date='2026-08-13',retrieved_at=inspected,
        acquisition='retained_RG2_original_reinspection_not_new_download',original_acquired_at=None,
        publication_date='2026-08-13',legal_effective_date=None,
        excerpt_sha256=hashlib.sha256((HERE/'fixtures/mm7_notice_excerpt.txt').read_bytes()).hexdigest())]
    historical=[]
    inputs=[('site_historical','planning_decree_at_notice_body',['84','85']),
            ('site_historical','building_decree_at_notice_body',['119']),
            ('site_historical','building_act_at_notice_body',['55']),
            ('full','urban_act_a_body',['16','17','54']),
            ('full','planning_act_a_body',['77','78']),
            ('full','seoul_a_body',['004400','004500','004600','004700','004800'])]
    for run,cap,articles in inputs:
        folder=HERE/'private'/run
        record=next(c for c in json.loads((folder/'manifest.json').read_text(encoding='utf8')) if c['capture_id']==cap)
        content=(folder/record['saved_path']).read_bytes()
        source=normalize(content,record,'서울특별시' if cap=='seoul_a_body' else '대한민국')
        selected=[p for p in source['provisions'] if p['reference'] in articles and p['kind'] in ('Y','조문')]
        historical.append({k:v for k,v in source.items() if k not in ('provisions','supplements_xml','tables_xml')}
                          |dict(capture_id=cap,provisions=selected,
                                supplement_nodes_count=len(source['supplements_xml']),
                                transition_review='UNRESOLVED: approval events absent; full supplements retained privately'))
        sources.append(dict(id='r8b:'+cap,source_uri=source['api'],
            locator=json.dumps(source['source_reference'],ensure_ascii=False)+' articles='+','.join(articles),
            sha256=source['raw_sha256'],reference_date=source['effective_date'],
            retrieved_at=source['retrieved_at'],acquisition='existing_R8B_capture' if run=='full' else 'bounded_historical_gap_call',
            effective_date=source['effective_date'],version=source['version_request']))
    write(HERE/'fixtures/real_site_legal_sources.json',historical)
    packet=dict(site_id='myeonmok7:lot1',official_project_id='260900001189v94',
        official_project_uri='https://cleanup.seoul.go.kr/cafe/mastr-cleanup-bsnsSumry/execute.do?cafeId=260900001189v94&div=sumry&stepSeCode=102',
        identity_scope='official notice MM7 Lot1 + prior RG2 reviewed city project identity; no cadastral membership claim',
        jurisdiction='서울특별시 중랑구',jurisdiction_code='11260',assessment_date='2026-11-07',
        document_comparison_date='2026-08-13',legally_controlling_reference_date=None,
        notice_id='서울특별시 중랑구 고시 제2026-94호',plan_version='MM7-N94-20260813-document-only',
        candidate_version='r8b-mm7-source-candidate-v1',observed_zoning=['제3종일반주거지역'],
        observations={'district_area_m2':'58400.9','prior_lot_area_m2':'50580.4','lot_area_m2':'50565.4',
          'type3_area_m2':'50565.4','document_bcr_limit_percent':'50','published_design_bcr_percent':'19.62',
          'planning_far_limit_percent':'266.09','document_legal_upper_far_percent':'300.00',
          'published_design_far_percent':'299.97','general_municipal_far_percent':'250',
          'height_m':'120','height_storeys':'35','elevation_m':'149','planned_units':'1515',
          'quantity_scope':'document observations only; survey caveat and approval-stage adjustments apply'},
        legal_site_area_m2=None,legal_building_footprint_m2=None,legal_far_counted_gfa_m2=None,
        sources=sources,gaps=[{'id':k,'missing':v} for k,v in GAPS],
        activation_enabled=False,real_project_legal_expected=None)
    write(HERE/'fixtures/real_site_packet.json',packet)
    # Read-only, pinned research references; no upstream code/files copied into PR29.
    upstream='f2eb52cc635698993d54b70b3022f15682f2fa3f'
    path='experiments/r8-api-transfer/reports/official_case_resolution.json'
    data=subprocess.check_output(['git','show',upstream+':'+path])
    official=json.loads(data)
    rows=[dict(rank=1,name='면목7 획지1',selection='primary',official_identity='verified source-scoped',
        notice='2024-27 ->2025-52 ->2026-32 ->2026-94; predecessors cited, not all originals rechecked',
        jurisdiction='서울 중랑구',date_readiness='notice date known; controlling approval events unknown',
        zoning_quantities='same-edition Lot1/Type3 area50565.4; BCR50; multi-tier FAR266.09/300',
        legal_area_readiness='missing legal site/footprint/counted-GFA ledger',backend='existing R2 fields; inactive B2 constructor registration',
        independent_expected='document arithmetic available; actual legal oracle null',
        source='RG2/R03 original PDF reinspection + PR29 legal captures',
        selection_reason='strongest same-edition lot/zoning/limit tables with explicit known blockers; not activation ready'),
      dict(rank=2,name='고척4',selection='negative_transfer',official_identity='R1/R3/R2/G1 source identity verified',
        notice='2014-87;2025-134;2026-08-28 nonpublic change metadata',jurisdiction='서울 구로구',
        date_readiness='latest change content/effect unverified',zoning_quantities='mixed Type3/industrial; historical plan BCR30/FAR270 observations',
        legal_area_readiness='old published site33672.8/building6820.3287 not current approved legal inputs; mixed scope',
        backend='already B1 recorded site + B2 inactive real candidate + X1 route',independent_expected='safe needs_expert/null; no legal pass oracle',
        source='main R3/R2/B2/G1',selection_reason='existing backend identity plus known mixed-zone, subsequent-version and source conflict counterexamples')]
    order={1317:3,691:4,1443:5,1481:6,447:10}
    for case in official['cases']:
        rows.append(dict(rank=order[case['source_row']],name=case['name'],selection='not_selected',
            official_identity=case['official_registry'],source_row=case['source_row'],
            notice_readiness=case['resolved_items'],specific_existing_checks=case['executed_checks'],
            legal_area_readiness='legal same-site denominator/numerator not established in existing packet',
            quantitative_readiness='no independently verified actual BCR/FAR oracle in inspected prior register',
            spatial_blockers_separate=case['remaining_blockers'],backend='R2 concepts reusable; no safe real rule registered',
            source=f'https://github.com/Ri-vo/Urban-Renewal-Financial/blob/{upstream}/{path}',
            selection_reason='lower ready legal-value/area/history evidence than MM7; not rejected solely for boundary/PNU gap'))
    for rank,name in [(7,'개포주공5'),(8,'영통2'),(9,'사직1')]:
        rows.append(dict(rank=rank,name=name,selection='not_selected',source='main experiments/r7-data-purity/reviews.json + R6 identity audit',
            official_identity='dated documentary identity supported',legal_area_readiness='unknown; no same-version legal area/ratio oracle in R7 scope',
            selection_reason='R7 source identities/notices are useful; no stronger legal quantitative packet demonstrated. No renewed acquisition.'))
    write(HERE/'reports/readiness_matrix.json',{'ranking_method':'qualitative ordered evidence-readiness review, not a performance score; list order is not proof of legal fitness',
        'source_commit':upstream,'source_sha256':hashlib.sha256(data).hexdigest(),
        'candidates':sorted(rows,key=lambda r:r['rank']),
        'spatial_policy':'full PNU/official polygon is not a universal legal-rule prerequisite; same-legal-site area correspondence may be proven by authoritative documents'})
    calls=json.loads((HERE/'private/site_historical/manifest.json').read_text(encoding='utf8'))
    write(HERE/'reports/site_historical_calls.json',[{k:v for k,v in c.items() if k!='records'} for c in calls])


if __name__=='__main__':main()
