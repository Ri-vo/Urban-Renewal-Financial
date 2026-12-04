"""Build a review from an exact catalog identity and its retained database evidence."""
from services.source_geo.site_identity import reviewed_site_backlinks

import re
from copy import deepcopy

from domain.finance.dev1_model import CONTRACT, MODEL, COSTS, REVENUES
from services.data_adapter.service import digest
from services.screening_adapter import ScreeningService
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.session import source_view
from services.x1_consumer.sessions import SessionError
from .source_geo_postgres import connection, database_mode, project_evidence
from .atlas_parcels import InventoryUnavailable
from .project_assessment import assess_project

EVIDENCE_FIELDS = ('project_type', 'development_stage', 'association_revenue', 'association_expenditure',
                   'pre_development_valuation', 'post_development_valuation', 'official_proportional_rate',
                   'official_contribution', 'construction_contract', 'construction_cost_amendment',
                   'approval_history', 'development_plan', 'pre_development_buildings', 'post_development_buildings')

CATALOG_ID = re.compile(r'molit:15160169:[0-9a-f]{64}:[1-9][0-9]{0,8}')


def project_catalog_id(site_id):
    """Resolve saved-review backlinks using the exact recorded site key."""
    if site_id.startswith('catalog:') and CATALOG_ID.fullmatch(site_id[8:]):
        return site_id[8:]
    if not database_mode():
        raise SessionError('project_review_unavailable', 404)
    with connection() as db:
        rows = reviewed_site_backlinks(db, site_id)
    if not rows:
        raise SessionError('project_review_unavailable', 404)
    if len(rows) != 1:
        raise SessionError('project_catalog_binding_changed', 409)
    return rows[0][0]


def catalog_only_request(site_id, catalog_date, catalog_id):
    """Start a partial DEV1 review with every financial and plan quantity unknown."""
    def unknown(unit='KRW'):
        return dict(value=None, status='unknown', unit=unit, note='No model input supplied.', as_of=catalog_date)

    def account():
        return dict(economic_total=unknown(), cash_total=unknown(), weights=None,
                    basis_note='No model input supplied.', vat_basis='not_applicable')

    plan_id = 'catalog-plan-' + digest(site_id)
    plan = dict(site_id=site_id, plan_id=plan_id, version=1, source_version='catalog-only',
                reference_date=catalog_date, area_unit='m2', evidence_status='unknown', evidence_ids=[catalog_id],
                scope='general_sale_notice', products=None, total_units=None,
                allocations=dict(general_sale=None, member_including_reserved=None, rental=None),
                areas=dict.fromkeys(('legal_site_area_m2', 'building_footprint_m2', 'other_residential_far_m2',
                                    'commercial_far_m2', 'above_grade_excluded_m2', 'below_grade_gfa_m2')),
                area_partition='unknown', construction_basis='explicit', construction_basis_area_m2=None)
    scenario = dict(site_id=site_id, plan_id=plan_id, plan_version=1, scenario_id=plan_id, version=1, currency='KRW',
                    **dict.fromkeys(('price_rows', 'commercial_price_krw_m2', 'construction_rate_krw_m2', 'periods',
                                     'receipt_weights', 'payment_weights', 'opening_cash_krw')))
    budget = dict(scope_note='Catalog selection with no model inputs.', coverage='partial',
                  base_evidence={k: dict(status='unknown', source_ref='catalog-only', as_of=catalog_date,
                                         note='No model input supplied.', vat_basis='not_applicable')
                                 for k in ('general_sale', 'commercial', 'construction')},
                  revenues={k: account() for k in REVENUES}, costs={k: account() for k in COSTS})
    finance = dict(opening_cash=unknown(), opening_debt=unknown(), opening_balance_date=None, schedule=[],
                   loan=dict(facility_id='unknown', borrower_id='unknown', purpose='Unavailable', limit=unknown(),
                             annual_rate_bps=unknown('bps_per_year'), available_from=None, maturity=None,
                             revolving=False, interest_mode='opening_balance_rate', terms_note='Terms unavailable.'))
    return dict(contract_version=CONTRACT, model_version=MODEL, plan=plan, scenario=scenario, budget=budget, finance=finance)


def inspect_project(catalog_id):
    if not isinstance(catalog_id, str) or not CATALOG_ID.fullmatch(catalog_id):
        raise SessionError('invalid_project_review_query')
    if database_mode():
        row, evidence = project_evidence(catalog_id)
    else:
        from .atlas_catalog import lookup
        row, evidence = lookup(catalog_id), None
    if not row:
        raise SessionError('project_review_unavailable', 404)
    catalog_date = row['reference_date']
    raw = row['raw_fields']
    binding = evidence['binding'] if evidence else {}
    official = binding.get('official_project_id')
    fields = evidence['fields'] if evidence else {}
    project = dict(catalog_id=catalog_id, key=binding.get('review_key', catalog_id), official_project_id=official,
                   identity_url=binding.get('identity_url'), catalog_date=catalog_date,
                   status='partial' if evidence else 'catalog_only', spatial=fields.get('spatial', []),
                   finance=fields.get('finance', []), observations=evidence['observations'] if evidence else [],
                   notices=evidence['notices'] if evidence else [],
                   catalog_context=dict(project_type=raw['사업유형'].strip() or None,
                                        stage=raw['현 사업추진단계'].strip() or None, url=row['url']))
    available = {item['field'] for item in project['observations']}
    if project['notices']:
        available.add('approval_history')
    # Keep the existing snapshot address compatible with saved reviews.
    project['unavailable_fields'] = [field for field in EVIDENCE_FIELDS if field not in available]
    site = fields.get('site')
    if site is None:
        provenance = dict(status='unverified', reference_date=catalog_date, source_url=row['url'],
                          response_sha256=catalog_id.rsplit(':', 1)[0].rsplit(':', 1)[1], source_id='15160169')
        data = dict(site_name=raw['구역명칭'], district=raw['시군구'], project_type=raw['사업유형'])
        site = dict(site_id=binding.get('site_id', 'catalog:' + catalog_id), version=digest(row),
                    fields={k: dict(value=v, evidence=provenance) for k, v in data.items()})
    request = deepcopy(fields.get('request')) if fields.get('request') else catalog_only_request(site['site_id'], catalog_date, catalog_id)
    for value in (request['plan'], request['scenario']):
        value['site_id'] = site['site_id']
    snapshot_request = deepcopy(request)
    if not fields.get('request'):
        # Keep the historic source snapshot stable for already saved drafts.
        snapshot_request['finance']['opening_balance_date'] = catalog_date[:7] + '-01'
        snapshot_request['finance']['loan']['available_from'] = catalog_date[:7]
        snapshot_request['finance']['loan']['maturity'] = catalog_date[:7]
    # Retained research packets may contain dates explicitly marked as structural
    # placeholders; they are not project or loan dates and must stay unknown.
    finance = request['finance']
    if finance['opening_cash']['status'] == finance['opening_debt']['status'] == 'unknown':
        finance['opening_balance_date'] = None
    if 'structural' in finance['loan']['terms_note'].lower():
        finance['loan']['available_from'] = finance['loan']['maturity'] = None
    source = dict(contract_version='b1-data-v1', source='sites', mode='recorded', state='partial',
                  source_version=fields.get('source_version', catalog_id.rsplit(':', 1)[0]),
                  freshness=dict(retrieval='recorded', reference='unverified'), records=[site], total_count=1,
                  project_review=project, limitations=[
                      'Dated project records; current approval, parcel membership and financing terms are unverified.'])
    legal = fields.get('legal_notice_evidence')
    source['snapshot_id'] = digest(dict(source=source, legal_evidence=legal, request=snapshot_request))
    # Supplemental identification is not an approved financial input and does not
    # alter the historically pinned review source snapshot or existing sessions.
    from .identification import project_relationships
    project['identification'] = project_relationships(catalog_id)
    from .atlas_catalog import R6
    links = project['identification']['relationships']
    from .disclosure_comparison import retained_project_contracts
    from .legal_notices import retained_approval_history
    from .r8_membership import retained_approval_lineage, retained_registry_identity
    contracts, contract_state = [], 'unavailable'
    try:
        if database_mode() and project['identification']['state'] == 'ready':
            contracts = retained_project_contracts(links)
            contract_state = 'available' if contracts else 'missing'
    except InventoryUnavailable:
        contracts, contract_state = [], 'unavailable'
    try:
        registry = retained_registry_identity(catalog_id)
        if registry:
            from .atlas_catalog import lookup
            if lookup(catalog_id) == row:
                project['registry_identity'] = registry
        approvals = retained_approval_lineage(catalog_id) + retained_approval_history(official, links)
        approval_state = 'available' if approvals or project['notices'] else 'missing'
    except (OSError, ValueError):
        approvals, approval_state = [], 'unavailable'
    project['external_evidence'] = {
        'contracts': contracts, 'contract_state': contract_state,
        'approvals': approvals, 'approval_state': approval_state,
    }
    project['basic_information'] = {
        'fields': {key: (value.strip() if value.strip() not in R6.MISSING else None)
                   for key, value in raw.items()},
        'source_url': row['url'], 'reference_date': catalog_date,
        'catalog_edition': catalog_id.rpartition(':')[0], 'status': 'observed',
    }
    from .atlas_projects import catalog_address
    vicinity = catalog_address(raw)
    if vicinity:
        project['vicinity'] = vicinity
    assessment = project['assessment'] = assess_project(
        project, binding, packet_unavailable=bool(evidence and evidence.get('packet_unavailable')))
    project['assessment_binding'] = {
        'catalog_id': catalog_id, 'catalog_edition': catalog_id.rpartition(':')[0],
        'site_id': site['site_id'], 'site_version': site['version'],
        'source_version': source['source_version'], 'source_snapshot': source['snapshot_id'],
        'assessment_digest': digest(assessment),
    }
    if binding.get('evidence_snapshot') and official:
        project['reviewed_binding'] = {
            'catalog_id': catalog_id, 'site_id': site['site_id'],
            'catalog_raw_digest': binding['catalog_raw_digest'],
            'evidence_snapshot': binding['evidence_snapshot'],
        }
    # Existing clients can keep reading the original availability projection.
    project['data_availability'] = {'basic': 'available', **{
        key: {'observed': 'available', 'verified': 'available', 'reference': 'reference', 'queryable': 'reference'}.get(assessment[axis]['status'], 'unknown')
        for key, axis in (('spatial', 'spatial'), ('planning', 'planning'), ('market', 'market'), ('financial_evidence', 'finance'))
    }}
    available.update(key for key, value in (('project_type', project['catalog_context']['project_type']),
                     ('development_stage', project['catalog_context']['stage']), ('approval_history', approvals),
                     ('construction_contract', contracts)) if value)
    project['unavailable_fields'] = [field for field in EVIDENCE_FIELDS if field not in available]

    # The nationwide supply figure covers the catalog project. It supports a
    # development quantity independently of sale allocation, revenue and legal scope.
    units = project['basic_information']['fields'].get('공급 예정 세대수')
    if not fields.get('request') and units and re.fullmatch(r'[0-9]{1,9}', units):
        request['plan'].update(total_units=int(units), evidence_status='observed',
                               source_version=project['basic_information']['catalog_edition'])
    if legal:
        from .legal_notices import bind_notice_evidence
        bind_notice_evidence(source, site, legal)
    return dict(contract_version='review-source-1', fixture_case='recorded', simulated=False,
                response=source, view=source_view(source), financial_mapping_verified=False), request


def build_project(source, request):
    site, = source['records']
    plan = request['plan']
    mapping = dict(site_id=site['site_id'], site_version=site['version'], snapshot_id=source['snapshot_id'],
                   plan_site_id=plan['site_id'], basis='Dated catalog selection; plan and finance inputs are limited to the review scope.')
    pipeline = Pipeline(source, request, mapping, ScreeningService())
    # Evaluate the actual project scope. Unsupported rules stay unknown, with no synthetic payload.
    screening_id = site['site_id']
    catalog_type = source.get('project_review', {}).get('catalog_context', {}).get('project_type') or ''
    redevelopment_type = 'housing_redevelopment' if catalog_type.startswith('1)재개발') else 'unknown'
    payload = dict(site_id=screening_id, site_version=site['version'], plan_version=str(plan['version']),
                   parcel_ids=[], zoning=[], areas={}, evidence=[], jurisdiction_code=None,
                   redevelopment_type=redevelopment_type, review_as_of=plan['reference_date'],
                   plan_chain_status='unverified', exceptions_status='unverified', source_conflict=False)
    pipeline.attach_screening(pipeline.revision, payload, 'SC-03', dict(
        source_site_id=site['site_id'], source_site_version=site['version'], source_snapshot=source['snapshot_id'],
        plan_site_id=plan['site_id'], plan_version=plan['version'], screening_site_id=screening_id,
        screening_site_version=site['version'], screening_plan_version=payload['plan_version'],
        basis='Recorded project, legal rules inactive and parcel membership unverified.'))
    return pipeline
