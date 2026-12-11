"""Minimal integrated review: compose existing producer results, never adopt a candidate."""
import json

from services.data_adapter.service import digest
from services.x1_consumer.api import decimal_json
from services.x1_consumer.fixed_stress import metrics
from services.x1_consumer.comparison import _basis, _comparable_basis
from services.x1_consumer.sessions import SessionError

from .comparables import collect
from .diagnose import diagnose
from .economics import pf_reference, delta_rows
from .evidence import evidence
from .preliminary import preliminary_workflow


METRICS = {
    'revenue': ('일반분양 수입', 'KRW'),
    'cost_before_finance': ('금융비 전 지원 공사비', 'KRW'),
    'finance_cost': ('금융비용', 'KRW'),
    'scoped_margin_before_finance': ('금융비 전 부분 차액', 'KRW'),
    'scoped_margin_after_finance': ('금융비 후 부분 차액', 'KRW'),
    'construction_cost_coverage_ratio': ('직접공사비 충당률', 'ratio'),
    'construction_and_financing_cost_coverage_ratio': ('공사비·금융비 충당률', 'ratio'),
    'pre_financing_max_cash_shortfall': ('금융비 전 최대 부족액', 'KRW'),
    'maximum_cash_deficit': ('최대 자금부족액', 'KRW'),
}


def unavailable(reason, **extra):
    return dict(status='unavailable', reason=reason, **extra)


def attempt(fn):
    try:
        return fn()
    except SessionError as error:
        if error.code in ('risk_baseline_changed', 'session_not_found', 'ax_project_binding_mismatch'):
            raise
        return unavailable(error.code)
    except Exception:
        # A producer failure does not erase independent report sections.
        return unavailable('producer_failed')


def current_finance(view):
    run = view.get('result') or {}
    if (view.get('calculation_state') != 'current'
            or (run.get('binding') or {}).get('input_hash') != digest(view['request'])):
        return unavailable('eligible_current_run_required')
    return finance_section(run, 'current_session')


def finance_section(run, scope):
    if not run or run.get('status') not in ('calculated', 'blocked_missing_inputs'):
        return unavailable('eligible_finance_result_required', scope=scope)
    values = metrics(run)
    gaps = run.get('unavailable_metrics') or {}
    rows = []
    for key, (label, unit) in METRICS.items():
        value = None if key in gaps else values.get(key)
        rows.append(dict(metric=key, label=label, unit=unit, value=value,
                         status='supported' if value is not None else 'unavailable',
                         reason=(gaps.get(key) or {}).get('reason') if key in gaps else
                                'metric_unavailable' if value is None else None,
                         missing_inputs=(gaps.get(key) or {}).get('missing_inputs', [])))
    usable = sum(row['value'] is not None for row in rows)
    return dict(status='supported' if usable == len(rows) else 'partial' if usable else 'unavailable',
                scope=scope, binding=run.get('binding'), rows=rows,
                missing_inputs=run.get('missing_inputs', []),
                unavailable_metrics=gaps, semantic_reason=run.get('semantic_reason'),
                limitations=run.get('limitations', []),
                periods=run.get('periods'), pre_financing_summary=run.get('pre_financing_summary'),
                finance_cost_scenarios=run.get('finance_cost_scenarios'))


def development_rows(plan, quantity, scope):
    """Flatten existing C1 values without recomputing or inferring unknowns."""
    q = quantity or {}
    values = q.get('values') or {}
    specs = (
        ('total_units', '총세대수', 'units'),
        ('general_sale_units', '일반분양 세대수', 'units'),
        ('member_units', '조합원·보류지 세대수', 'units'),
        ('rental_units', '임대 세대수', 'units'),
        ('legal_site_area_m2', '법정 대지면적', 'm2'),
        ('total_gfa_m2', '총연면적', 'm2'),
        ('far_counted_gfa_m2', '용적률 산입 연면적', 'm2'),
        ('mathematical_far_percent', '산술 용적률', 'percent'),
        ('bcr_percent', '건폐율', 'percent'),
        ('construction_basis_area_m2', '공사비 산정 면적', 'm2'),
    )
    return [dict(field=key, label=label, value=values.get(key), unit=unit, scope=scope,
                 status='available' if values.get(key) is not None else 'unavailable',
                 reason=(q.get('issues') or {}).get(key) if values.get(key) is not None else
                        (q.get('issues') or {}).get(key, 'quantity_unavailable'),
                 evidence_status=q.get('evidence_status', plan.get('evidence_status')),
                 evidence_ids=q.get('evidence_ids', plan.get('evidence_ids')),
                 source_version=q.get('source_version', plan.get('source_version')),
                 reference_date=q.get('reference_date', plan.get('reference_date')),
                 plan_id=q.get('plan_id', plan.get('plan_id')),
                 input_snapshot_hash=q.get('input_snapshot_hash'))
            for key, label, unit in specs]


def contract_rows(comparisons):
    rows = []
    for purpose, fields in (
        ('construction_cost', (('total_construction_cost_krw', '공사비 총액', 'KRW'),
                               ('unit_rate_p50_krw_m2', '대표 공사비 단가', 'KRW/m2'))),
        ('construction_duration', (('base_months_p50', '대표 공사기간', 'month'),)),
    ):
        item = (comparisons.get(purpose) or {}).get('evidence') or {}
        classification = item.get('classification', 'unavailable')
        eligible = classification in ('direct_contract_evidence', 'supported_benchmark', 'reference_only')
        for key, label, unit in fields:
            value = item.get(key) if eligible else None
            rows.append(dict(purpose=purpose, field=key, label=label, value=value, unit=unit,
                             status=classification if value is not None else 'unavailable',
                             scope='reference_not_adopted', source_ref=item.get('source_ref'),
                             edition=item.get('edition') or item.get('benchmark_version'),
                             reference_date=item.get('as_of'), sample_n=item.get('sample_n'),
                             area_basis=item.get('area_basis'), vat_basis=item.get('vat_basis'),
                             duration_semantics=item.get('duration_semantics'),
                             requires_user_confirmation=item.get('requires_user_confirmation'),
                             limitations=item.get('limitations', [])))
    return rows


def candidate_development(candidate):
    # Only candidate development inputs and provenance cross this boundary.
    # Economic metrics (including outcomes) are exclusively candidate_economics.
    request = candidate.get('candidate_request') or {}
    if not request:
        return dict(status=candidate.get('status', 'unavailable'), reason=candidate.get('reason'),
                    missing_inputs=candidate.get('missing_inputs', []))
    quantity = candidate.get('quantity')
    return dict(status='available' if quantity else 'partial', scope='unadopted_preliminary_candidate',
                binding=candidate.get('binding'), plan=request.get('plan'), quantity=quantity,
                schedule=request.get('project_schedule'), construction_duration=candidate.get('construction_duration'),
                assumptions=candidate.get('assumptions', {}), evidence=candidate.get('evidence'),
                legal=candidate.get('legal'), legal_constraint_application=candidate.get('legal_constraint_application', []),
                missing_inputs=candidate.get('missing_inputs', []),
                limitations=candidate.get('limitations', []),
                economics_section='candidate_economics')


def next_checks(discovery, candidate, risk):
    rows = [dict(item, producer='#412', scope='current_session')
            for item in risk.get('research_priorities', [])]
    # A fresh different edition is retained only as a reference, never merged.
    found = discovery.get('reference_only') or discovery
    scope = 'different_snapshot_reference' if 'reference_only' in discovery else 'current_session'
    for field in found.get('missing_fields', []):
        rows.append(dict(producer='#408', scope=scope, field=field, state='unconfirmed',
                         reason='evidence_missing', binding=found.get('binding')))
    for field in found.get('unsupported_fields', []):
        rows.append(dict(producer='#408', scope=scope, field=field, state='unsupported',
                         reason='evidence_field_unsupported', binding=found.get('binding')))
    for conflict in found.get('conflicts', []):
        rows.append(dict(producer='#408', scope=scope, field=conflict.get('field'),
                         state=conflict.get('status'), reason=conflict.get('reason'),
                         evidence=conflict, binding=found.get('binding')))
    for field in candidate.get('missing_inputs', []):
        rows.append(dict(producer='#410', scope='unadopted_preliminary_candidate', field=field,
                         state='unconfirmed', reason='candidate_input_missing',
                         binding=candidate.get('binding')))
    return rows


def report(snapshot):
    """Fixed section order and explicit chart/table datasets, no model-generated facts."""
    sections = snapshot['sections']
    profile = sections['profile']
    comparison = sections['comparisons']
    evidence_section = sections['evidence']
    disclosures = evidence_section.get('disclosures') or {}
    market = comparison.get('market') or {}
    observed = market.get('observations') or {}
    analysis = observed.get('analysis') or {}
    supply = (market.get('reviewed_supply') or {}).get('prototypes') or []
    development = sections['development']
    candidate = development['candidate']
    quantities = development_rows(development['current_plan'], development.get('current_quantity'),
                                  'current_session')
    if candidate.get('plan'):
        quantities.extend(development_rows(candidate['plan'], candidate.get('quantity'),
                                           'unadopted_preliminary_candidate'))
    tables = [
        dict(id='project_profile', title='사업 규모 및 현황', rows=profile['rows']),
        dict(id='market_transactions', title='지역 실거래 표본 (조회 페이지)',
             rows=analysis.get('observations') or [], sample=analysis.get('summary'),
             state=analysis.get('state'), period=analysis.get('period'),
             sources=observed.get('sources'), filters=observed.get('filters')),
        dict(id='market_supply', title='검토된 최초 공급 사례', rows=[
            dict(source=item.get('source'), public_sale_units=item.get('public_sale_units'),
                 **model) for item in supply for model in item.get('models', [])]),
        dict(id='contract_disclosures', title='미확인 도급공시 참고 후보',
             rows=disclosures.get('items', []),
             state=disclosures.get('state', evidence_section.get('status')), scope='unverified_reference_only'),
        dict(id='contract_benchmark', title='도급·공사기간 비교 근거',
             rows=contract_rows(comparison)),
        dict(id='development_conditions', title='현재·미채택 후보 개발조건', rows=quantities,
             candidate_status=candidate['status'], candidate_reason=candidate.get('reason'),
             candidate_binding=candidate.get('binding')),
        dict(id='current_economics', title='현재 검토조건의 지원 경제지표',
             rows=sections['economics'].get('rows', []),
             binding=sections['economics'].get('binding')),
        dict(id='candidate_economics', title='미채택 개략 후보의 지원 경제지표',
             rows=sections['candidate_economics'].get('rows', []),
             notice_price_reference=sections['candidate_economics'].get('notice_price_reference'),
             binding=sections['candidate_economics'].get('binding'),
             comparison=sections['candidate_economics'].get('comparison_to_current', []),
             comparison_reason=sections['candidate_economics'].get('comparison_reason')),
        dict(id='risk_sensitivity', title='현재 조건 민감도 검토',
             rows=sections['risk'].get('sensitivity_results', [])),
        dict(id='risk_reverse', title='현재 조건 역산 검토',
             rows=sections['risk'].get('reverse_results', [])),
        dict(id='pf_rates', title='PF 참고 금리 관측',
             rows=sections['pf'].get('observations', [])),
        dict(id='next_checks', title='추가 확인 및 재검토',
             rows=sections['next_checks']),
        dict(id='review_limitations', title='자료 및 기능의 한계', rows=sections['limitations']),
    ]
    charts = []
    # Page-level points are not a full transaction distribution.
    points = [dict(x=row['exclusive_m2'], y=row['price_krw'], observation_id=row['id'])
              for row in analysis.get('observations', [])
              if row.get('exclusive_m2') is not None and row.get('price_krw') is not None
              and row.get('id') is not None]
    if points:
        charts.append(dict(id='transaction_page', kind='scatter', x_unit='m2', y_unit='KRW',
                           points=points, scope='returned_page_only',
                           sample_version=analysis.get('sample_version'),
                           sources=observed.get('sources'), period=analysis.get('period')))
    periods = sections['economics'].get('periods') or []
    cash_points = [dict(x=row['month'], y=row['cash_deficit']) for row in periods
                   if row.get('month') is not None and row.get('cash_deficit') is not None]
    if cash_points:
        charts.append(dict(id='current_cash_deficit', kind='line', x_unit='month', y_unit='KRW',
                           points=cash_points, scope='current_session_only',
                           binding=sections['economics'].get('binding')))
    return dict(title='통합 수주 사전검토서 (Minimal)', tables=tables, charts=charts,
                sections=[
                    dict(id='profile', table_ids=['project_profile'], title='사업 규모 및 현황', source_sections=['profile', 'evidence']),
                    dict(id='market', table_ids=['market_transactions','market_supply'], title='분양시장', source_sections=['comparisons']),
                    dict(id='contracts', table_ids=['contract_disclosures','contract_benchmark'], title='유사사업 및 도급조건', source_sections=['comparisons', 'evidence']),
                    dict(id='development', table_ids=['development_conditions'], title='개발계획 및 Legal', source_sections=['development', 'legal']),
                    dict(id='financing', table_ids=['pf_rates'], title='Macro 및 PF', source_sections=['macro', 'pf']),
                    dict(id='economics', table_ids=['current_economics','candidate_economics'], title='지원 경제조건', source_sections=['economics', 'candidate_economics']),
                    dict(id='risk', table_ids=['risk_sensitivity','risk_reverse'], title='자금부담 및 Risk', source_sections=['risk']),
                    dict(id='summary', table_ids=['next_checks','review_limitations'], title='종합 및 후속 확인', source_sections=['next_checks', 'limitations'])])


def review(reverse, context, envelope, operation_id, intent):
    if set(intent) != {'path'}:
        raise SessionError('ax_invalid_review_input')
    view = envelope['view']
    request = view['request']
    plan = request['plan']
    source = view.get('source') or {}
    project = source.get('project_review') or {}
    catalog_id = project.get('catalog_id')
    binding = dict(session_id=envelope['session_id'], event_version=envelope['event_version'],
                   revision=view.get('revision'), source_snapshot=view.get('snapshot_id'),
                   source_version=source.get('source_version'), site_id=plan.get('site_id'),
                   catalog_id=catalog_id, reference_date=plan.get('reference_date'),
                   input_hash=digest(request))
    identity_conflict = bool(project.get('identity_conflict'))
    profile = dict(status='partial' if project else 'unavailable', project=project,
                   identity_status='conflicting' if identity_conflict else 'review_required',
                   rows=[dict(field=field, value=plan.get(field), scope='current_session_plan',
                              evidence_status=plan.get('evidence_status'),
                              status='available' if plan.get(field) is not None else 'unavailable')
                         for field in ('total_units', 'allocations', 'areas', 'reference_date')])
    for field, value in ((project.get('basic_information') or {}).get('fields') or {}).items():
        profile['rows'].append(dict(field=field, value=value, scope='project_review_basic_information',
                                    status='reference_only' if identity_conflict else
                                           'available' if value is not None else 'unavailable'))
    comparisons, failures = {}, []
    if not identity_conflict:
        for purposes in ({'construction_cost', 'construction_duration', 'development_scale'}, {'market'}):
            result = attempt(lambda: collect(view, purposes, standard=True))
            if result.get('status') == 'unavailable':
                failures.append(dict(purposes=sorted(purposes), reason=result['reason']))
            else:
                comparisons.update(result)
    else:
        failures.append(dict(reason='project_identity_conflict'))
    discovery = unavailable('catalog_id_missing')
    if catalog_id and not identity_conflict:
        discovery = attempt(lambda: evidence(reverse, None, envelope, operation_id,
                            dict(path='evidence', catalog_id=catalog_id, required_fields=[
                                'development_plan', 'construction_contract', 'supply_announcements', 'housing_models'])))
        if (discovery.get('binding') or {}).get('retrieved_snapshot') not in (None, binding['source_snapshot']):
            discovery.pop('operation_id', None)
            discovery = dict(status='unavailable', reason='session_source_snapshot_changed',
                             reference_only=discovery)
    if identity_conflict:
        discovery = unavailable('project_identity_conflict')
    economics = attempt(lambda: current_finance(view))
    # A separate preliminary preview is useful only if a core total is absent.
    present = {row['metric'] for row in economics.get('rows', []) if row['value'] is not None}
    candidate = (unavailable('project_identity_conflict') if identity_conflict else
                 dict(status='not_requested', reason='current_core_totals_available'))
    if not identity_conflict and not {'revenue', 'cost_before_finance'} <= present:
        candidate = attempt(lambda: preliminary_workflow(
            reverse, None, envelope, operation_id,
            dict(path='preliminary', purposes=['construction_cost', 'construction_duration',
                                               'development_scale', 'market', 'public_sale_revenue']),
            shared_comparisons=comparisons))
    candidate_finance = (dict(status='not_requested', reason=candidate['reason'])
                         if candidate['status'] == 'not_requested' else
                         attempt(lambda: finance_section(candidate.get('finance'), 'unadopted_preliminary_candidate')))
    # Notice maxima are a distinct hypothetical valuation, never a supported
    # report revenue basis. Keep only independent cost rows in that case.
    if (candidate.get('assumptions') or {}).get('sale_prices', {}).get('basis') == 'comparable_notice_max_advertised_price':
        for row in candidate_finance.get('rows', []):
            if row['metric'] != 'cost_before_finance':
                row.update(value=None, status='unavailable', reason='notice_maximum_price_reference_only')
        candidate_finance.update(periods=None, pre_financing_summary=None, finance_cost_scenarios=None,
                                 status='partial' if any(row['value'] is not None for row in
                                                         candidate_finance.get('rows', [])) else 'unavailable')
        # Mirror the row-level exclusions in the canonical gap contract.
        gaps = dict(candidate_finance.get('unavailable_metrics') or {})
        for row in candidate_finance.get('rows', []):
            if row['reason'] == 'notice_maximum_price_reference_only':
                gaps[row['metric']] = dict(reason=row['reason'], missing_inputs=row['missing_inputs'])
        candidate_finance['unavailable_metrics'] = gaps
    if candidate.get('notice_price_ceiling_revenue_krw') is not None:
        candidate_finance['notice_price_reference'] = dict(
            value=candidate['notice_price_ceiling_revenue_krw'], unit='KRW',
            status='reference_only', basis='comparable_notice_maximum_price_hypothesis',
            limitation='Not approved or verified general sale revenue.')
    pf = unavailable('project_identity_conflict') if identity_conflict else attempt(lambda: pf_reference(catalog_id))
    # The preliminary producer already ran Finance. Consume only its existing eligible
    # result; do not rerun its unadopted candidate or conflate it with the current run.
    candidate_finance['comparison_to_current'] = []
    candidate_request = candidate.get('candidate_request') or {}
    compatible = False
    if (candidate_request and candidate_finance.get('binding') and economics.get('binding')
            and candidate_request.get('plan', {}).get('site_id') == plan['site_id']
            and (candidate_request.get('p33_construction_total') is None) ==
                (request.get('p33_construction_total') is None)
            and candidate_request.get('finance', {}).get('cost_assumption', {'mode':'monthly'}).get('mode') ==
                request['finance'].get('cost_assumption', {'mode':'monthly'}).get('mode')
            and candidate_finance['binding'].get('input_hash') == digest(candidate_request)):
        try:
            compatible = _comparable_basis(_basis(dict(request=candidate_request))) == _comparable_basis(_basis(view))
        except (ValueError, TypeError, KeyError):
            compatible = False
    if compatible:
        before = {row['metric']: row['value'] for row in economics.get('rows', [])}
        after = {row['metric']: row['value'] for row in candidate_finance.get('rows', [])}
        candidate_finance['comparison_to_current'] = delta_rows(
            before, after, economics.get('unavailable_metrics'), candidate_finance.get('unavailable_metrics'))
    elif candidate_request:
        candidate_finance['comparison_reason'] = 'candidate_comparison_basis_unconfirmed'
    risk = attempt(lambda: diagnose(reverse, None, envelope, operation_id, dict(path='diagnose'),
                                   shared_comparisons=(comparisons, failures), shared_pf=pf, allow_approval=False))
    # Producer operation IDs are transport metadata, not part of the review content.
    for item in (discovery, candidate, risk):
        item.pop('operation_id', None)
    # The default report never promotes a diagnosis preview into an approval action.
    for item in risk.get('reverse_results', []) + risk.get('sensitivity_results', []):
        item.pop('approval', None)
    legal = dict(status='partial' if project.get('regulatory_evaluations') or candidate.get('legal') else 'unavailable',
                 observations=project.get('regulatory_evaluations'), applicability='needs_expert',
                 advisory=candidate.get('legal'),
                 constraint_application=candidate.get('legal_constraint_application', []),
                 reason=None if candidate.get('legal') else 'preliminary_candidate_not_requested_or_unavailable')
    limits = [
        dict(section='macro', reason='macro_producer_not_connected'),
        dict(section='economics', reason='standard_bilateral_comparison_not_implemented'),
        dict(section='market', reason='standard_area_comparison_presentation_pending'),
        dict(section='contracts', reason='standard_contract_history_presentation_pending'),
        *([dict(section='legal', reason=legal['reason'])] if legal['reason'] else []),
        dict(section='risk', reason='conditional_schedule_rate_previews_require_eligible_inputs'),
        dict(section='snapshot', reason='live_result_only_not_archived'),
    ] + failures
    for name, item in (('evidence', discovery), ('economics', economics),
                       ('development_candidate', candidate), ('risk', risk), ('pf', pf)):
        if item.get('status') in ('unavailable', 'blocked'):
            limits.append(dict(section=name, reason=item.get('reason') or item['status']))
    sections = dict(profile=profile, evidence=discovery, comparisons=comparisons,
                    development=dict(current_plan=plan, current_quantity=view.get('quantity_result'),
                                     candidate=candidate_development(candidate)),
                    legal=legal, macro=unavailable('macro_producer_not_connected'), pf=pf,
                    economics=economics, candidate_economics=candidate_finance,
                    risk=risk, next_checks=next_checks(discovery, candidate, risk), limitations=limits)
    snapshot = dict(schema_version='ax-review-minimal-1', binding=binding, sections=sections,
                    scope='live_read_only_review', archived=False)
    # Use a content hash, not a new persistence service or a claimed historical record.
    # Existing producer output may contain Decimal. Hash the exact API wire form.
    snapshot = json.loads(json.dumps(snapshot, ensure_ascii=False, allow_nan=False,
                                     default=decimal_json))
    snapshot['snapshot_hash'] = digest(snapshot)
    # A nonempty producer envelope or a reference date alone is not usable data.
    comparable_values = any((item.get('evidence') or item).get('classification') in
                            ('direct_contract_evidence', 'supported_benchmark', 'reference_only')
                            for item in comparisons.values())
    market = comparisons.get('market') or {}
    market_analysis = (market.get('observations') or {}).get('analysis') or {}
    market_values = bool(market_analysis.get('observations') or
                         (market.get('reviewed_supply') or {}).get('prototypes') or
                         (market.get('area_comparison') or {}).get('rows') or
                         ((comparisons.get('construction_cost') or {}).get('contract_history') or {}).get('histories'))
    profile_values = any(row['value'] not in (None, '', [], {}) for row in profile['rows']
                         if row['field'] not in ('reference_date', 'allocations', 'areas'))
    has_values = bool(profile_values or comparable_values or market_values or
                      any(row['value'] is not None for item in (economics, candidate_finance)
                          for row in item.get('rows', [])) or pf.get('observations'))
    return dict(path='review', status='partial' if has_values else 'blocked', status_scope='minimal_report',
                operation_id=operation_id, snapshot=snapshot, report=report(snapshot))
