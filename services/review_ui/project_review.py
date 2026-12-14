"""Build a review from an exact catalog identity and its retained database evidence."""
from services.source_geo.site_identity import project_identifiers_conflict, reviewed_site_backlinks

import json
import re
from calendar import monthrange
from copy import deepcopy
from datetime import date
from decimal import Decimal

from domain.finance.dev1_model import CONTRACT, MODEL
from domain.quantity.c1_engine import ContractError, number
from services.data_adapter.service import digest
from services.source_geo.regional_catalog import EDITION_PATTERN, SOURCE_ID, catalog_fields, read_regional_evidence
from services.x1_consumer.finance_input import convert_legacy_request
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.session import source_view
from services.x1_consumer.sessions import SessionError
from .source_geo_postgres import catalog_snapshot, connection, database_mode, project_evidence
from .atlas_parcels import InventoryUnavailable
from .project_assessment import assess_project

EVIDENCE_FIELDS = ('project_type', 'development_stage', 'association_revenue', 'association_expenditure',
                   'pre_development_valuation', 'post_development_valuation', 'official_proportional_rate',
                   'construction_contract', 'construction_cost_amendment',
                   'approval_history', 'development_plan', 'pre_development_buildings', 'post_development_buildings')
# Keep the existing snapshot address compatible with saved reviews that predated F17 removal.
SNAPSHOT_EVIDENCE_FIELDS = EVIDENCE_FIELDS[:7] + ('official_contribution',) + EVIDENCE_FIELDS[7:]

CATALOG_ID = re.compile(EDITION_PATTERN + r':[1-9][0-9]{0,8}')


def project_catalog_id(site_id):
    """Resolve saved-review backlinks using the exact recorded site key."""
    if site_id.startswith('catalog:') and CATALOG_ID.fullmatch(site_id[8:]):
        return site_id[8:]
    if not database_mode():
        raise SessionError('project_review_unavailable', 404)
    with connection() as db:
        rows = reviewed_site_backlinks(db, site_id)
        if len(rows) > 1:
            # 같은 사업이 여러 카탈로그 판본에 검증돼 있으면(#238) 현재 활성 판본의 연결이 하나일 때만 그것을 쓴다.
            # 활성 판본에 하나가 아니면 임의로 고르지 않고 기존처럼 거절한다. 과거 판본은 catalog_id로 직접 조회한다.
            try:
                active = catalog_snapshot(db)[2]
            except InventoryUnavailable:
                active = None
            rows = [row for row in rows if active and row[0].startswith(active + ':')] or rows
    if not rows:
        raise SessionError('project_review_unavailable', 404)
    if len(rows) != 1:
        raise SessionError('project_catalog_binding_changed', 409)
    return rows[0][0]


def catalog_only_request(site_id, catalog_date, catalog_id):
    """Start a partial DEV1 review with every financial and plan quantity unknown."""
    def unknown(unit='KRW'):
        return dict(value=None, status='unknown', unit=unit, note='No model input supplied.', as_of=catalog_date)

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
                                 for k in ('general_sale', 'construction')},
                  revenues={}, costs={})
    finance = dict(opening_cash=unknown(), opening_balance_date=None, schedule=[],
                   loan=dict(facility_id='unknown', borrower_id='unknown', purpose='Unavailable',
                             annual_rate_bps=unknown('bps_per_year'),
                             interest_mode='explicit_schedule', terms_note='Terms unavailable.'))
    return dict(contract_version=CONTRACT, model_version=MODEL, plan=plan, scenario=scenario, budget=budget, finance=finance)


def _legacy_catalog_snapshot_request(site_id, catalog_date, catalog_id, *, regional=False):
    """Historic pre-#371 catalog_only_request shape used solely to keep saved source snapshots stable."""
    def unknown(unit='KRW'):
        return dict(value=None, status='unknown', unit=unit, note='No model input supplied.', as_of=catalog_date)

    def account():
        return dict(economic_total=unknown(), cash_total=unknown(), weights=None,
                    basis_note='No model input supplied.', vat_basis='not_applicable')

    legacy_revenues = ('member', 'rental', 'other')
    legacy_costs = ('land_rights', 'relocation', 'indirect', 'tax', 'contingency', 'other')
    snapshot = catalog_only_request(site_id, catalog_date, catalog_id)
    snapshot['contract_version'] = 'dev1-financial-1.0'
    snapshot['model_version'] = 'dev1-monthly-1.0'
    snapshot['budget']['base_evidence']['commercial'] = dict(
        status='unknown', source_ref='catalog-only', as_of=catalog_date,
        note='No model input supplied.', vat_basis='not_applicable')
    snapshot['budget']['revenues'] = {k: account() for k in legacy_revenues}
    snapshot['budget']['costs'] = {k: account() for k in legacy_costs}
    snapshot['finance']['opening_debt'] = unknown()
    snapshot['finance']['loan']['interest_mode'] = 'opening_balance_rate'
    snapshot['finance']['loan'].update(limit=unknown(), available_from=None, maturity=None, revolving=False)
    if not regional:
        snapshot['finance']['opening_balance_date'] = catalog_date[:7] + '-01'
        snapshot['finance']['loan']['available_from'] = catalog_date[:7]
        snapshot['finance']['loan']['maturity'] = catalog_date[:7]
    return snapshot


def regional_project_evidence(selected, catalog_id):
    record = selected['record']
    linked = selected['canonical_catalog_id'] != catalog_id
    return dict(catalog_id=catalog_id, record_id=record['record_id'], source=record['source'],
                fields=record['fields'], address=record['address'], development=record['development'],
                identity=record['identity'], identity_relationship=selected['identity_relationship'],
                assumptions={} if linked else regional_assumptions(record))


def snapshot_source(source):
    """snapshot 해시용 사본. 관측 행의 안정 업무 키 `field`(#294)는 해시 도입 뒤에 붙은 식별자라 뺀다.

    키를 넣은 채 해시하면 같은 기록의 snapshot_id가 바뀌어 기존 저장본 복원이
    `source_snapshot_changed`로 깨진다. 행의 값·출처·판본은 그대로 해시에 남는다.
    """
    project = source.get('project_review') or {}
    if not any('field' in row for group in ('spatial', 'finance') for row in project.get(group) or []):
        return source
    copied = deepcopy(source)
    for group in ('spatial', 'finance'):
        copied['project_review'][group] = [{key: value for key, value in row.items() if key != 'field'}
                                           for row in copied['project_review'][group]]
    return copied


def inspect_project(catalog_id, *, spatial=None):
    if not isinstance(catalog_id, str) or not CATALOG_ID.fullmatch(catalog_id):
        raise SessionError('invalid_project_review_query')
    regional = None
    if catalog_id.startswith(SOURCE_ID + ':'):
        if not database_mode():
            raise SessionError('project_review_unavailable', 404)
        with connection() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            selected = read_regional_evidence(db, catalog_id)
        if not selected:
            raise SessionError('project_review_unavailable', 404)
        if selected['canonical_catalog_id'] != catalog_id:
            reply, request = inspect_project(selected['canonical_catalog_id'], spatial=spatial)
            # A linked regional row is inspectable under its exact edition while
            # the existing canonical selection and saved snapshot stay intact.
            reply['response']['project_review']['regional_evidence'] = regional_project_evidence(selected, catalog_id)
            return reply, request
        regional = selected['record']
        regional_source = regional['source']
        row = dict(raw_fields=catalog_fields(regional), url=regional_source['source_url'],
                   reference_date=regional_source['reference_date'])
        evidence = None
    elif database_mode():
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
    if regional:
        project.update(status='partial', regional_evidence=regional_project_evidence(selected, catalog_id))
    available = {item['field'] for item in project['observations']}
    if project['notices']:
        available.add('approval_history')
    # Keep the existing snapshot address compatible with saved reviews.
    project['unavailable_fields'] = [field for field in SNAPSHOT_EVIDENCE_FIELDS if field not in available]
    site = fields.get('site')
    if site is None:
        provenance = dict(status='unverified', reference_date=catalog_date, source_url=row['url'],
                          response_sha256=catalog_id.rsplit(':', 1)[0].rsplit(':', 1)[1], source_id=regional['source']['source_name'] if regional else '15160169')
        data = dict(site_name=raw['구역명칭'], district=raw['시군구'], project_type=raw['사업유형'])
        site = dict(site_id=binding.get('site_id', 'catalog:' + catalog_id), version=digest(row),
                    fields={k: dict(value=v, evidence=provenance) for k, v in data.items()})
    plan_date = catalog_date
    if regional and (not plan_date or len(plan_date) == 7):
        if plan_date:
            year, month = map(int, plan_date.split('-'))
            plan_date = date(year, month, monthrange(year, month)[1]).isoformat()
        else:
            capture = regional_source['retrieved_at'] or regional_source['acquisition_or_local_mtime_utc']
            plan_date = date.fromisoformat(capture[:10]).isoformat()
        project['regional_evidence']['scenario_date_basis'] = (
            'reference_month_end' if catalog_date else
            'retrieval_date' if regional_source['retrieved_at'] else 'artifact_date')
    if fields.get('request'):
        raw_request = deepcopy(fields['request'])
        for value in (raw_request['plan'], raw_request['scenario']):
            value['site_id'] = site['site_id']
        snapshot_request = deepcopy(raw_request)
        request = convert_legacy_request(raw_request)
    else:
        request = catalog_only_request(site['site_id'], plan_date, catalog_id)
        for value in (request['plan'], request['scenario']):
            value['site_id'] = site['site_id']
        # Keep the historic source snapshot stable for already saved drafts (both regional and non-regional).
        snapshot_request = _legacy_catalog_snapshot_request(
            site['site_id'], plan_date, catalog_id, regional=bool(regional)
        )
    # Retained research packets may contain dates explicitly marked as structural
    # placeholders; they are not project or loan dates and must stay unknown.
    finance = request['finance']
    if finance['opening_cash']['status'] == (finance.get('opening_debt') or {}).get('status', 'unknown') == 'unknown':
        finance['opening_balance_date'] = None
    if 'structural' in finance['loan']['terms_note'].lower():
        for key in ('available_from', 'maturity'):
            if key in finance['loan']:
                finance['loan'][key] = None
        if (finance['loan'].get('interest_mode') == 'opening_balance_rate'
                and not finance.get('schedule')
                and (finance['loan'].get('annual_rate_bps') or {}).get('status') == 'unknown'):
            finance['loan']['interest_mode'] = 'explicit_schedule'
    source = dict(contract_version='b1-data-v1', source='sites', mode='recorded', state='partial',
                  source_version=fields.get('source_version', catalog_id.rsplit(':', 1)[0]),
                  freshness=dict(retrieval='recorded', reference='unverified'), records=[site], total_count=1,
                  project_review=project, limitations=[
                      'Dated project records; current approval, parcel membership and financing terms are unverified.'])
    legal = fields.get('legal_notice_evidence')
    source['snapshot_id'] = digest(dict(source=snapshot_source(source), legal_evidence=legal, request=snapshot_request))
    # Supplemental identification is not an approved financial input and does not
    # alter the historically pinned review source snapshot or existing sessions.
    from .identification import project_relationships
    project['identification'] = (
        project_relationships(catalog_id) if (not regional or database_mode())
        else dict(state='ready', catalog_edition=catalog_id.rpartition(':')[0], relationships=[])
    )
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
    if ((evidence and evidence.get('identity_conflict'))
            or project_identifiers_conflict(binding, project.get('registry_identity') or {})):
        project['identity_conflict'] = True
        available.clear()
        project['notices'] = []
        project['spatial'] = []
        project['finance'] = []
        project['observations'] = []
        approvals, approval_state = [], 'unavailable'
        contracts, contract_state = [], 'unavailable'
        legal = None
        request = catalog_only_request(site['site_id'], catalog_date, catalog_id)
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
    if regional:
        regional_reference = {'source_version': regional['source']['edition'], 'source_url': row['url'],
                              'source_record_id': regional['source']['source_record']}
        for axis, present in (('spatial', regional['address']['location']['location'] is not None),
                              ('planning', bool(project['regional_evidence']['assumptions']))):
            if present:
                assessment[axis].update(status='reference', reason='regional_source_observation',
                                        count=1, sources=[regional_reference])
    project['assessment_binding'] = {
        'catalog_id': catalog_id, 'catalog_edition': catalog_id.rpartition(':')[0],
        'site_id': site['site_id'], 'site_version': site['version'],
        'source_version': source['source_version'], 'source_snapshot': source['snapshot_id'],
        'assessment_digest': digest(assessment),
    }
    from .project_regulatory import regulatory_binding, spatial_regulatory_evidence
    from .project_screening import notice_observations
    regulatory = {
        **spatial_regulatory_evidence(project, spatial=spatial),
        'administrative_notices': notice_observations(project),
    }
    project['regulatory_evidence'] = regulatory | {'binding': {
        **regulatory_binding(source),
        'evidence_digest': digest(regulatory),
    }}
    if binding.get('evidence_snapshot') and official and not project.get('identity_conflict'):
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
    if not regional and (not fields.get('request') or project.get('identity_conflict')) and units and re.fullmatch(r'[0-9]{1,9}', units) and int(units) > 0:
        request['plan'].update(total_units=int(units), evidence_status='observed',
                               source_version=project['basic_information']['catalog_edition'])
    if fields.get('development_plan_inputs') and not project.get('identity_conflict'):
        for key, value in fields['development_plan_inputs'].items():
            if key == 'total_units':
                request['plan'][key] = int(value)
            else:
                request['plan']['areas'][key] = str(value)
        request['plan']['evidence_status'] = 'observed'
        request['plan']['evidence_ids'].append(binding['evidence_snapshot'])
    if legal:
        from .legal_notices import bind_notice_evidence
        bind_notice_evidence(source, site, legal)
    published_schedule = _validated_published_sale_schedule(
        fields.get('published_sale_schedule') if isinstance(fields, dict) else None,
        identity_conflict=bool(project.get('identity_conflict')),
    )
    if published_schedule is not None:
        project['published_sale_schedule'] = published_schedule
    from .project_regulatory_evaluation import evaluate_project_regulations
    project['regulatory_evaluations'] = evaluate_project_regulations(source)
    request = initialize_development_plan(source, request)
    request = initialize_project_finance(source, request)
    return dict(contract_version='review-source-1', fixture_case='recorded', simulated=False,
                response=source, view=source_view(source), financial_mapping_verified=False), request


def _validated_published_sale_schedule(raw, *, identity_conflict=False):
    """Consume pre-normalized published general-sale payment schedule without project-specific inference."""
    if identity_conflict or not isinstance(raw, dict):
        return None
    entries = raw.get('entries')
    if not isinstance(entries, list) or not entries:
        return None
    return deepcopy(raw)


C1_VALID_SCOPE_TYPES = frozenset({
    'redevelopment', 'reconstruction', 'small_scale', 'urban_env_residential',
    'urban_env_non_residential', 'residential_improvement', 'non_residential',
})

_EXCLUDED_OFFICIAL_CLASSIFICATIONS = frozenset({'prior', 'termination', 'superseded'})
_EXCLUDED_OFFICIAL_STATUSES = frozenset({'invalid', 'superseded', 'estimate', 'terminated'})
_EXCLUDED_OFFICIAL_RELATIONSHIPS = frozenset({'ambiguous', 'conflicting'})
_NOTICE_REC_KEY_TO_AREA_KEY = (
    ('legal_site_area_m2', 'legal_site_area_m2'),
    ('building_footprint_m2', 'building_footprint_m2'),
    ('recorded_gross_floor_area_m2', 'observed_total_gfa_m2'),
    ('far_counted_gfa_m2', 'observed_far_gfa_m2'),
)


def is_excluded_official_observation(obs) -> bool:
    if not isinstance(obs, dict):
        return True
    if obs.get('is_latest_valid') is False:
        return True
    if obs.get('classification') in _EXCLUDED_OFFICIAL_CLASSIFICATIONS:
        return True
    if obs.get('status') in _EXCLUDED_OFFICIAL_STATUSES:
        return True
    if obs.get('relationship') in _EXCLUDED_OFFICIAL_RELATIONSHIPS:
        return True
    return False


def conflicting_notice_area_keys(notices_meta) -> set[str]:
    """Return plan area keys explicitly affected by unresolved conflicts in administrative_notices."""
    if not isinstance(notices_meta, dict) or notices_meta.get('status') != 'conflicting':
        return set()
    conflicting: set[str] = set()
    editions = [
        ed for ed in (notices_meta.get('editions') or [])
        if isinstance(ed, dict) and not is_excluded_official_observation(ed)
    ]
    selected_key = notices_meta.get('selected_area_edition')
    selected_ed = None
    if isinstance(selected_key, list) and len(selected_key) == 2:
        selected_ed = next(
            (ed for ed in editions if ed.get('document_id') == selected_key[0] and ed.get('source_sha256') == selected_key[1]),
            None,
        )
    if selected_ed is not None:
        rec_vals = selected_ed.get('recorded_values') or {}
        for rec_key, area_key in _NOTICE_REC_KEY_TO_AREA_KEY:
            if (rec_vals.get(rec_key) or {}).get('status') == 'conflicting':
                conflicting.add(area_key)
        return conflicting

    dated = [ed for ed in editions if ed.get('reference_date') and (ed.get('recorded_values') or {})]
    if not dated:
        return {area_key for _, area_key in _NOTICE_REC_KEY_TO_AREA_KEY}
    latest_date = max(str(ed['reference_date']) for ed in dated)
    latest_editions = [ed for ed in dated if str(ed['reference_date']) == latest_date]
    for rec_key, area_key in _NOTICE_REC_KEY_TO_AREA_KEY:
        seen_vals: set[Decimal] = set()
        for ed in latest_editions:
            entry = (ed.get('recorded_values') or {}).get(rec_key) or {}
            if entry.get('status') == 'conflicting':
                conflicting.add(area_key)
                break
            for raw_v in entry.get('values') or ():
                try:
                    seen_vals.add(Decimal(str(raw_v).strip()))
                except Exception:
                    pass
        if len(seen_vals) > 1:
            conflicting.add(area_key)
    if not conflicting:
        return {area_key for _, area_key in _NOTICE_REC_KEY_TO_AREA_KEY}
    return conflicting


def _pick_unambiguous_decimal_obs(observations, *, fields, labels=(), units=('㎡', 'm2')):
    candidates = []
    for obs in observations:
        if is_excluded_official_observation(obs):
            continue
        if obs.get('kind') != 'approved_plan' or obs.get('verification') != 'reviewed':
            continue
        if obs.get('unit') not in units:
            continue
        if obs.get('field') not in fields and obs.get('label') not in labels:
            continue
        try:
            dec = number(str(obs.get('value')).strip(), 'obs', positive=True)
        except ContractError:
            dec = None
        if dec is None:
            continue
        candidates.append((str(obs.get('reference_date') or ''), str(obs['value']).strip(), obs))
    if not candidates:
        return None, None
    latest = max(ref for ref, _, _ in candidates)
    latest_rows = [(val, obs) for ref, val, obs in candidates if ref == latest]
    distinct = {Decimal(val): (val, obs) for val, obs in latest_rows}
    if len(distinct) != 1:
        return None, None
    return next(iter(distinct.values()))


def _pick_unambiguous_int_obs(observations, *, fields, labels=(), units=('세대', 'units'), minimum=0):
    candidates = []
    for obs in observations:
        if is_excluded_official_observation(obs):
            continue
        if obs.get('kind') not in ('approved_plan', 'published_plan') or obs.get('verification') != 'reviewed':
            continue
        if obs.get('unit') not in units:
            continue
        if obs.get('field') not in fields and obs.get('label') not in labels:
            continue
        raw = str(obs.get('value') or '').strip()
        if not re.fullmatch(r'\d{1,9}', raw):
            continue
        val = int(raw)
        if val < minimum:
            continue
        candidates.append((str(obs.get('reference_date') or ''), val, obs))
    if not candidates:
        return None, None
    latest = max(ref for ref, _, _ in candidates)
    latest_rows = [(val, obs) for ref, val, obs in candidates if ref == latest]
    distinct = {val: obs for val, obs in latest_rows}
    if len(distinct) != 1:
        return None, None
    val, obs = next(iter(distinct.items()))
    return val, obs


def initialize_development_plan(source, request):
    """Automatically adopt eligible official development-plan fields without overriding user assumptions."""
    project = source.get('project_review') or {}
    if project.get('identity_conflict'):
        return request

    from domain.finance.construction_benchmarks import normalize_project_scope
    from domain.quantity import c1_engine as c1
    from .construction_benchmarks import _extract_floors, _extract_project_type

    next_req = deepcopy(request)
    plan = next_req['plan']
    assumed = plan.get('evidence_status') == 'assumed'

    areas = plan.setdefault('areas', {})
    evidence_ids = list(plan.get('evidence_ids') or [])
    adopted_official = False

    def can_fill_area(key):
        if areas.get(key) is not None:
            return False
        # Do not mix a new official observation with an active alternative assumption.
        alternatives = {
            'building_footprint_m2': ('assumed_bcr_percent',),
            'observed_total_gfa_m2': ('assumed_total_gfa_m2', 'assumed_far_percent', 'assumed_far_gfa_m2'),
            'observed_far_gfa_m2': ('assumed_far_percent', 'assumed_far_gfa_m2', 'assumed_total_gfa_m2'),
        }
        return not any(areas.get(other) is not None for other in alternatives.get(key, ()))

    def _add_ref(ref):
        if isinstance(ref, str) and ref and ref not in evidence_ids:
            evidence_ids.append(ref)

    # 1. Areas from latest unambiguous approved notice edition
    notices_meta = (project.get('regulatory_evidence') or {}).get('administrative_notices') or {}
    conflicting_areas = conflicting_notice_area_keys(notices_meta)
    selected_key = notices_meta.get('selected_area_edition')
    if isinstance(selected_key, list) and len(selected_key) == 2:
        selected_edition = next(
            (
                ed for ed in notices_meta.get('editions') or []
                if not is_excluded_official_observation(ed)
                and ed.get('document_id') == selected_key[0]
                and ed.get('source_sha256') == selected_key[1]
            ),
            None,
        )
        if selected_edition:
            rec_vals = selected_edition.get('recorded_values') or {}
            for rec_key, area_key in _NOTICE_REC_KEY_TO_AREA_KEY:
                if area_key in conflicting_areas:
                    continue
                entry = rec_vals.get(rec_key) or {}
                if (
                    can_fill_area(area_key)
                    and entry.get('status') == 'confirmed'
                    and len(entry.get('values') or []) == 1
                ):
                    raw_val = str(entry['values'][0]).strip()
                    try:
                        c1.number(raw_val, area_key, positive=area_key == 'legal_site_area_m2')
                    except ContractError:
                        continue
                    candidate = deepcopy(plan)
                    candidate['areas'][area_key] = raw_val
                    try:
                        c1.calculate(candidate)
                    except ContractError:
                        continue
                    areas[area_key] = raw_val
                    _add_ref(selected_edition.get('document_id'))
                    adopted_official = True

    # 2. Eligible approved_plan observations (when still missing and not conflicted in notices)
    observations = project.get('observations') or []
    for area_key, obs_fields, obs_labels in (
        ('legal_site_area_m2', ('site_area_m2', 'legal_site_area_m2'), ('대지면적',)),
        ('building_footprint_m2', ('building_footprint_m2',), ('건축면적',)),
        ('observed_total_gfa_m2', ('gross_floor_area_m2', 'observed_total_gfa_m2'), ('총연면적',)),
        ('observed_far_gfa_m2', ('far_counted_gfa_m2', 'observed_far_gfa_m2'), ('용적률 산정용 연면적', '용적률 산정 연면적')),
    ):
        if area_key in conflicting_areas or not can_fill_area(area_key):
            continue
        val, obs = _pick_unambiguous_decimal_obs(observations, fields=obs_fields, labels=obs_labels)
        if val is None:
            continue
        candidate = deepcopy(plan)
        candidate['areas'][area_key] = val
        try:
            c1.calculate(candidate)
        except ContractError:
            continue
        areas[area_key] = val
        _add_ref((obs or {}).get('document_id') or (obs or {}).get('edition'))
        adopted_official = True

    # 3. Spatial summary rows (applied=True, observed) when still missing, unambiguous, and non-conflicted
    spatial_field_map = {
        'site_area_m2': 'legal_site_area_m2',
        'building_footprint_m2': 'building_footprint_m2',
        'gross_floor_area_m2': 'observed_total_gfa_m2',
        'far_counted_gfa_m2': 'observed_far_gfa_m2',
    }
    spatial_candidates: dict[str, list[tuple[str, str, dict]]] = {}
    for row in project.get('spatial') or []:
        if is_excluded_official_observation(row) or row.get('status') != 'observed' or not row.get('applied'):
            continue
        area_key = spatial_field_map.get(row.get('field'))
        if not area_key or area_key in conflicting_areas or not can_fill_area(area_key) or row.get('unit') not in ('㎡', 'm2'):
            continue
        raw_val = str(row.get('value') or '').strip()
        try:
            c1.number(raw_val, area_key, positive=area_key == 'legal_site_area_m2')
        except ContractError:
            continue
        spatial_candidates.setdefault(area_key, []).append((str(row.get('date') or ''), raw_val, row))
    for area_key, entries in spatial_candidates.items():
        latest_day = max(day for day, _, _ in entries)
        latest_rows = [(val, row) for day, val, row in entries if day == latest_day]
        distinct = {Decimal(val): (val, row) for val, row in latest_rows}
        if len(distinct) != 1:
            continue
        raw_val, row = next(iter(distinct.values()))
        candidate = deepcopy(plan)
        candidate['areas'][area_key] = raw_val
        try:
            c1.calculate(candidate)
        except ContractError:
            continue
        areas[area_key] = raw_val
        _add_ref(row.get('version'))
        adopted_official = True

    # 4. Supply quantities from official observations (never inferring allocations from total_units alone)
    allocations = plan.get('allocations')
    if allocations is None:
        allocations = dict(general_sale=None, member_including_reserved=None, rental=None)
        plan['allocations'] = allocations
    official_total, official_total_obs = _pick_unambiguous_int_obs(
        observations, fields=('total_units',), labels=('총세대수', '전체 세대수'), minimum=1,
    )
    catalog_edition = (project.get('basic_information') or {}).get('catalog_edition')
    if official_total is not None and (plan.get('total_units') is None or (not assumed and plan.get('source_version') == catalog_edition)):
        candidate = deepcopy(plan)
        candidate['total_units'] = official_total
        try:
            c1.calculate(candidate)
            plan['total_units'] = official_total
            _add_ref((official_total_obs or {}).get('document_id'))
            adopted_official = True
        except ContractError:
            pass

    for alloc_key, obs_fields, obs_labels in (
        ('general_sale', ('general_sale_units',), ('일반분양', '일반분양 세대수')),
        ('member_including_reserved', ('member_units_including_reserved', 'member_units'), ('조합원', '조합원·보류지', '조합원 배정')),
        ('rental', ('rental_units',), ('임대', '임대 세대수', '임대 배정')),
    ):
        if allocations.get(alloc_key) is not None:
            continue
        val, obs = _pick_unambiguous_int_obs(observations, fields=obs_fields, labels=obs_labels, minimum=0)
        if val is None:
            continue
        candidate = deepcopy(plan)
        candidate['allocations'][alloc_key] = val
        known = sum(v for v in candidate['allocations'].values() if type(v) is int)
        if type(candidate.get('total_units')) is int and known > candidate['total_units']:
            continue
        try:
            c1.calculate(candidate)
            allocations[alloc_key] = val
            _add_ref((obs or {}).get('document_id'))
            adopted_official = True
        except ContractError:
            pass

    # 5. Project scope type & floor counts (reusing benchmark extraction rules)
    if plan.get('project_scope_type') is None:
        raw_type = _extract_project_type(plan, source, project)
        norm_scope = normalize_project_scope(raw_type, households=plan.get('total_units'))
        if norm_scope in C1_VALID_SCOPE_TYPES:
            plan['project_scope_type'] = norm_scope

    above, below = _extract_floors(plan, project)
    if plan.get('max_above_ground_floors') is None:
        if above is None:
            above, _ = _pick_unambiguous_int_obs(
                observations, fields=('max_above_ground_floors',), labels=('최고 지상층수', '지상층수'),
                units=('층', 'floors'), minimum=1,
            )
        if isinstance(above, int) and above >= 1:
            plan['max_above_ground_floors'] = above
    if plan.get('max_underground_floors') is None:
        if below is None:
            below, _ = _pick_unambiguous_int_obs(
                observations, fields=('max_underground_floors',), labels=('최고 지하층수', '지하층수'),
                units=('층', 'floors'), minimum=0,
            )
        if isinstance(below, int) and below >= 0:
            plan['max_underground_floors'] = below

    if adopted_official and plan.get('evidence_status') == 'unknown':
        plan['evidence_status'] = 'observed'
    plan['evidence_ids'] = evidence_ids
    return next_req


def needs_housing_mix(source, request):
    project = source.get('project_review') or {}
    plan, scenario = request.get('plan'), request.get('scenario')
    if (not project.get('catalog_id') or project.get('identity_conflict')
            or not isinstance(plan, dict) or not isinstance(scenario, dict)
            or plan.get('products') is not None or scenario.get('price_rows') not in (None, [])):
        return False
    allocations = plan.get('allocations')
    total = allocations.get('general_sale') if isinstance(allocations, dict) else None
    return type(total) is int and total > 0


def initialize_housing_mix(source, request, *, bundle=None):
    """Fill missing general-sale products before the regular price benchmark pass."""
    if not needs_housing_mix(source, request):
        return request
    from services.ax.comparables import supply_references
    from services.market_intelligence.housing_mix import fill_expected_supply
    from services.market_intelligence.sale_price_benchmark import (
        _matched_site, default_price_rows, extract_project_region, get_sites,
    )

    plan = request['plan']
    # A restore command supplies its prefetched inventory, including unavailable snapshots.
    try:
        sites = bundle.get('sites') if bundle is not None else get_sites()
        project_site, _ = _matched_site(source, sites)
        supply = supply_references(extract_project_region(source), plan['reference_date'],
                                   plan['allocations']['general_sale'], expected_report=True,
                                   sites=sites or {}, project_site=project_site)
    except (InventoryUnavailable, OSError):
        supply = {}
    next_req = deepcopy(request)
    if fill_expected_supply(next_req, {'reviewed_supply': supply}, create_price_rows=False):
        next_req['scenario']['price_rows'] = default_price_rows(next_req['plan'])
        return next_req
    return request


def initialize_project_finance(source, request, *, cost=True, duration=True, sale_prices=True):
    """Auto-connect eligible direct observations and supported benchmarks into the initial ReviewRequest."""
    project = source.get('project_review') or {}
    if project.get('identity_conflict'):
        return request

    from domain.finance.construction_benchmarks import select_best_construction_cost_evidence
    from services.x1_consumer.finance_input import sync_construction_semantic_scope
    from .construction_benchmarks import BENCHMARK_VERSION, build_cost_adoption_request, recommend_for_session

    next_req = deepcopy(request)
    catalog_date = project.get('catalog_date') or '2026-11-05'

    # 1) Cost initialization (Priority: user-applied > resolved direct total/rate > supported benchmark > unknown)
    has_existing_cost = (
        next_req.get('p33_construction_total') is not None
        or (next_req.get('scenario') or {}).get('construction_rate_krw_m2') is not None
    )
    cost_kind, best_cost, direct_duration, _ = select_best_construction_cost_evidence(project)
    recommendation = None

    if cost and not has_existing_cost:
        if cost_kind == 'total' and best_cost is not None and best_cost.get('total_construction_cost_krw'):
            total_krw = int(best_cost['total_construction_cost_krw'])
            ev_status = best_cost.get('evidence_status') or 'observed'
            vat_basis = best_cost.get('vat_basis') or 'unknown'
            source_ref = best_cost.get('source_ref') or ''
            as_of = best_cost.get('as_of') or catalog_date
            note_payload = {
                'classification': best_cost.get('classification') or 'direct_contract_evidence',
                'source_classification': best_cost.get('source_classification'),
                'pricing_mode': best_cost.get('pricing_mode'),
                'evidence_status': ev_status,
                'vat_basis': vat_basis,
                'document_id': best_cost.get('document_id'),
                'edition': best_cost.get('edition'),
                'source_ref': source_ref,
                'as_of': as_of,
                'confirmation': 'auto_initial',
            }
            note_text = json.dumps(note_payload, ensure_ascii=False)
            next_req['scenario']['construction_rate_krw_m2'] = None
            next_req['p33_construction_total'] = {
                'value': total_krw,
                'unit': 'KRW',
                'status': ev_status,
                'source_ref': source_ref,
                'as_of': as_of,
                'note': note_text,
            }
            next_req['budget']['base_evidence']['construction'] = {
                'status': ev_status,
                'source_ref': source_ref,
                'as_of': as_of,
                'vat_basis': vat_basis,
                'note': note_text,
            }
            sync_construction_semantic_scope(
                next_req,
                includes_finance=None,
                preserve_includes_finance=False,
                evidence_ref=source_ref,
                create_if_missing=True,
            )
        elif cost_kind == 'unit_rate' and best_cost is not None:
            unit_rate = best_cost
            source_ref = unit_rate['source_url']
            as_of = unit_rate.get('reference_date') or catalog_date
            vat_basis = unit_rate.get('vat_basis') if unit_rate.get('vat_basis') in ('included', 'excluded', 'not_applicable') else 'unknown'
            raw_area_basis = unit_rate.get('area_basis') or 'unknown'
            compatible_area_bases = ('total_gfa_m2', 'explicit_or_total_gfa_required', 'unknown')
            area_basis_assumption = (
                'total_gfa_confirmed'
                if raw_area_basis == 'total_gfa_m2'
                else 'preliminary_total_gfa'
                if raw_area_basis in compatible_area_bases
                else 'incompatible_basis'
            )
            note_payload = {
                'classification': 'direct_unit_rate_evidence',
                'source_classification': unit_rate.get('classification'),
                'field': unit_rate.get('field'),
                'original_value': unit_rate['original_value'],
                'original_unit': unit_rate['original_unit'],
                'converted_rate_krw_m2': unit_rate['converted_rate_krw_m2'],
                'conversion_factor': '0.3025',
                'label': unit_rate.get('label'),
                'document_id': unit_rate.get('document_id'),
                'edition': unit_rate.get('edition'),
                'vat_basis': vat_basis,
                'area_basis': raw_area_basis,
                'area_basis_assumption': area_basis_assumption,
                'confirmation': 'auto_initial',
            }
            next_req.pop('p33_construction_total', None)
            next_req['scenario']['construction_rate_krw_m2'] = unit_rate['converted_rate_krw_m2']
            # R4-A / P4: allow total_gfa_m2 for confirmed total_gfa_m2 or preliminary unknown-basis rates,
            # but never silently substitute total_gfa_m2 when source explicitly specifies an incompatible basis.
            if (
                next_req['plan'].get('construction_basis') == 'explicit'
                and next_req['plan'].get('construction_basis_area_m2') is None
                and raw_area_basis in compatible_area_bases
            ):
                next_req['plan']['construction_basis'] = 'total_gfa_m2'
            elif (raw_area_basis not in compatible_area_bases
                  and next_req['plan'].get('construction_basis') == 'total_gfa_m2'):
                next_req['plan']['construction_basis'] = 'explicit'
                next_req['plan']['construction_basis_area_m2'] = None
            next_req['budget']['base_evidence']['construction'] = {
                'status': unit_rate['evidence_status'],
                'source_ref': source_ref,
                'as_of': as_of,
                'vat_basis': vat_basis,
                'note': json.dumps(note_payload, ensure_ascii=False),
            }
            sync_construction_semantic_scope(
                next_req,
                includes_finance=None,
                preserve_includes_finance=False,
                evidence_ref=source_ref,
                create_if_missing=True,
            )
        else:
            recommendation = recommend_for_session({'source': source, 'request': next_req})
            cost_rec = recommendation.get('cost') or {}
            if cost_rec.get('classification') == 'supported_benchmark' and cost_rec.get('unit_rate_p50_krw_m2') is not None:
                preserve_basis = not (
                    next_req['plan'].get('construction_basis') == 'explicit'
                    and next_req['plan'].get('construction_basis_area_m2') is None
                    and cost_rec.get('area_basis') == 'total_gfa_m2'
                )
                next_req = build_cost_adoption_request(
                    next_req,
                    recommendation,
                    percentile='p50',
                    preserve_construction_basis=preserve_basis,
                    confirmation='auto_initial',
                )

    # 2) Construction duration initialization (without fabricating start/end months)
    existing_sched = next_req.get('project_schedule') or {}
    existing_bench = next_req.get('construction_benchmark') or {}
    has_existing_duration = (
        existing_sched.get('construction_start') is not None
        or existing_sched.get('construction_end') is not None
        or isinstance(existing_bench.get('duration'), dict)
    )
    if duration and not has_existing_duration:
        dur_source = direct_duration
        if dur_source is not None and dur_source.get('base_months_rounded'):
            dur_meta = {
                'benchmark_version': BENCHMARK_VERSION,
                'classification': 'direct_contract_evidence',
                'rule_id': dur_source.get('rule_id') or 'direct_contract',
                'cell_key': dur_source.get('cell_key') or 'contract_disclosed',
                'duration_source': 'direct_contract',
                'adopted_months': int(dur_source['base_months_rounded']),
                'construction_start': None,
                'construction_end': None,
                'duration_semantics': dur_source.get('duration_semantics') or 'contractual_construction_period_months',
                'base_months_p50': dur_source.get('base_months_p50'),
                'document_id': dur_source.get('document_id'),
                'as_of': dur_source.get('as_of') or catalog_date,
                'source_ref': dur_source.get('source_ref') or '',
                'warnings': dur_source.get('warnings') or [],
                'limitations': dur_source.get('limitations') or [],
                'confirmation': 'auto_initial',
            }
            bench = deepcopy(existing_bench)
            bench['benchmark_version'] = BENCHMARK_VERSION
            bench['duration'] = dur_meta
            next_req['construction_benchmark'] = bench
        else:
            if recommendation is None:
                recommendation = recommend_for_session({'source': source, 'request': next_req})
            dur_rec = recommendation.get('duration') or {}
            if dur_rec.get('classification') == 'supported_benchmark' and dur_rec.get('base_months_p50') is not None:
                months = round(float(dur_rec['base_months_p50']))
                dur_meta = {
                    'benchmark_version': dur_rec['benchmark_version'],
                    'classification': dur_rec['classification'],
                    'rule_id': dur_rec['rule_id'],
                    'cell_key': dur_rec['cell_key'],
                    'duration_source': 'p50',
                    'adopted_months': months,
                    'construction_start': None,
                    'construction_end': None,
                    'primary_cohort': dur_rec.get('primary_cohort'),
                    'recent_sensitivity_cohort': dur_rec.get('recent_sensitivity_cohort'),
                    'duration_semantics': dur_rec.get('duration_semantics'),
                    'sample_n': dur_rec.get('sample_n'),
                    'p10_months': dur_rec.get('p10_months'),
                    'p25_months': dur_rec.get('p25_months'),
                    'base_months_p50': dur_rec.get('base_months_p50'),
                    'p75_months': dur_rec.get('p75_months'),
                    'p90_months': dur_rec.get('p90_months'),
                    'recent_2020_2026_n': dur_rec.get('recent_2020_2026_n'),
                    'recent_2020_2026_p50_months': dur_rec.get('recent_2020_2026_p50_months'),
                    'recent_2020_2026_p75_months': dur_rec.get('recent_2020_2026_p75_months'),
                    'as_of': dur_rec.get('as_of'),
                    'source_ref': dur_rec.get('source_ref'),
                    'source_provenance': dur_rec.get('source_provenance'),
                    'warnings': dur_rec.get('warnings') or [],
                    'limitations': dur_rec.get('limitations') or [],
                    'confirmation': 'auto_initial',
                }
                bench = deepcopy(existing_bench)
                bench['benchmark_version'] = BENCHMARK_VERSION
                bench['duration'] = dur_meta
                next_req['construction_benchmark'] = bench

    # 3) Connect complete & horizon-compatible published general-sale receipt schedules (R2.4)
    published_schedule = project.get('published_sale_schedule')
    periods = (next_req.get('scenario') or {}).get('periods') or []
    existing_payments = (next_req.get('project_schedule') or {}).get('payments')
    existing_receipts = (next_req.get('scenario') or {}).get('receipt_weights')
    has_receipts = isinstance(existing_receipts, list) and any(w is not None for w in existing_receipts)
    if (isinstance(published_schedule, dict)
            and existing_payments is None
            and not has_receipts
            and periods):
        entries = published_schedule.get('entries') or []
        sale_start = published_schedule.get('sale_start')
        all_months_valid = (
            isinstance(sale_start, str)
            and sale_start in periods
            and bool(entries)
            and all(isinstance(row.get('month'), str) and row['month'] in periods and row['month'] >= sale_start
                    and type(row.get('bps')) is int and 0 < row['bps'] <= 10_000 for row in entries)
            and sum(row['bps'] for row in entries) == 10_000
        )
        if all_months_valid:
            candidate_schedule = {
                'construction_start': (next_req.get('project_schedule') or {}).get('construction_start'),
                'construction_end': (next_req.get('project_schedule') or {}).get('construction_end'),
                'sale_start': sale_start,
                'payments': [{'kind': row['kind'], 'month': row['month'], 'bps': row['bps']} for row in entries],
            }
            from services.x1_consumer.project_schedule import general_sale_weights
            candidate_req = deepcopy(next_req)
            candidate_req['project_schedule'] = candidate_schedule
            try:
                weights = general_sale_weights(candidate_req)
                if weights and all(w is not None for w in weights):
                    next_req['project_schedule'] = candidate_schedule
            except ContractError:
                pass

    # 4) Connect eligible shared sale price benchmarks for missing general-sale prices
    if sale_prices:
        from services.market_intelligence.sale_price_benchmark import populate_finance_sale_prices
        next_req, _ = populate_finance_sale_prices(
            source, initialize_housing_mix(source, next_req), create_missing_rows=True,
        )

    return next_req


def regional_assumptions(record):
    """Eligibility depends on quantity meaning and this exact catalog row."""
    def option(key, value):
        return dict(value=value, field=key, evidence_id='regional-assumption:' +
                    digest(dict(record=record['record_id'], field=record['fields'][key])))

    result = {}
    field = record['fields']['households']
    if (field['status'] == 'observed' and field['unit'] == 'households'
            and field['semantic'] in {'planned_supply_total', 'planned_supply',
                                      'project_implementation_households'}
            and re.fullmatch(r'[1-9][0-9]{0,8}(?:\.0+)?', str(field['value']))):
        result['total_units'] = option('households', int(Decimal(field['value'])))
    far = record['fields']['far_percent']
    if far['status'] == 'observed' and far['unit'] == 'percent' and far['semantic'] == 'new_build_far':
        try:
            value = number(far['value'], 'assumed_far_percent', positive=True)
        except ContractError:
            value = None
        if value is not None:
            result['assumed_far_percent'] = option('far_percent', format(value, 'f'))
    return result


def verified_regional_record(source, *, allow_linked=False):
    """Resolve a pinned regional row and verify its canonical identity."""
    project = source.get('project_review') or {}
    regional = project.get('regional_evidence') or {}
    canonical_id = project.get('catalog_id')
    if project.get('identity_conflict') or not isinstance(canonical_id, str):
        return None
    # Reuse the confirmed, edition-bound alias lookup used by Atlas.
    if allow_linked and not regional and not canonical_id.startswith(SOURCE_ID + ':'):
        from .source_geo_postgres import _active_aliases
        try:
            if database_mode() and CATALOG_ID.fullmatch(canonical_id):
                edition, _, ordinal = canonical_id.rpartition(':')
                with connection() as db:
                    _, reg_source, reg_edition, _ = catalog_snapshot(db, regional=True)
                    _, aliases = _active_aliases(db, edition, reg_source)
                    matches = aliases.get(int(ordinal), ())
                    if len(matches) == 1:
                        selected = read_regional_evidence(db, f'{reg_edition}:{matches[0]}')
                        if selected and selected['canonical_catalog_id'] == canonical_id:
                            return f'{reg_edition}:{matches[0]}', selected['record']
        except (InventoryUnavailable, ValueError, KeyError):
            return None
    catalog_id = regional.get('catalog_id')
    if ((not allow_linked and catalog_id != canonical_id)
            or not isinstance(catalog_id, str) or not catalog_id.startswith(SOURCE_ID + ':')):
        return None
    try:
        if not database_mode():
            return None
        with connection() as db:
            selected = read_regional_evidence(db, catalog_id)
    except (InventoryUnavailable, ValueError, KeyError):
        return None
    if not selected or selected['canonical_catalog_id'] != canonical_id:
        return None
    record = selected['record']
    if (record['record_id'] != regional.get('record_id') or record['source'] != regional.get('source')
            or record['fields'] != regional.get('fields')):
        return None
    return catalog_id, record


def regional_planned_allocations(source, *, include_redevelopment_proxy=False, allow_linked=False):
    """Read only documented, same-row plan-stage counts from the pinned regional edition.

    Do not change the source snapshot. R2 verified Seoul column 11 as existing
    households; its use is limited to explicitly classified apartment reconstruction.
    See docs/ax/03_DB_SCHEMA.md and regional/sources.json.
    """
    resolved = verified_regional_record(source, allow_linked=allow_linked)
    if not resolved:
        return None
    catalog_id, record = resolved
    # Same worksheet and stage only: planned supply (Seoul), project
    # implementation (Gyeonggi). No mixing with new-build columns.
    columns = {
        'seoul-20260630.xlsx': ('planned_supply_total', 26, None),
        'gg-main.xlsx': ('project_implementation_households', 19, 17),
        'gg-special.xlsx': ('project_implementation_households', 20, 18),
    }
    name = (record.get('source') or {}).get('source_name')
    if name not in columns:
        return None
    semantic, rental_col, member_col = columns[name]
    household = record['fields']['households']
    total = regional_assumptions(record).get('total_units')
    if total is None or household.get('semantic') != semantic:
        return None

    def count_at(column):
        if column is None:
            return None
        raw = (record.get('raw_source') or {}).get(str(column), {}).get('value')
        if isinstance(raw, bool) or raw is None:
            return None
        value = str(raw).strip().replace(',', '')
        if not re.fullmatch(r'[0-9]{1,9}(?:\.0+)?', value):
            return None
        return int(Decimal(value))

    # The Gyeonggi reconstruction category does not distinguish apartment
    # reconstruction. Keep its existing planned-allocation path unchanged.
    raw_type = (record.get('raw_source') or {}).get('9', {}).get('value')
    apartment_reconstruction = (name == 'seoul-20260630.xlsx'
                                and isinstance(raw_type, str)
                                and re.sub(r'\s+', '', raw_type) == '공동주택재건축')
    redevelopment = (name == 'seoul-20260630.xlsx' and isinstance(raw_type, str)
                     and '재개발' in raw_type and '재건축' not in raw_type
                     and '비주거' not in raw_type and '도시정비' not in raw_type
                     and '도시환경' not in raw_type)
    existing_col = 11 if apartment_reconstruction or (include_redevelopment_proxy and redevelopment) else None
    existing = count_at(existing_col)
    existing = existing if existing is not None and existing > 0 else None
    existing_evidence_id = ('regional-existing-households:' + digest(dict(
        record=record['record_id'], source=record['source'], column=existing_col, value=existing))
        if existing is not None else None)
    return dict(total_units=total['value'], rental=count_at(rental_col),
                planned_member_units=count_at(member_col), existing_households=existing,
                existing_households_evidence_id=existing_evidence_id,
                source=dict(catalog_id=catalog_id, record_id=record['record_id'],
                    edition=record['source']['edition'], reference_date=record['source']['reference_date'],
                    source_url=record['source']['source_url'], semantic=semantic,
                    project_type=raw_type if name == 'seoul-20260630.xlsx' else None,
                    columns=dict(total=household['source_column'], rental=rental_col, member=member_col,
                                 existing_households=existing_col)),
                evidence_id=total['evidence_id'])


def adopt_regional_assumptions(source, request, selection):
    """Apply explicit scenario choices from the inspected snapshot, without trusting client values."""
    options = source['project_review'].get('regional_evidence', {}).get('assumptions', {})
    if selection != ['total_units'] or 'total_units' not in options or request['plan']['total_units'] is not None:
        raise SessionError('invalid_regional_assumption_selection')
    option = options['total_units']
    request['plan']['total_units'] = option['value']
    request['plan']['evidence_status'] = 'assumed'
    request['plan']['evidence_ids'].append(option['evidence_id'])

    request['plan'] = regional_allocation_preview(source, request['plan'])


def regional_allocation_preview(source, plan, *, allow_linked=False):
    """Return a detached plan with eligible blank allocations filled."""
    data = regional_planned_allocations(source, allow_linked=allow_linked)
    if (not data or data['total_units'] != plan.get('total_units')
            or data['source']['reference_date'] != plan.get('reference_date')):
        return plan
    option = {'value': data['total_units']}
    from domain.quantity.c1_engine import calculate
    trial = deepcopy(plan)
    trial['evidence_status'] = 'assumed'
    allocations = trial.get('allocations') or dict.fromkeys(
        ('general_sale', 'member_including_reserved', 'rental'))
    trial['allocations'] = allocations
    rental = data['rental']

    def adopt_allocation(current, key, value, ref):
        candidate = deepcopy(current)
        candidate['allocations'][key] = value
        if sum(v for v in candidate['allocations'].values() if type(v) is int) > option['value']:
            return current
        candidate['evidence_ids'].append(ref)
        try:
            calculate(candidate)
        except (ValueError, TypeError):
            return current
        return candidate

    if type(rental) is int and allocations.get('rental') is None:
        trial = adopt_allocation(
            trial, 'rental', rental,
            'regional-planned-rental:' + digest(dict(source=data['source'], value=rental)))

    # Keep rental adoption independent, but never weaken the original
    # same-stage joint consistency checks for member allocation.
    allocations = trial['allocations']
    member = data['planned_member_units']
    ref = None
    if type(member) is int:
        ref = 'regional-planned-member:' + digest(dict(source=data['source'], value=member))
    elif type(rental) is int and type(data['existing_households']) is int:
        if allocations.get('rental') == rental:
            member = data['existing_households']
            ref = data['existing_households_evidence_id']
    if ref is not None and type(member) is int and allocations.get('member_including_reserved') is None:
        current_rental = allocations.get('rental')
        known_sale = allocations.get('general_sale')
        known_rental = current_rental if current_rental is not None else rental
        compatible_rental = current_rental is None or rental is None or current_rental == rental
        within_total = member + (known_rental or 0) + (known_sale or 0) <= option['value']
        complete_match = (known_sale is None or current_rental is None
                          or member + known_sale + current_rental == option['value'])
        if compatible_rental and within_total and complete_match:
            trial = adopt_allocation(trial, 'member_including_reserved', member, ref)
    return trial if trial['allocations'] != plan.get('allocations') else plan


def member_input_preview(source, plan):
    """Manual review default only: existing households are an editable proxy, not verified members."""
    candidate = regional_allocation_preview(source, plan, allow_linked=True)
    member = (candidate.get('allocations') or {}).get('member_including_reserved')
    refs = [ref for ref in candidate.get('evidence_ids', []) if ref not in plan.get('evidence_ids', [])]
    ref = next((ref for ref in refs if ref.startswith(('regional-existing-households:', 'regional-planned-member:'))), None)
    if type(member) is int and ref:
        return dict(value=member, kind='existing' if ref.startswith('regional-existing-households:') else 'planned',
                    evidence_id=ref)
    if (plan.get('allocations') or {}).get('member_including_reserved') is not None:
        return None
    data = regional_planned_allocations(source, include_redevelopment_proxy=True, allow_linked=True)
    if not data or not data.get('existing_households_evidence_id'):
        return None
    member = data.get('existing_households')
    total = plan.get('total_units')
    if type(member) is not int or member <= 0 or type(total) is not int or total <= 0:
        return None
    trial = deepcopy(plan)
    allocations = trial.get('allocations') or dict.fromkeys(
        ('general_sale', 'member_including_reserved', 'rental'))
    trial['allocations'] = allocations
    allocations['member_including_reserved'] = member
    if sum(v for v in allocations.values() if type(v) is int) > total:
        return None
    from domain.quantity.c1_engine import calculate
    try:
        calculate(trial)
    except (ValueError, TypeError):
        return None
    return dict(value=member, kind='existing', evidence_id=data['existing_households_evidence_id'])


def build_project(source, request):
    site, = source['records']
    plan = request['plan']
    mapping = dict(site_id=site['site_id'], site_version=site['version'], snapshot_id=source['snapshot_id'],
                   plan_site_id=plan['site_id'], basis='Dated catalog selection; plan and finance inputs are limited to the review scope.')
    from .project_screening import project_screening
    payload, service = project_screening(source, plan)
    pipeline = Pipeline(source, request, mapping, service)
    pipeline.attach_screening(pipeline.revision, payload, 'SC-03', dict(
        source_site_id=site['site_id'], source_site_version=site['version'], source_snapshot=source['snapshot_id'],
        plan_site_id=plan['site_id'], plan_version=plan['version'], screening_site_id=site['site_id'],
        screening_site_version=site['version'], screening_plan_version=payload['plan_version'],
        basis='Recorded project, legal rules inactive and parcel membership unverified.'))
    return pipeline
