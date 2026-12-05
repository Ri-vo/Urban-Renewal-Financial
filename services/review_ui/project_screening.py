"""Bind dated project observations to B2 without activating a legal rule."""
from datetime import date
import re
from urllib.parse import urlsplit

from domain.korean_identifiers import validate_pnu
from services.data_adapter.service import digest
from services.screening_adapter import ScreeningService
from services.screening_adapter.ratio_evidence import quantity

from .project_regulatory import checked_regulatory_evidence


AREA_FIELDS = {
    'site_area_m2': 'legal_site_area_m2',
    'building_footprint_m2': 'building_footprint_m2',
    'far_counted_gfa_m2': 'far_counted_gfa_m2',
    'gross_floor_area_m2': 'recorded_gross_floor_area_m2',
}
RATIO_FIELDS = ('building_coverage_ratio_pct', 'floor_area_ratio_pct')
OBSERVATION_FIELDS = {
    ('구역면적', '㎡'): 'recorded_zone_area_m2',
    ('획지 합계', '㎡'): 'recorded_total_lot_area_m2',
    ('대지면적', '㎡'): 'recorded_site_area_m2',
    ('건축면적', '㎡'): 'building_footprint_m2',
    ('총연면적', '㎡'): 'recorded_gross_floor_area_m2',
    ('용적률 산정용 연면적', '㎡'): 'far_counted_gfa_m2',
    ('건폐율', '%'): 'building_coverage_ratio_pct',
    ('용적률', '%'): 'floor_area_ratio_pct',
}
UNRESOLVED_RELATIONSHIPS = ('candidate', 'ambiguous', 'conflicting')


def _reference_date(item):
    raw = item.get('reference_date') or item.get('publication_date')
    try:
        return date.fromisoformat(raw).isoformat()
    except (ValueError, TypeError):
        return None


def _notice_key(item):
    return item['document_id'], item.get('source_sha256')


def _document_source(item, *, vicinity=False):
    sha = item.get('source_sha256')
    day = _reference_date(item)
    try:
        url = urlsplit(item.get('source_url') or '')
    except (ValueError, TypeError):
        return False
    return (isinstance(sha, str) and re.fullmatch(r'[a-f0-9]{64}', sha)
            and url.scheme == 'https' and url.hostname and (day or vicinity))


def notice_observations(project):
    """Preserve historical values per notice; select only the latest recorded area edition."""
    approvals = project.get('external_evidence', {})
    rows = (*project.get('notices', ()), *approvals.get('approvals', ()))
    by_document = {}
    for item in project.get('observations', ()):
        field = OBSERVATION_FIELDS.get((item.get('label'), item.get('unit')))
        if (field and item.get('field') in ('development_plan', 'post_development_buildings')
                and item.get('kind') == 'approved_plan'):
            by_document.setdefault(_notice_key(item), {}).setdefault(field, []).append(item.get('value'))
    editions = []
    for item in rows:
        day = _reference_date(item)
        key = _notice_key(item)
        values = {}
        is_original = (item.get('status') == 'original_obtained'
                       and item.get('relationship') not in UNRESOLVED_RELATIONSHIPS
                       and _document_source(item))
        if is_original:
            direct = item.get('observations') or {}
            for source, field in AREA_FIELDS.items():
                values[field] = [direct.get(source)]
            for field in RATIO_FIELDS:
                values[field] = [direct.get(field)]
            for field, observations in by_document.get(key, {}).items():
                values.setdefault(field, []).extend(observations)
        recorded = {}
        for field, candidates in values.items():
            accepted = {}
            for value in candidates:
                number = quantity(value)
                if number is not None and number > 0:
                    accepted.setdefault(number, value)
            if accepted:
                recorded[field] = dict(status='confirmed' if len(accepted) == 1 else 'conflicting',
                                       values=list(accepted.values()))
        editions.append({key: value for key, value in item.items() if key != 'observations'} | {
            'reference_date': day, 'recorded_values': recorded, 'scope': 'dated_notice_observation'})
    candidates = [row for row in editions if set(row['recorded_values']) - set(RATIO_FIELDS)]
    latest = max((row['reference_date'] for row in candidates), default=None)
    latest_editions = [row for row in candidates if row['reference_date'] == latest]
    selected = latest_editions[0] if latest_editions else None
    conflict = bool(selected and any(
        _notice_key(row) != _notice_key(selected) or row['recorded_values'] != selected['recorded_values']
        for row in latest_editions[1:]))
    if conflict:
        selected = None
    conflict = conflict or bool(selected and any(
        item['status'] == 'conflicting' for item in selected['recorded_values'].values()))
    return dict(status='conflicting' if conflict or project.get('identity_conflict') else
                'partial' if editions else approvals.get('approval_state', 'missing'),
                editions=editions, selected_area_edition=list(_notice_key(selected)) if selected else None)


def _document(item, context, *, vicinity=False):
    if not _document_source(item, vicinity=vicinity):
        return None
    sha, url = item['source_sha256'], item['source_url']
    day = _reference_date(item)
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
    regulatory, binding_status = checked_regulatory_evidence(source)
    if binding_status not in ('verified', 'missing'):
        return payload, ScreeningService()
    docs = {}
    approvals = project.get('external_evidence', {}).get('approvals', ())
    for item in (*project.get('notices', ()), *approvals):
        if item.get('relationship') in UNRESOLVED_RELATIONSHIPS:
            continue
        evidence = _document(item, payload)
        if evidence and (evidence['evidence_id'] not in docs or item.get('status') == 'original_obtained'):
            docs[evidence['evidence_id']] = evidence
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
        if version not in schedule_dates or not validate_pnu(pnu):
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
    for parcel in regulatory.get('parcels', ()):
        if parcel.get('basis') != 'regional_representative_parcel':
            continue
        item = dict(parcel, document_id=parcel['source_edition'] + ':' + parcel['source_record'])
        ref = _document(item, payload, vicinity=True)
        if ref:
            docs[ref['evidence_id']] = ref | {
                'locator': f"Regional catalog vicinity only, PNU {parcel['pnu']}, catalog edition "
                           f"{project['catalog_id'].rpartition(':')[0]}"}
    jurisdiction = regulatory.get('jurisdiction') or {}
    if jurisdiction.get('status') == 'confirmed' and jurisdiction.get('legal_code'):
        payload['jurisdiction_code'] = jurisdiction['legal_code']
        admin = jurisdiction['sources'][0]
        ref = _document(dict(admin, document_id=admin['edition'] + ':' + admin['code']), payload)
        if ref:
            docs[ref['evidence_id']] = ref | {'locator': 'Catalog administrative jurisdiction ' + admin['code']}
    history = regulatory.get('administrative_notices') or notice_observations(project)
    payload['source_conflict'] = history['status'] == 'conflicting' or jurisdiction.get('status') == 'conflicting'
    selection = history['selected_area_edition']
    if selection:
        notice, sha = selection
        evidence_id = notice + ':' + sha
        chosen = next(row for row in history['editions'] if _notice_key(row) == tuple(selection)
                      and row['recorded_values'])
        for field, item in chosen['recorded_values'].items():
            if field not in RATIO_FIELDS and item['status'] == 'confirmed':
                payload['areas'][field] = dict(value=item['values'][0], unit='m2', evidence_id=evidence_id,
                                              legal_definition='historical_notice:' + notice)
    payload['evidence'] = list(docs.values())
    if not docs:
        return payload, ScreeningService()
    payload['review_as_of'] = max(payload['review_as_of'], *(ref['reference_date'] for ref in docs.values()))
    # An unreviewed rule lets B2 evaluate the real evidence gates. Its threshold
    # and legal dates are unresolved, even when a publication date is known.
    rule = dict(rule_id='SC-03', rule_version='evidence:' + digest(docs), site_id=site['site_id'],
                jurisdiction_code=payload['jurisdiction_code'] or '', redevelopment_type=payload['redevelopment_type'],
                parcel_ids=[], zoning=[], plan_version=payload['plan_version'],
                notice_id=selection[0] if selection else '',
                effective_from='', effective_to=None, reviewed_until='', threshold_percent=None,
                numerator='building_footprint_m2', denominator='legal_site_area_m2',
                legal_definition='', legal_evidence_ids=list(docs), review_evidence=[],
                reviewed_by=None, reviewed_at=None, activation='unverified')
    return payload, ScreeningService(inactive_rules=[rule])
