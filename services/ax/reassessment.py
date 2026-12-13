"""E8-A — Read-only registered project reassessment over preserved Management records."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import re

from domain.finance.dev1_model import MODEL, calculate as dev1_calculate
from domain.quantity.c1_engine import calculate as c1_calculate
from services.management.service import ManagementError
from services.x1_consumer.fixed_stress import metrics as finance_metrics
from services.x1_consumer.sessions import SessionError

PROJECT_ID_RE = re.compile(r'^[a-f0-9]{32}$')

CHANGE_STATES = frozenset({
    'UNCHANGED',
    'VALUE_CHANGED',
    'EDITION_CHANGED',
    'METADATA_CHANGED',
    'NEWLY_AVAILABLE',
    'NO_LONGER_AVAILABLE',
    'CONFLICT',
    'FETCH_FAILED',
    'NOT_COMPARABLE',
})

STATIC_IMPACT_MAP = {
    'construction_cost': dict(
        affected_workflows=('finance', 'risk', 'review_report'),
        affected_indicators=(
            'cost_before_finance', 'scoped_margin_before_finance', 'scoped_margin_after_finance',
            'construction_cost_coverage_ratio', 'construction_and_financing_cost_coverage_ratio',
            'pre_financing_max_cash_shortfall', 'maximum_cash_deficit',
        ),
        triggers_calculation=True,
    ),
    'sale_prices': dict(
        affected_workflows=('finance', 'risk', 'review_report'),
        affected_indicators=(
            'revenue', 'scoped_margin_before_finance', 'scoped_margin_after_finance',
            'construction_cost_coverage_ratio', 'construction_and_financing_cost_coverage_ratio',
            'pre_financing_max_cash_shortfall', 'maximum_cash_deficit',
        ),
        triggers_calculation=True,
    ),
    'development_quantities': dict(
        affected_workflows=('c1_quantity', 'finance', 'legal_review', 'review_report'),
        affected_indicators=(
            'total_units', 'general_sale_units', 'total_gfa_m2', 'far_counted_gfa_m2',
            'revenue', 'cost_before_finance', 'scoped_margin_after_finance',
        ),
        triggers_calculation=True,
    ),
    'schedule': dict(
        affected_workflows=('finance', 'cash_flow', 'review_report'),
        affected_indicators=(
            'finance_cost', 'scoped_margin_after_finance', 'pre_financing_max_cash_shortfall',
            'maximum_cash_deficit', 'first_shortfall_month', 'maximum_cash_deficit_month',
        ),
        triggers_calculation=True,
    ),
    'financing_assumptions': dict(
        affected_workflows=('finance', 'cash_flow', 'review_report'),
        affected_indicators=(
            'finance_cost', 'scoped_margin_after_finance',
            'construction_and_financing_cost_coverage_ratio', 'maximum_cash_deficit',
        ),
        triggers_calculation=True,
    ),
    'market_evidence': dict(
        affected_workflows=('evidence_review', 'review_report'),
        affected_indicators=('market_reference',),
        triggers_calculation=False,
    ),
    'legal_evidence': dict(
        affected_workflows=('evidence_review', 'legal_review', 'review_report'),
        affected_indicators=('legal_constraints',),
        triggers_calculation=False,
    ),
    'source_edition': dict(
        affected_workflows=('binding_revalidation', 'evidence_review'),
        affected_indicators=(),
        triggers_calculation=False,
    ),
    'metadata': dict(
        affected_workflows=('presentation',),
        affected_indicators=(),
        triggers_calculation=False,
    ),
}

REASSESS_ALLOWED_FIELDS = {
    'path', 'project_id', 'baseline_version', 'compare_against',
    'recalculate', 'reassessment_objective',
}


def _dec(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        d = Decimal(str(value))
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _numeric_delta(prev_val, curr_val):
    p = _dec(prev_val)
    c = _dec(curr_val)
    if p is None or c is None:
        return None, None
    abs_diff = c - p
    rel_pct = None
    if p != 0:
        rel_pct = str(((abs_diff / abs(p)) * Decimal('100')).quantize(Decimal('0.01')))
    return str(abs_diff), rel_pct


def _classify_field(field, domain, prev_val, curr_val, *, unit=None, edition_field=False, metadata_only=False):
    if prev_val is None and curr_val is None:
        return dict(
            field=field, domain=domain, change_state='NOT_COMPARABLE',
            previous=None, current=None, absolute_change=None, relative_change_pct=None,
            unit=unit, reason='both_values_missing',
        )
    if prev_val is None and curr_val is not None:
        return dict(
            field=field, domain=domain, change_state='NEWLY_AVAILABLE',
            previous=None, current=curr_val, absolute_change=None, relative_change_pct=None,
            unit=unit, reason=None,
        )
    if prev_val is not None and curr_val is None:
        return dict(
            field=field, domain=domain, change_state='NO_LONGER_AVAILABLE',
            previous=prev_val, current=None, absolute_change=None, relative_change_pct=None,
            unit=unit, reason=None,
        )
    p_dec, c_dec = _dec(prev_val), _dec(curr_val)
    same = (p_dec == c_dec) if (p_dec is not None and c_dec is not None) else (prev_val == curr_val)
    if same:
        return dict(
            field=field, domain=domain, change_state='UNCHANGED',
            previous=prev_val, current=curr_val,
            absolute_change='0' if p_dec is not None else None,
            relative_change_pct='0.00' if p_dec is not None and p_dec != 0 else None,
            unit=unit, reason=None,
        )
    if edition_field:
        return dict(
            field=field, domain=domain, change_state='EDITION_CHANGED',
            previous=prev_val, current=curr_val, absolute_change=None, relative_change_pct=None,
            unit=unit, reason=None,
        )
    if metadata_only:
        return dict(
            field=field, domain=domain, change_state='METADATA_CHANGED',
            previous=prev_val, current=curr_val, absolute_change=None, relative_change_pct=None,
            unit=unit, reason=None,
        )
    abs_diff, rel_pct = _numeric_delta(prev_val, curr_val)
    return dict(
        field=field, domain=domain, change_state='VALUE_CHANGED',
        previous=prev_val, current=curr_val,
        absolute_change=abs_diff, relative_change_pct=rel_pct,
        unit=unit, reason=None,
    )


def _extract_finance_inputs(finance_input):
    if not isinstance(finance_input, dict):
        return {}
    scenario = finance_input.get('scenario') or {}
    plan = finance_input.get('plan') or {}
    units = plan.get('units') or {}
    areas = plan.get('areas') or {}
    schedule = finance_input.get('project_schedule') or {}
    finance = finance_input.get('finance') or {}
    loan = finance.get('loan') or {}
    price_rows = scenario.get('price_rows') or []

    weighted_prices = []
    for row in price_rows:
        price = _dec(row.get('price_krw'))
        if price is not None:
            weighted_prices.append(price)
    avg_sale_price = (
        str((sum(weighted_prices) / Decimal(len(weighted_prices))).quantize(Decimal('1')))
        if weighted_prices else None
    )

    return dict(
        construction_rate_krw_m2=scenario.get('construction_rate_krw_m2'),
        construction_total_krw=(finance_input.get('p33_construction_total') or {}).get('total_krw')
            if isinstance(finance_input.get('p33_construction_total'), dict) else None,
        average_sale_price_krw=avg_sale_price,
        price_row_count=len(price_rows) if price_rows else None,
        total_units=units.get('total'),
        general_sale_units=units.get('general_sale'),
        member_units=units.get('member_including_reserved'),
        rental_units=units.get('rental'),
        assumed_total_gfa_m2=areas.get('assumed_total_gfa_m2'),
        assumed_far_gfa_m2=areas.get('assumed_far_gfa_m2'),
        assumed_far_percent=areas.get('assumed_far_percent'),
        assumed_bcr_percent=areas.get('assumed_bcr_percent'),
        construction_months=schedule.get('construction_months') or schedule.get('duration_months'),
        sale_start_month=schedule.get('sale_start_month'),
        annual_rate_bps=(loan.get('annual_rate_bps') or {}).get('value')
            if isinstance(loan.get('annual_rate_bps'), dict) else loan.get('annual_rate_bps'),
        source_version=plan.get('source_version'),
        plan_id=plan.get('plan_id'),
        scenario_id=scenario.get('scenario_id'),
    )


def _extract_calc_indicators(calc_result):
    if not isinstance(calc_result, dict) or calc_result.get('status') not in ('calculated', 'blocked_missing_inputs'):
        return {}
    try:
        vals = finance_metrics(calc_result)
    except Exception:
        vals = {}
    return {
        k: vals.get(k) for k in (
            'revenue', 'cost_before_finance', 'finance_cost',
            'scoped_margin_before_finance', 'scoped_margin_after_finance',
            'construction_cost_coverage_ratio', 'construction_and_financing_cost_coverage_ratio',
            'pre_financing_max_cash_shortfall', 'maximum_cash_deficit',
            'first_shortfall_month', 'maximum_cash_deficit_month',
        )
    }


def validate_reassessment_intent(intent):
    if not isinstance(intent, dict):
        raise SessionError('ax_invalid_reassessment_input', 422)
    if set(intent) - REASSESS_ALLOWED_FIELDS:
        raise SessionError('ax_invalid_reassessment_input', 422)
    project_id = intent.get('project_id')
    if not isinstance(project_id, str) or not PROJECT_ID_RE.fullmatch(project_id.strip()):
        raise SessionError('ax_reassessment_project_id_required', 422)
    baseline_version = intent.get('baseline_version', 1)
    if type(baseline_version) is not int or baseline_version < 1:
        raise SessionError('ax_invalid_reassessment_input', 422)
    compare_against = intent.get('compare_against')
    if compare_against is not None and compare_against not in ('current_session', 'forecast', 'latest_baseline'):
        raise SessionError('ax_invalid_reassessment_input', 422)
    recalculate = intent.get('recalculate', True)
    if type(recalculate) is not bool:
        raise SessionError('ax_invalid_reassessment_input', 422)
    objective = intent.get('reassessment_objective')
    if objective is not None and objective not in ('full', 'finance', 'quantities', 'evidence_only'):
        raise SessionError('ax_invalid_reassessment_input', 422)
    return dict(
        project_id=project_id.strip(),
        baseline_version=baseline_version,
        compare_against=compare_against,
        recalculate=recalculate,
        reassessment_objective=objective,
    )


def _check_session_project_compatibility(project, active_envelope):
    if active_envelope is None:
        return False, 'active_session_not_provided'
    reg = project.get('registration') or {}
    reg_source = reg.get('source_snapshot') or {}
    view = active_envelope.get('view') or {}
    source = view.get('source') or {}
    records = source.get('records') or []
    site = records[0] if records else {}
    reg_site_id = reg.get('site_id') or reg_source.get('site_id')
    if reg_site_id and site.get('site_id') and reg_site_id != site.get('site_id'):
        return False, 'project_site_binding_mismatch'
    reg_catalog_id = (reg.get('project_review') or {}).get('catalog_id')
    curr_catalog_id = (source.get('project_review') or {}).get('catalog_id')
    if reg_catalog_id and curr_catalog_id and reg_catalog_id != curr_catalog_id:
        return False, 'project_catalog_binding_mismatch'
    return True, None


def reassess_project(management_service, intent, *, operation_id=None, active_envelope=None):
    """Execute read-only E8-A reassessment for a registered Management project.

    Never mutates registered baselines, forecasts, decisions, risks, or inputs.
    """
    if management_service is None:
        return dict(
            path='reassess',
            operation_id=operation_id,
            status='blocked',
            reason='management_storage_unconfigured',
            read_only=True,
            limitations=['사업관리 저장소가 구성되지 않아 등록 사업 재검토를 수행할 수 없습니다.'],
        )

    validated = validate_reassessment_intent(intent)
    project_id = validated['project_id']
    baseline_version = validated['baseline_version']

    try:
        project = management_service.get(project_id)
        baseline_record = management_service.baseline(project_id, baseline_version)
    except ManagementError as error:
        return dict(
            path='reassess',
            operation_id=operation_id,
            status='blocked',
            reason=error.code,
            read_only=True,
            project_binding=dict(project_id=project_id, baseline_version=baseline_version),
            limitations=[f"등록 사업 또는 기준선 조회 실패({error.code})."],
        )

    # Registration decision is optional: if not captured, continue with baseline + calculations.
    registration_decision = None
    registration_decision_status = 'available'
    try:
        registration_decision = management_service.registration_decision(project_id)
    except ManagementError as error:
        registration_decision_status = 'unavailable' if error.status == 404 else 'fetch_failed'

    historical_calcs = []
    historical_calcs_status = 'available'
    try:
        historical_calcs = management_service.baseline_calculations(project_id, baseline_version)
    except ManagementError:
        historical_calcs_status = 'fetch_failed'

    mgmt_fin_comp = None
    try:
        mgmt_fin_comp = management_service.financial_comparison(project_id)
    except ManagementError:
        mgmt_fin_comp = None

    history_entries = []
    try:
        history_entries = management_service.history(project_id)
    except ManagementError:
        history_entries = []

    baseline_snapshot = baseline_record.get('snapshot') or {}
    baseline_fin_input = baseline_snapshot.get('finance_input')
    if baseline_fin_input is None and isinstance(registration_decision, dict):
        baseline_fin_input = (registration_decision.get('result') or {}).get('input_snapshot')

    # Determine comparison target (explicitly preserving registration baseline vs forecast/session).
    compare_against = validated['compare_against']
    if compare_against is None:
        if active_envelope is not None:
            compatible, _ = _check_session_project_compatibility(project, active_envelope)
            compare_against = 'current_session' if compatible else 'forecast'
        else:
            compare_against = 'forecast'

    current_fin_input = None
    current_calc_result = None
    current_source_snapshot = None
    if compare_against == 'current_session':
        compatible, mismatch_reason = _check_session_project_compatibility(project, active_envelope)
        if not compatible:
            return dict(
                path='reassess',
                operation_id=operation_id,
                status='blocked',
                reason=mismatch_reason or 'project_binding_mismatch',
                read_only=True,
                project_binding=dict(project_id=project_id, baseline_version=baseline_version,
                                     compare_against=compare_against),
                limitations=['현재 활성 세션이 등록 사업과 동일 사업지로 결속되지 않아 재검토를 차단했습니다.'],
            )
        view = active_envelope['view']
        current_fin_input = view.get('request')
        current_calc_result = view.get('result') if view.get('calculation_state') == 'current' else None
        current_source_snapshot = (view.get('source') or {}).get('snapshot_id')
    elif compare_against == 'latest_baseline':
        latest_ver = project.get('baseline_version', 1)
        latest_base = management_service.baseline(project_id, latest_ver)
        current_fin_input = (latest_base.get('snapshot') or {}).get('finance_input')
        current_source_snapshot = (project.get('registration') or {}).get('source_snapshot', {}).get('snapshot_id')
    else:
        # forecast
        forecast_snap = project.get('forecast') or {}
        current_fin_input = forecast_snap.get('finance_input')
        current_source_snapshot = (project.get('registration') or {}).get('source_snapshot', {}).get('snapshot_id')

    # Historical baseline calculation result (never reconstructed from current data)
    baseline_calc_result = None
    if isinstance(historical_calcs, list) and historical_calcs:
        latest_hist = historical_calcs[-1]
        baseline_calc_result = latest_hist.get('result') if isinstance(latest_hist, dict) else None
    elif isinstance(registration_decision, dict) and isinstance(registration_decision.get('result'), dict):
        baseline_calc_result = registration_decision['result']

    # Field-by-field diff with explicit 9-state classification
    prev_inputs = _extract_finance_inputs(baseline_fin_input)
    curr_inputs = _extract_finance_inputs(current_fin_input)
    reg_source_snapshot = (project.get('registration') or {}).get('source_snapshot', {}).get('snapshot_id')

    field_specs = (
        ('construction_rate_krw_m2', 'construction_cost', 'KRW/m2', False, False),
        ('construction_total_krw', 'construction_cost', 'KRW', False, False),
        ('average_sale_price_krw', 'sale_prices', 'KRW/dwelling', False, False),
        ('price_row_count', 'sale_prices', 'rows', False, False),
        ('total_units', 'development_quantities', 'units', False, False),
        ('general_sale_units', 'development_quantities', 'units', False, False),
        ('member_units', 'development_quantities', 'units', False, False),
        ('rental_units', 'development_quantities', 'units', False, False),
        ('assumed_total_gfa_m2', 'development_quantities', 'm2', False, False),
        ('assumed_far_gfa_m2', 'development_quantities', 'm2', False, False),
        ('assumed_far_percent', 'development_quantities', 'percent', False, False),
        ('assumed_bcr_percent', 'development_quantities', 'percent', False, False),
        ('construction_months', 'schedule', 'month', False, False),
        ('sale_start_month', 'schedule', 'month', False, False),
        ('annual_rate_bps', 'financing_assumptions', 'bps', False, False),
        ('source_version', 'source_edition', None, True, False),
        ('plan_id', 'metadata', None, False, True),
        ('scenario_id', 'metadata', None, False, True),
    )

    field_changes = [
        _classify_field(
            'source_snapshot', 'source_edition', reg_source_snapshot, current_source_snapshot,
            edition_field=True,
        ),
    ]
    for field_name, domain, unit, is_edition, is_meta in field_specs:
        field_changes.append(_classify_field(
            field_name, domain, prev_inputs.get(field_name), curr_inputs.get(field_name),
            unit=unit, edition_field=is_edition, metadata_only=is_meta,
        ))

    if historical_calcs_status == 'fetch_failed':
        field_changes.append(dict(
            field='historical_baseline_calculations', domain='metadata',
            change_state='FETCH_FAILED', previous=None, current=None,
            absolute_change=None, relative_change_pct=None, unit=None,
            reason='baseline_calculations_fetch_failed',
        ))

    # Impact analysis via static impact map
    changed_domains = []
    calc_input_changed = False
    for row in field_changes:
        if row['change_state'] in ('VALUE_CHANGED', 'NEWLY_AVAILABLE', 'NO_LONGER_AVAILABLE', 'EDITION_CHANGED', 'CONFLICT'):
            domain = row['domain']
            if domain not in changed_domains:
                changed_domains.append(domain)
            if STATIC_IMPACT_MAP.get(domain, {}).get('triggers_calculation'):
                calc_input_changed = True

    affected_workflows = []
    affected_indicators = []
    for domain in changed_domains:
        spec = STATIC_IMPACT_MAP.get(domain) or {}
        for wf in spec.get('affected_workflows', ()):
            if wf not in affected_workflows:
                affected_workflows.append(wf)
        for ind in spec.get('affected_indicators', ()):
            if ind not in affected_indicators:
                affected_indicators.append(ind)

    # Selective detached read-only recalculation:
    # NEVER rerun solely for metadata/informational changes when applied calculation inputs are unchanged.
    preview_calculation = None
    recalculation_triggered = False
    recalculation_reason = 'no_applied_calculation_input_changes'
    explicit_calc_objective = validated['reassessment_objective'] in ('full', 'finance', 'quantities')

    if validated['recalculate'] and current_fin_input is not None and (
            calc_input_changed or (explicit_calc_objective and current_calc_result is None)):
        recalculation_triggered = True
        recalculation_reason = (
            'applied_calculation_inputs_changed' if calc_input_changed
            else 'explicit_reassessment_objective_missing_current_result'
        )
        preview_c1 = None
        if 'development_quantities' in changed_domains or validated['reassessment_objective'] == 'quantities':
            try:
                plan_copy = deepcopy(current_fin_input.get('plan') or {})
                preview_c1 = c1_calculate(plan_copy)
            except Exception as error:
                preview_c1 = dict(status='unavailable', reason=type(error).__name__)
        preview_fin = None
        try:
            preview_fin = dev1_calculate(deepcopy(current_fin_input))
            if current_calc_result is None:
                current_calc_result = preview_fin
        except Exception as error:
            preview_fin = dict(status='unavailable', reason=type(error).__name__)
        preview_calculation = dict(
            detached_read_only=True,
            model_version=MODEL,
            c1_preview=preview_c1,
            finance_preview=preview_fin,
        )

    # Compare preserved baseline calculation indicators vs current eligible calculation indicators
    prev_ind = _extract_calc_indicators(baseline_calc_result)
    curr_ind = _extract_calc_indicators(current_calc_result)
    indicator_comparisons = []
    for key in (
        'revenue', 'cost_before_finance', 'finance_cost',
        'scoped_margin_before_finance', 'scoped_margin_after_finance',
        'construction_cost_coverage_ratio', 'construction_and_financing_cost_coverage_ratio',
        'pre_financing_max_cash_shortfall', 'maximum_cash_deficit',
        'first_shortfall_month', 'maximum_cash_deficit_month',
    ):
        indicator_comparisons.append(_classify_field(
            key, 'finance_indicator', prev_ind.get(key), curr_ind.get(key),
        ))

    # Reassessment reasons
    reassessment_reasons = []
    if calc_input_changed:
        reassessment_reasons.append(
            f"적용 계산 입력 변경 감지({', '.join(d for d in changed_domains if STATIC_IMPACT_MAP.get(d, {}).get('triggers_calculation'))})."
        )
    if 'source_edition' in changed_domains:
        reassessment_reasons.append('원천 판본(edition/snapshot)이 변경되어 기존 결속 및 근거 재확인이 필요합니다.')
    if project.get('baseline_version', 1) > baseline_version:
        reassessment_reasons.append(
            f"등록 기준선(v{baseline_version}) 이후 개정 기준선(v{project['baseline_version']})이 존재합니다."
        )
    if project.get('forecast_version', 1) > 1:
        reassessment_reasons.append(f"예측안(forecast)이 v{project['forecast_version']}로 갱신되어 있습니다.")
    if not reassessment_reasons:
        reassessment_reasons.append('보존된 등록 기준선 대비 적용 계산 입력의 변경이 감지되지 않았습니다.')

    limitations = [
        '읽기 전용(또는 분리된 preview) 재검토이며, 등록 기준선·예측안·의사결정·리스크·사용자 입력을 변경하지 않습니다.',
        '보존되지 않은 과거 근거를 현행 자료로 역구성하지 않습니다.',
        'E8-B 범위(과거 AX 보고서·시장 근거·법률 검색 결과·비교 모집단의 장기 이력 보존 및 전수 변화 추적)는 현재 범위 외로 유보됩니다.',
    ]
    if registration_decision_status != 'available':
        limitations.append('등록 시점 판단 기록(registration_decision)이 보존되어 있지 않아 기준선 및 과거 계산 기록만으로 비교했습니다.')
    if baseline_fin_input is None:
        limitations.append('선택한 기준선에 보존된 재무 입력(finance_input)이 없어 일부 입력 비교가 불가합니다.')
    if baseline_calc_result is None:
        limitations.append('선택한 기준선에 보존된 과거 계산 결과가 없어 전후 지표 변화 비교가 제한됩니다.')

    if baseline_fin_input is None and baseline_calc_result is None:
        status = 'blocked'
        reason = 'historical_baseline_evidence_unavailable'
    elif registration_decision_status != 'available' or baseline_calc_result is None or current_calc_result is None:
        status = 'partial'
        reason = 'partial_historical_or_current_evidence'
    else:
        status = 'supported'
        reason = None

    return dict(
        path='reassess',
        operation_id=operation_id,
        status=status,
        reason=reason,
        read_only=True,
        project_binding=dict(
            project_id=project_id,
            baseline_version=baseline_version,
            baseline_kind='registration_baseline' if baseline_version == 1 else 'revised_baseline',
            latest_baseline_version=project.get('baseline_version'),
            forecast_version=project.get('forecast_version'),
            compare_against=compare_against,
            change_history_count=len(history_entries),
        ),
        registration_decision=dict(
            status=registration_decision_status,
            decision=registration_decision,
        ),
        field_changes=field_changes,
        indicator_comparisons=indicator_comparisons,
        impact_analysis=dict(
            changed_domains=changed_domains,
            affected_workflows=affected_workflows,
            affected_indicators=affected_indicators,
            recalculation_triggered=recalculation_triggered,
            recalculation_reason=recalculation_reason,
            preview_calculation=preview_calculation,
        ),
        reassessment_reasons=reassessment_reasons,
        management_financial_comparison=mgmt_fin_comp,
        limitations=limitations,
    )
