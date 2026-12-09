"""Legacy assumed-plan selection for saved reviews and compatibility callers."""
from copy import deepcopy
from services.x1_consumer.sessions import SessionError
from .sources import inspect

FIELDS={'source_case','source_snapshot','site_id','use_fallback','confirm_assumptions'}


def select_source(body):
    if (not isinstance(body,dict) or set(body)!=FIELDS or body['confirm_assumptions'] is not True
            or type(body['use_fallback']) is not bool or not isinstance(body['source_case'],str)
            or not isinstance(body['site_id'],str) or not isinstance(body['source_snapshot'],str)):
        raise SessionError('explicit_assumed_mapping_required')
    try:inspection=inspect(body['source_case'])
    except ValueError as error:
        if str(error)=='source_fixture_disabled':raise SessionError('source_fixture_disabled',404) from None
        raise SessionError('invalid_source_case') from None
    original=inspection['response']
    source=original.get('fallback') if body['use_fallback'] else original
    if not source or source['state'] not in ('ready','partial','missing_fields'):
        raise SessionError('source_not_selectable',409)
    if source['snapshot_id']!=body['source_snapshot']:
        raise SessionError('source_snapshot_changed',409)
    matches=[s for s in source['records'] or [] if s['site_id']==body['site_id']]
    if len(matches)!=1:raise SessionError('selected_site_not_found',409)
    # Filter to one selected Site, but preserve the original response snapshot identity.
    selected=deepcopy(source);selected['records']=deepcopy(matches)
    notices = selected.get('legal_notice_evidence')
    if notices and (notices['site_id'], notices['site_version'], notices['source_version'], notices['source_snapshot']) != (
            matches[0]['site_id'], matches[0]['version'], source['source_version'], source['snapshot_id']):
        selected.pop('legal_notice_evidence')
    context={**deepcopy(body),'selected_mode':source['mode'],
             'original_state':original['state'],'mapping_verified':False}
    return selected,context


def build_selected(source, *, origin=None):
    if origin is not None:
        raise SessionError('explicit_rebind_fields_required', 422)
    from .project_review import build_project, catalog_only_request
    site = source['records'][0]
    reference = next((field['evidence'].get('reference_date') for field in site['fields'].values()
                      if field['evidence'].get('reference_date')), '2000-01-01')
    request = catalog_only_request(site['site_id'], reference, source['source_version'])
    return build_project(source, request)


def build_rebound(source, origin, fields, destination=None):
    """Transfer individually confirmed assumptions into an incomplete destination."""
    from .project_review import build_project
    if source['mode'] != 'recorded':
        raise SessionError('rebind_recorded_site_required', 409)
    allowed = {'construction_rate', 'interest_rate', 'footprint', 'sale_price'}
    if (not isinstance(fields, list) or not fields
            or any(not isinstance(item, str) or item not in allowed for item in fields)
            or len(fields) != len(set(fields))):
        raise SessionError('invalid_rebind_fields')
    base = build_project(source, destination) if destination is not None else build_selected(source)
    target = deepcopy(base.request)
    plan, scenario = origin['plan'], origin['scenario']
    if 'sale_price' in fields:
        rows = scenario.get('price_rows') or []
        destination_rows = target['scenario'].get('price_rows') or []
        evidence = origin['budget']['base_evidence']['general_sale']
        if (len(rows) != 1 or len(destination_rows) != 1 or evidence['status'] != 'assumed'
                or rows[0].get('price_krw') is None or destination_rows[0].get('price_krw') is not None
                or target['budget']['base_evidence']['general_sale']['status'] in ('observed', 'derived')
                or rows[0].get('type_id') != destination_rows[0].get('type_id')):
            raise SessionError('rebind_field_ineligible', 422)
        destination_rows[0]['price_krw'] = rows[0]['price_krw']
        target['budget']['base_evidence']['general_sale'] = deepcopy(evidence)
    if 'footprint' in fields:
        value = plan['areas']['building_footprint_m2']
        if (plan['evidence_status'] != 'assumed' or value is None
                or target['plan']['evidence_status'] not in ('unknown', 'assumed')
                or target['plan']['areas']['building_footprint_m2'] is not None):
            raise SessionError('rebind_field_ineligible', 422)
        target['plan']['areas']['building_footprint_m2'] = value
        target['plan']['evidence_status'] = 'assumed'
        target['plan']['evidence_ids'].append('confirmed-assumption:' + plan['source_version'])
    if 'construction_rate' in fields:
        value = scenario['construction_rate_krw_m2']
        evidence = origin['budget']['base_evidence']['construction']
        if (value is None or evidence['status'] != 'assumed' or target['scenario']['construction_rate_krw_m2'] is not None
                or target.get('p33_construction_total') or target['budget']['base_evidence']['construction']['status'] in ('observed', 'derived')):
            raise SessionError('rebind_field_ineligible', 422)
        target['scenario']['construction_rate_krw_m2'] = value
        target['budget']['base_evidence']['construction'] = deepcopy(evidence)
        from services.x1_consumer.finance_input import sync_construction_semantic_scope
        origin_includes = (
            origin.get('semantic_scope', {})
            .get('cost_finance', {})
            .get('construction', {})
            .get('includes_finance')
        ) if isinstance(origin.get('semantic_scope'), dict) else None
        sync_construction_semantic_scope(
            target,
            includes_finance=origin_includes if isinstance(origin_includes, bool) else None,
            preserve_includes_finance=False,
            create_if_missing=False,
        )
    if 'interest_rate' in fields:
        value = origin['finance']['loan']['annual_rate_bps']
        if value.get('status') != 'assumed' or value.get('value') is None or target['finance']['loan']['annual_rate_bps'].get('value') is not None:
            raise SessionError('rebind_field_ineligible', 422)
        target['finance']['loan']['annual_rate_bps'] = deepcopy(value)
    return build_project(source, target)
