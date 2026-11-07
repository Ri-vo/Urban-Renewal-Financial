"""Map a pinned real-project evidence packet into the existing inactive B2 path.

No public request can register rules. No inferred legal areas or activation record.
Document arithmetic uses an explicit hypothetical footprint, never the actual site.
"""
from copy import deepcopy
from datetime import date
import hashlib
import json
from pathlib import Path

from legal_api import ROOT, load_engine

HERE = Path(__file__).resolve().parent


def load_packet(path=None):
    path = Path(path) if path else HERE/'fixtures/real_site_packet.json'
    packet = json.loads(path.read_text(encoding='utf8'))
    return packet


def source_at_reference(source, reference_date):
    """Necessary date filter only; no approval/transitional applicability inference."""
    effective = source.get('effective_date')
    if not effective:
        return {'status':'BLOCKED','reason':'effective_date_unknown'}
    if date.fromisoformat(effective)>date.fromisoformat(reference_date):
        return {'status':'BLOCKED','reason':'source_not_effective_at_document_reference'}
    return {'status':'LIMITED','reason':'date_candidate_only_approval_events_and_transitions_unknown'}


def backend_case(packet, rule_id='SC-03'):
    """Do not copy the published lot area/ratio into legal numerator/denominator."""
    if rule_id not in ('SC-03','SC-04'):
        raise ValueError('unsupported_density_rule')
    site, plan = packet['site_id'],packet['plan_version']
    evidence = []
    for source in packet['sources']:
        evidence.append(dict(evidence_id=source['id'],source_uri=source['source_uri'],
            locator=source['locator'],sha256=source['sha256'],reference_date=source['reference_date'],
            retrieved_at=source['retrieved_at'],state='observed',site_id=site,plan_version=plan))
    numerator = 'building_footprint_m2' if rule_id=='SC-03' else 'far_counted_gfa_m2'
    # RuleDefinition has required string dates. Empty means unknown, NEVER notice date.
    rule = dict(rule_id=rule_id,rule_version=packet['candidate_version'],
        jurisdiction_code=packet['jurisdiction_code'],redevelopment_type='housing_redevelopment',
        site_id=site,parcel_ids=[],zoning=packet['observed_zoning'],plan_version=plan,
        notice_id=packet['notice_id'],effective_from='',effective_to=None,reviewed_until='2026-11-07',
        threshold_percent=None,numerator=numerator,denominator='legal_site_area_m2',
        legal_definition='unverified_same_legal_site_and_area_inclusions',
        legal_evidence_ids=[s['id'] for s in packet['sources']],review_evidence=[],
        reviewed_by=None,reviewed_at=None,activation='unverified')
    area = dict(value=None,unit='m2',evidence_id=packet['sources'][0]['id'],
                legal_definition=rule['legal_definition'])
    data = dict(site_id=site,parcel_ids=[],jurisdiction_code=packet['jurisdiction_code'],
        redevelopment_type='housing_redevelopment',zoning=packet['observed_zoning'],
        plan_version=plan,site_version=packet['candidate_version'],
        review_as_of=packet['assessment_date'],areas={'legal_site_area_m2':deepcopy(area),
        numerator:deepcopy(area)},evidence=evidence,plan_chain_status='unknown',
        exceptions_status='unknown',source_conflict=False)
    # Existing strict upstream constructor verifies exact field compatibility.
    load_engine().from_payload({'rule':rule,'input':data})
    return {'rule':rule,'input':data}


def configured_backend(packet):
    from services.screening_adapter import ScreeningService
    cases = [backend_case(packet,rule) for rule in ('SC-03','SC-04')]
    return ScreeningService(inactive_rules=[case['rule'] for case in cases])


def evaluate_project(packet, rule_id='SC-03'):
    """Actual existing transport -> B2 -> pinned R2 invocation, no mocks."""
    from services.screening_adapter.transport import evaluate_request
    case = backend_case(packet,rule_id)
    service = configured_backend(packet)
    return evaluate_request({'input':case['input'],'rule_id':rule_id},service)


def activation_disposition(packet, backend_response):
    """Evidence of a blocked decision only, not a new activation control mechanism."""
    return {'status':'BLOCKED','site_id':packet['site_id'],
        'candidate_version':packet['candidate_version'],'activated_rule_version':None,
        'activation_record':None,'active_real_rule_count':backend_response['rule_scope']['active_real_rules'],
        'blocking_ids':[g['id'] for g in packet['gaps']],
        'backend_reasons':backend_response.get('result',{}).get('reasons',[]),
        'current_legal_threshold':None,'activation_enabled':False,
        'mechanism':'Existing B2 collection remains inactive. RG3 ActivationRecord is a policy contract; '
                    'current B2 exposes no production real-rule approval/activation API.',
        'rollback':'Default OFF. Any future source/area/version change invalidates the scope; '
                   'new source review, independent oracle and RG1/RG3 approval required.'}
