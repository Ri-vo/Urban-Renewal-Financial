"""Build a review from an exact catalog identity and its retained database evidence."""
from services.source_geo.site_identity import project_identifiers_conflict, reviewed_site_backlinks

import json
import re
from calendar import monthrange
from copy import deepcopy
from datetime import date
from decimal import Decimal
from pathlib import Path

from domain.finance.dev1_model import CONTRACT, MODEL
from domain.quantity.c1_engine import ContractError, number
from services.data_adapter.service import digest
from services.source_geo.regional_catalog import EDITION_PATTERN, SOURCE_ID, catalog_fields, read_regional_evidence
from services.x1_consumer.finance_input import convert_legacy_request
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.session import source_view
from services.x1_consumer.sessions import SessionError
from .source_geo_postgres import connection, database_mode, project_evidence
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


def inspect_project(catalog_id):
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
            reply, request = inspect_project(selected['canonical_catalog_id'])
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
        **spatial_regulatory_evidence(project),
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
    published_schedule = _extract_published_sale_schedule(project, fields, source)
    if published_schedule is not None:
        project['published_sale_schedule'] = published_schedule
    from .project_regulatory_evaluation import evaluate_project_regulations
    project['regulatory_evaluations'] = evaluate_project_regulations(source)
    request = initialize_project_finance(source, request)
    return dict(contract_version='review-source-1', fixture_case='recorded', simulated=False,
                response=source, view=source_view(source), financial_mapping_verified=False), request


def _extract_published_sale_schedule(project, fields, source):
    """Preserve structured published general-sale payment rules without altering the pinned snapshot."""
    if project.get('identity_conflict'):
        return None
    explicit = fields.get('published_sale_schedule') if isinstance(fields, dict) else None
    if isinstance(explicit, dict):
        return deepcopy(explicit)

    from services.source_geo.gocheok_notice import NOTICE_HASH
    hashes = {row.get('source_sha256') for row in (project.get('notices') or []) if isinstance(row, dict)}
    hashes.update(row.get('sha256') for row in (project.get('finance') or []) if isinstance(row, dict))
    legal = source.get('legal_notice_evidence') if isinstance(source, dict) else None
    if isinstance(legal, dict):
        hashes.update(row.get('sha256') for row in (legal.get('notices') or []) if isinstance(row, dict))
    if NOTICE_HASH not in hashes:
        return None

    dataset_path = Path(__file__).resolve().parent / 'data' / 'gocheok4_initial_sale_dataset.json'
    if not dataset_path.is_file():
        return None
    dataset = json.loads(dataset_path.read_text(encoding='utf-8'))
    rules = dataset.get('payment_rules')
    site_info = dataset.get('site') or {}
    if not isinstance(rules, dict):
        return None

    entries = []
    deposit_second = rules.get('deposit_second') or {}
    deposit_first = rules.get('deposit_first') or {}
    deposit_bps = int((Decimal(str(deposit_second.get('rate_of_unit_price', '0.10'))) * 10_000).to_integral_value())
    entries.append({
        'kind': 'deposit',
        'label': '계약금 (1·2차 합계 10%)',
        'month': None,
        'scheduled_date': None,
        'due_rule': deposit_first.get('due_rule') or 'contract_date',
        'first_deposit_per_unit_krw': deposit_first.get('amount_per_unit_krw'),
        'bps': deposit_bps,
        'status': 'date_unconfirmed',
    })
    for inst in rules.get('installments') or []:
        scheduled = inst.get('scheduled_date')
        rate = Decimal(str(inst.get('rate_of_unit_price', '0')))
        bps = int((rate * 10_000).to_integral_value())
        month_val = scheduled[:7] if isinstance(scheduled, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', scheduled) else None
        seq = inst.get('sequence')
        entries.append({
            'kind': 'installment',
            'label': f'중도금 {seq}차' if seq is not None else '중도금',
            'sequence': seq,
            'month': month_val,
            'scheduled_date': scheduled,
            'due_rule': 'scheduled_date',
            'bps': bps,
            'status': 'published' if month_val else 'date_unconfirmed',
        })
    balance = rules.get('balance') or {}
    bal_rate = Decimal(str(balance.get('rate_of_unit_price', '0.30')))
    bal_scheduled = balance.get('scheduled_date')
    bal_month = bal_scheduled[:7] if isinstance(bal_scheduled, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', bal_scheduled) else None
    expected_occ = site_info.get('expected_occupancy_month')
    entries.append({
        'kind': 'balance',
        'label': '잔금 (30%)',
        'month': bal_month,
        'scheduled_date': bal_scheduled,
        'reference_month': expected_occ if isinstance(expected_occ, str) and re.fullmatch(r'\d{4}-\d{2}', expected_occ) else None,
        'due_rule': balance.get('due_rule') or 'designated_occupancy_date',
        'bps': int((bal_rate * 10_000).to_integral_value()),
        'status': 'published' if bal_month else 'date_unconfirmed',
    })
    return {
        'source_ref': NOTICE_HASH,
        'reference_date': rules.get('reference_date'),
        'sale_start': None,
        'expected_occupancy_month': expected_occ,
        'status': 'published_partial',
        'actual_receipts_verified': False,
        'note': rules.get('note'),
        'entries': entries,
    }


def _extract_direct_duration_observation(project):
    """Extract structured direct construction duration (months) without display-label heuristics."""
    candidates = []
    for source_list, verification_key, date_key, url_key in (
        (project.get('observations') or [], 'verification', 'reference_date', 'source_url'),
        (project.get('finance') or [], 'status', 'date', 'url'),
    ):
        for idx, row in enumerate(source_list):
            if not isinstance(row, dict) or row.get('field') != 'construction_period_months':
                continue
            status = row.get(verification_key)
            if status not in ('reviewed', 'observed', 'derived'):
                continue
            if row.get('is_latest_valid') is False:
                continue
            if row.get('classification') in ('termination', 'prior'):
                continue
            if row.get('unit') not in ('개월', 'months'):
                continue
            raw_val = row.get('value')
            try:
                months_dec = Decimal(str(raw_val))
            except Exception:
                continue
            if not months_dec.is_finite() or months_dec <= 0 or months_dec != months_dec.to_integral_value():
                continue
            months = int(months_dec)
            if not 1 <= months <= 240:
                continue
            ref_date = row.get(date_key)
            source_url = row.get(url_key)
            if not isinstance(source_url, str) or not source_url.strip():
                continue
            candidates.append(((ref_date or '', idx), {
                'classification': 'direct_contract_evidence',
                'evidence_status': 'derived' if status == 'derived' or row.get('kind') == 'derived' else 'observed',
                'requires_user_confirmation': False,
                'rule_id': 'direct_contract',
                'cell_key': 'contract_disclosed',
                'duration_semantics': 'contractual_construction_period_months',
                'base_months_p50': float(months),
                'base_months_rounded': months,
                'contract_start_month': None,
                'contract_end_month': None,
                'document_id': row.get('document_id') or row.get('version') or ref_date,
                'source_ref': source_url,
                'as_of': ref_date,
                'warnings': [],
                'limitations': [
                    '공시된 약정 공사기간이며 실제 착공·사용승인 일정과 차이가 발생할 수 있습니다.',
                ],
            }))
    return max(candidates, key=lambda item: item[0])[1] if candidates else None


def initialize_project_finance(source, request):
    """Auto-connect eligible direct observations and supported benchmarks into the initial ReviewRequest."""
    project = source.get('project_review') or {}
    if project.get('identity_conflict'):
        return request

    from domain.finance.construction_benchmarks import (
        select_direct_contracts_from_project,
        select_direct_unit_rate_from_project,
    )
    from services.x1_consumer.finance_input import sync_construction_semantic_scope
    from .construction_benchmarks import BENCHMARK_VERSION, build_cost_adoption_request, recommend_for_session

    next_req = deepcopy(request)
    catalog_date = project.get('catalog_date') or '2026-11-05'

    # 1) Cost initialization (Priority: user-applied > direct total/rate > supported benchmark > unknown)
    has_existing_cost = (
        next_req.get('p33_construction_total') is not None
        or (next_req.get('scenario') or {}).get('construction_rate_krw_m2') is not None
    )
    direct_cost, direct_duration, _ = select_direct_contracts_from_project(project)
    recommendation = None

    if not has_existing_cost:
        if direct_cost is not None and direct_cost.get('total_construction_cost_krw'):
            total_krw = int(direct_cost['total_construction_cost_krw'])
            ev_status = direct_cost.get('evidence_status') or 'observed'
            vat_basis = direct_cost.get('vat_basis') or 'unknown'
            source_ref = direct_cost.get('source_ref') or ''
            as_of = direct_cost.get('as_of') or catalog_date
            note_payload = {
                'classification': direct_cost.get('classification') or 'direct_contract_evidence',
                'pricing_mode': direct_cost.get('pricing_mode'),
                'evidence_status': ev_status,
                'vat_basis': vat_basis,
                'document_id': direct_cost.get('document_id'),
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
        else:
            unit_rate = select_direct_unit_rate_from_project(project)
            if unit_rate is not None:
                source_ref = unit_rate['source_url']
                as_of = unit_rate.get('reference_date') or catalog_date
                vat_basis = unit_rate.get('vat_basis') if unit_rate.get('vat_basis') in ('included', 'excluded', 'not_applicable') else 'unknown'
                note_payload = {
                    'classification': 'direct_unit_rate_evidence',
                    'original_value': unit_rate['original_value'],
                    'original_unit': unit_rate['original_unit'],
                    'converted_rate_krw_m2': unit_rate['converted_rate_krw_m2'],
                    'conversion_factor': '0.3025',
                    'label': unit_rate.get('label'),
                    'document_id': unit_rate.get('document_id'),
                    'vat_basis': vat_basis,
                    'confirmation': 'auto_initial',
                }
                next_req.pop('p33_construction_total', None)
                next_req['scenario']['construction_rate_krw_m2'] = unit_rate['converted_rate_krw_m2']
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
                    next_req = build_cost_adoption_request(
                        next_req,
                        recommendation,
                        percentile='p50',
                        preserve_construction_basis=True,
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
    if not has_existing_duration:
        dur_source = direct_duration or _extract_direct_duration_observation(project)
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
    if (isinstance(published_schedule, dict)
            and existing_payments is None
            and existing_receipts is None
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


def adopt_regional_assumptions(source, request, selection):
    """Apply explicit scenario choices from the inspected snapshot, without trusting client values."""
    options = source['project_review'].get('regional_evidence', {}).get('assumptions', {})
    if selection != ['total_units'] or 'total_units' not in options or request['plan']['total_units'] is not None:
        raise SessionError('invalid_regional_assumption_selection')
    option = options['total_units']
    request['plan']['total_units'] = option['value']
    request['plan']['evidence_status'] = 'assumed'
    request['plan']['evidence_ids'].append(option['evidence_id'])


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
