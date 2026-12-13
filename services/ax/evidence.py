"""Read-only, edition-bound evidence discovery for the selected review."""
from urllib.parse import urlencode
from itertools import combinations

from services.market_intelligence.geographic import (
    PAGE_SIZE, address_region, pinned_sources, regional_observations,
)
from services.market_intelligence.supply import candidate_rows
from services.review_ui.disclosure_comparison import retained_reference_search
from services.review_ui.project_review import EVIDENCE_FIELDS, inspect_project
from services.review_ui.source_geo_postgres import connection, database_mode
from services.source_geo.edition_refs import scoped_editions
from services.x1_consumer.sessions import SessionError

MARKET_FIELDS = {'supply_announcements', 'housing_models'}
MAX_PAGES = 5


def market_candidates(names, addresses, region):
    if not region:
        return {'state': 'unsupported', 'reason': 'region_missing', 'candidates': []}
    if not database_mode():
        return {'state': 'unavailable', 'reason': 'market_database_unavailable', 'candidates': []}
    with connection() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        active = scoped_editions(db, ('market',)).get('market')
        selected = active[3]['members'] if active else None
        sources = pinned_sources(db, selected) if active else pinned_sources(db)
        if active and sources.keys() != selected.keys():
            return {'state': 'unavailable', 'reason': 'market_edition_incomplete', 'candidates': []}
        rows, total, state = [], None, 'unavailable'
        for page in range(1, MAX_PAGES + 1):
            supply, _ = regional_observations(db, sources, [region],
                                              {'supply_page': page, 'occupancy_page': 1})
            state, total = supply['state'], supply['count']
            rows.extend(supply['rows'])
            if total is None or page * PAGE_SIZE >= total:
                break
    strong, partial = candidate_rows(rows, names=names, addresses=addresses,
                                     name_field='name', address_field='address')
    candidates = [dict(row, match='name_and_address', relationship='unverified') for row in strong]
    candidates += [dict(row, match='name_or_address', relationship='unverified') for row in partial]
    truncated = total is not None and len(rows) < total
    match = ('unavailable' if state in ('unavailable', 'unsupported') else
             'ambiguous' if len(candidates) > 1 else 'candidate' if candidates else 'unmatched')
    return dict(state=state, match_status=match, candidates=candidates, sources=sources,
                count=total, searched_rows=len(rows), truncated=truncated,
                housing_models_state='available' if 'housing_models' in sources else 'unavailable',
                limitation='Regional capture is partial; candidates are not confirmed project relationships.')


def observation_conflicts(observations, required):
    """Flag comparable-looking records for review without adjudicating them."""
    results = []
    for left, right in combinations(observations, 2):
        if (left.get('field') not in required or left.get('field') != right.get('field')
                or not left.get('label') or left.get('label') != right.get('label')
                or left.get('value') is None or right.get('value') is None
                or left.get('value') == right.get('value')):
            continue
        if not left.get('unit') or not left.get('scope') or not left.get('reference_date'):
            status = 'not_comparable'
        elif any(left.get(k) != right.get(k) for k in ('unit', 'scope', 'kind')):
            status = 'not_comparable'
        elif left.get('reference_date') != right.get('reference_date') or left.get('edition') != right.get('edition'):
            status = 'different_edition_or_date'
        else:
            status = 'conflicting'
        results.append({'status': status, 'reason': 'observation_values_differ_review_required',
                        'field': left['field'], 'observations': [left, right]})
    return results


def evidence(reverse, context, envelope, operation_id, intent, *, spatial=None):
    if set(intent) != {'path', 'catalog_id', 'required_fields'}:
        raise SessionError('ax_invalid_evidence_input')
    catalog_id, fields = intent['catalog_id'], intent['required_fields']
    if (not isinstance(catalog_id, str) or not isinstance(fields, list) or not fields
            or len(fields) > 32 or any(not isinstance(f, str) or not f or len(f) > 100 for f in fields)
            or len(fields) != len(set(fields))):
        raise SessionError('ax_invalid_evidence_input')
    source = envelope['view']['source']
    selected = source.get('project_review') or {}
    binding = selected.get('assessment_binding') or {}
    if catalog_id != selected.get('catalog_id') or binding.get('site_id') != envelope['view']['request']['plan']['site_id']:
        raise SessionError('ax_project_binding_mismatch', 409)

    reply, _ = inspect_project(catalog_id, spatial=spatial) if spatial is not None else inspect_project(catalog_id)
    fresh_source = reply['response']
    project = fresh_source['project_review']
    stale = fresh_source['snapshot_id'] != source['snapshot_id']
    basic = project.get('basic_information', {})
    raw = basic.get('fields', {})
    names = [raw.get('구역명칭') or '']
    address = project.get('vicinity') or ''
    region = address_region(address)
    if not region:
        region = ' '.join(filter(None, (raw.get('시도'), raw.get('시군구')))) or None

    disclosures = {'state': 'not_requested', 'items': []}
    if 'construction_contract' in fields and names[0]:
        try:
            found = retained_reference_search(urlencode({'mode': 'retained', 'project': names[0]}))
            disclosures = dict(state='available', truncated=found['truncated'],
                               items=[dict(row, relationship='unverified') for row in found['items']])
        except Exception:
            disclosures = {'state': 'unavailable', 'reason': 'retained_disclosures_unavailable', 'items': []}
    market = {'state': 'not_requested', 'candidates': []}
    if MARKET_FIELDS.intersection(fields):
        try:
            market = market_candidates(names, [address], region)
        except Exception:
            market = {'state': 'unavailable', 'reason': 'market_read_failed', 'candidates': []}

    unsupported = [f for f in fields if f not in set(EVIDENCE_FIELDS) | MARKET_FIELDS]
    missing = [f for f in fields if f in project.get('unavailable_fields', []) or f in unsupported or f in MARKET_FIELDS]
    conflicts = observation_conflicts(project.get('observations', []), fields)
    if project.get('identity_conflict'):
        conflicts.append({'status': 'conflicting', 'reason': 'project_identity_conflict'})
    for link in project.get('identification', {}).get('relationships', []):
        if link.get('status') in ('conflicting', 'ambiguous'):
            conflicts.append({'status': link['status'], 'reason': 'identity_relationship', 'source': link})
    if stale:
        conflicts.append({'status': 'unverified', 'reason': 'session_source_snapshot_changed'})
    return dict(path='evidence', status='partial', operation_id=operation_id,
                binding={'session_id': envelope['session_id'], 'event_version': envelope['event_version'],
                         'catalog_id': catalog_id, 'session_snapshot': source['snapshot_id'],
                         'retrieved_snapshot': fresh_source['snapshot_id']},
                project_review=project, disclosures=disclosures, market=market,
                conflicts=conflicts, missing_fields=missing, unsupported_fields=unsupported,
                limitations=['Search results are references and require existing validation and adoption.',
                             'External acquisition and automatic session changes are not supported.'])
