"""Execute a fixed offline real-site integration investigation through X1/B2 HTTP."""
from copy import deepcopy
from fractions import Fraction
from http.server import HTTPServer
import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request,urlopen

from real_site import (HERE,ROOT,load_packet,backend_case,configured_backend,
                       source_at_reference,activation_disposition)
from legal_api import document_comparison
from services.x1_consumer.api import Handler
from services.data_adapter.service import DataService


def main():
    packet=load_packet();service=configured_backend(packet)
    server=HTTPServer(('127.0.0.1',0),Handler);server.screening_service=service
    thread=Thread(target=server.serve_forever,daemon=True);thread.start()
    endpoint=f'http://127.0.0.1:{server.server_port}/api/b2/evaluate'
    cases=[]
    for rule in ('SC-03','SC-04'):
        case=backend_case(packet,rule)
        cases.append((rule,{'input':case['input'],'rule_id':rule}))
    conflict=deepcopy(cases[0][1]);conflict['input']['source_conflict']=True
    cases.append(('source_conflict',conflict))
    historical=deepcopy(cases[0][1]);historical['input']['review_as_of']='2026-07-01'
    cases.append(('before_notice_reject',historical))
    gocheok=json.loads((ROOT/'services/screening_adapter/fixtures/gocheok4.json').read_text(encoding='utf8'))[0]
    cases.append(('gocheok_negative',{'input':gocheok['input'],'rule_id':'SC-03'}))
    injection=deepcopy(cases[0][1]);injection['activation']={'enabled':True}
    cases.append(('client_activation_reject',injection))
    replies=[]
    try:
        for name,body in cases:
            req=Request(endpoint,json.dumps(body,ensure_ascii=False).encode('utf8'),{'Content-Type':'application/json'})
            try:
                with urlopen(req,timeout=5) as response:
                    code=response.status;result=json.load(response)
            except HTTPError as error:
                code=error.code;result=json.load(error)
            replies.append(dict(case=name,endpoint='/api/b2/evaluate',method='POST',http_status=code,
                expected='http400_no_activation' if name=='client_activation_reject' else 'no_legal_verdict_null_numbers',
                actual=result))
    finally:
        server.shutdown();server.server_close();thread.join(timeout=5)
    main_reply=replies[0]['actual']
    doc=[]
    for label,footprint,expected_residual,expected_within in [
        ('T1 normal','25281.7','-100',True),('T2 exact','25282.7','0',True),
        ('T3 tiny-over','25282.7001','0.01',False),('T5 old-boundary-new-area','25290.2','750',False)]:
        actual=document_comparison(footprint,'50565.4','50')
        residual=Fraction(footprint)*100-Fraction('50565.4')*50
        doc.append(dict(case=label,area_m2='50565.4',hypothetical_footprint_m2=footprint,
            document_percent='50',independent_expected_residual=expected_residual,
            actual_residual_exact=str(residual),independent_expected_within=expected_within,
            actual=actual,matched=residual==Fraction(expected_residual) and actual['within_documented_limit']==expected_within,
            scope='reused_RG2_document_fixture_not_real_legal_oracle'))
    laws=json.loads((HERE/'fixtures/real_site_legal_sources.json').read_text(encoding='utf8'))
    versions=[dict(capture_id=s['capture_id'],title=s['title'],document_id=s['document_id'],
        requested_version=s['version_request'],effective_date=s['effective_date'],
        document_reference_date=packet['document_comparison_date'],
        selection=source_at_reference(s,packet['document_comparison_date'])) for s in laws]
    source=DataService(now='2026-11-05T10:00:00+00:00').query('sites',mode='recorded')
    b1=dict(contract_version=source['contract_version'],state=source['state'],snapshot_id=source['snapshot_id'],
        site_id=source['records'][0]['site_id'],name=source['records'][0]['fields']['site_name']['value'],
        legal_site_area_m2=source['records'][0]['fields']['legal_site_area_m2']['value'],
        relation_to_gocheok_backend='explicit prior R3/R2 project association; no parcel verification',
        mm7_catalog_import='NOT IMPLEMENTED: official project packet joins directly to existing B2 input; no fabricated B1 row')
    report=dict(disposition='PARTIALLY_VERIFIED_RULE_OFF_DONE_FALSE',
        execution_path='Existing X1 Handler -> /api/b2/evaluate -> B2 evaluate_request -> ScreeningService -> pinned R2.evaluate',
        mocks_used=False,external_requests=0,financial_model_executed=False,
        evidence_reuse='RG2 original notice + R8B retained law bodies; R1/R3/R6/R7/G1/R8 registers for readiness only',
        backend_integration='VERIFIED inactive opt-in server configuration and actual HTTP; no production deployment or active legal result',
        b1_recorded_source=b1,http_cases=replies,independent_document_checks=doc,
        legal_source_candidates=versions,activation=activation_disposition(packet,main_reply),
        current_legal_expected=None,actual_project_legal_accuracy=None,
        historical_counterexample={'effective_date':'2026-09-18','as_of':'2026-08-13',
            'result':source_at_reference({'effective_date':'2026-09-18'},'2026-08-13')},
        missing_evidence=packet['gaps'],
        source_acquisition_requirement='Obtain only BCR/FAR-relevant MM7 Lot1 same-edition legal site/footprint/counted-GFA schedules, '
          'conditions, approval-event chronology and relevant transitions. Full national GIS/PNU reconstruction is not required.',
        tests_scope='No real-site legal positive oracle; blocked outputs independently expected from missing prerequisites; document arithmetic separate.')
    (HERE/'reports/real_site_execution.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf8',newline='\n')
    print(json.dumps({'http_cases':len(replies),'document_checks':len(doc),'all_document_checks_match':all(c['matched'] for c in doc),
                     'active_real_rules':service.active_real_rule_count,'done':False},ensure_ascii=False))


if __name__=='__main__':main()
