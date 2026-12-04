"""Bind dated project observations to B2 without activating a legal rule."""
from functools import lru_cache
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from services.data_adapter.service import digest
from services.screening_adapter import ScreeningService


@lru_cache(maxsize=1)
def _recorded_zoning_context():
    path = Path(__file__).resolve().parents[1] / 'screening_adapter/fixtures/gocheok4.json'
    return json.loads(path.read_text(encoding='utf8'))[0]['input']


def _document(item, context, *, vicinity=False):
    sha = item.get('source_sha256')
    url = item.get('source_url') or ''
    day = item.get('reference_date') or item.get('publication_date')
    if (not sha or not re.fullmatch(r'[a-f0-9]{64}', sha) or urlsplit(url).scheme != 'https'
            or (not day and not vicinity)):
        return None
    state = ('derived' if vicinity else 'unknown' if item.get('status') in (
        'contents_unavailable', 'observed_metadata', 'cited_in_acquired_official_successor_not_original_retrieved')
        else 'observed')
    return dict(evidence_id=item['document_id'] + ':' + sha, source_uri=url,
                locator=item['document_id'], sha256=sha, reference_date=day or '',
                retrieved_at=item.get('retrieved_at') or '', state=state,
                site_id=context['site_id'], plan_version=context['plan_version'])


def project_screening(source, plan):
    site, = source['records']
    project = source.get('project_review') or {}
    catalog_type = project.get('catalog_context', {}).get('project_type') or ''
    payload = dict(site_id=site['site_id'], site_version=site['version'], plan_version=str(plan['version']),
                   parcel_ids=[], zoning=[], areas={}, evidence=[], jurisdiction_code=None,
                   redevelopment_type='housing_redevelopment' if catalog_type.startswith('1)재개발') else 'unknown',
                   review_as_of=max(plan['reference_date'], (project.get('catalog_date') or plan['reference_date'])),
                   plan_chain_status='unknown', exceptions_status='unknown',
                   source_conflict=bool(project.get('identity_conflict')))
    if payload['source_conflict']:
        return payload, ScreeningService()
    original = {}
    docs = {}
    approvals = project.get('external_evidence', {}).get('approvals', ())
    for item in (*project.get('notices', ()), *approvals):
        if item.get('relationship') in ('candidate', 'ambiguous', 'conflicting'):
            continue
        evidence = _document(item, payload)
        if evidence:
            docs.setdefault(evidence['evidence_id'], evidence)
            if item.get('status') == 'original_obtained':
                original[evidence['evidence_id']] = item
    schedule_dates = {item['document_id']: item.get('publication_date') for item in approvals
                      if item.get('relationship') in ('verified', 'supported')}
    schedules = {}
    for row in (project.get('identification') or {}).get('relationships', ()):
        if row['dataset'] != 'r8:membership' or row['status'] not in ('verified', 'supported'):
            continue
        trace = row.get('provenance') or {}
        if (trace.get('official_schedule') or {}).get('status') != 'success':
            continue
        version, pnu = trace.get('schedule_version'), trace.get('pnu')
        if version not in schedule_dates or not pnu:
            continue
        for ref in trace.get('provenance') or ():
            if ref['kind'] == 'recorded_partial_schedule':
                item = dict(document_id=version + ':partial_schedule', source_url=ref['url'],
                            source_sha256=ref['sha256'], reference_date=schedule_dates[version])
                evidence = _document(item, payload)
                if evidence:
                    key = evidence['evidence_id']
                    docs.setdefault(key, evidence)
                    schedules.setdefault(key, set()).add(pnu)
    for key, pnus in schedules.items():
        docs[key]['locator'] = 'Partial schedule only, PNU ' + ', '.join(sorted(pnus))
    location = (project.get('identification') or {}).get('location')
    if location and location.get('parcel_sha256') and location.get('source_url'):
        item = dict(document_id=location['source_edition'] + ':' + location['source_record'],
                    source_sha256=location.get('source_sha256'),
                    source_url=location.get('source_document_url') or location['source_url'],
                    reference_date=location['reference_date'], retrieved_at=location.get('retrieved_at'))
        ref = _document(item, payload, vicinity=True)
        if ref:
            docs[ref['evidence_id']] = ref | {
                'locator': f"Vicinity only, PNU {location['pnu']}, parcel edition {location['parcel_edition']}"}
    spatial_labels = {'구역면적': 'recorded_zone_area_m2', '획지 합계': 'recorded_total_lot_area_m2'}
    spatial = {}
    for item in project.get('observations', ()):
        if item.get('field') == 'development_plan' and item.get('unit') == '㎡' and item.get('label') in spatial_labels:
            key = item['document_id'] + ':' + item['source_sha256'] if item.get('source_sha256') else None
            if key in original:
                spatial.setdefault(key, {})[spatial_labels[item['label']]] = item['value']
    editions = [key for key, item in original.items() if item.get('observations') or key in spatial]
    newest = max((docs[key]['reference_date'] for key in editions), default=None)
    selected = [key for key in editions if docs[key]['reference_date'] == newest]
    if len(selected) == 1:
        key, = selected
        observation = original[key]['observations']
        recorded = _recorded_zoning_context()
        context = next((ref for ref in recorded['evidence'] if ref['sha256'] == docs[key]['sha256']), None)
        if context:
            payload.update(jurisdiction_code=recorded['jurisdiction_code'], zoning=recorded['zoning'])
            docs[key].update(retrieved_at=context['retrieved_at'], locator=context['locator'])
        recorded_areas = dict(legal_site_area_m2=observation.get('site_area_m2'),
                              building_footprint_m2=observation.get('building_footprint_m2'),
                              far_counted_gfa_m2=observation.get('far_counted_gfa_m2'),
                              **spatial.get(key, {}))
        for field, value in recorded_areas.items():
            if isinstance(value, str) and re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', value):
                payload['areas'][field] = dict(value=value, unit='m2', evidence_id=key,
                    legal_definition='historical_notice:' + original[key]['document_id'])
    payload['evidence'] = list(docs.values())
    if not docs:
        return payload, ScreeningService()
    payload['review_as_of'] = max(payload['review_as_of'], *(ref['reference_date'] for ref in docs.values()))
    # An unreviewed rule lets B2 evaluate the real evidence gates. Its threshold
    # and legal dates are unresolved, even when a publication date is known.
    rule = dict(rule_id='SC-03', rule_version='evidence:' + digest(docs), site_id=site['site_id'],
                jurisdiction_code=payload['jurisdiction_code'], redevelopment_type=payload['redevelopment_type'],
                parcel_ids=[], zoning=[], plan_version=payload['plan_version'],
                notice_id=original[selected[0]]['document_id'] if len(selected) == 1 else '',
                effective_from='', effective_to=None, reviewed_until='', threshold_percent=None,
                numerator='building_footprint_m2', denominator='legal_site_area_m2',
                legal_definition='', legal_evidence_ids=list(docs), review_evidence=[],
                reviewed_by=None, reviewed_at=None, activation='unverified')
    return payload, ScreeningService(inactive_rules=[rule])
