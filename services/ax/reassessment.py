"""E8-A — Read-only registered project reassessment over preserved Management records."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import re

from domain.finance.dev1_model import MODEL
from domain.quantity.c1_engine import ContractError as C1ContractError, calculate as c1_calculate
from services.management.service import ManagementError
from services.x1_consumer import session as x1_session
from services.x1_consumer.finance_input import semantic_reason
from services.x1_consumer.fixed_stress import metrics as finance_metrics
from services.x1_consumer.sessions import SessionError

PROJECT_ID_RE = re.compile(r'^[a-f0-9]{32}$')
ALLOWED_FIELDS = {
    'path', 'project_id', 'baseline_version', 'compare_against',
    'recalculate', 'reassessment_objective',
}

STATIC_IMPACT_MAP = {
    'construction_cost': dict(workflows=('finance', 'risk', 'review_report'), triggers_calculation=True),
    'sale_prices': dict(workflows=('finance', 'risk', 'review_report'), triggers_calculation=True),
    'development_quantities': dict(workflows=('c1_quantity', 'finance', 'legal_review', 'review_report'), triggers_calculation=True),
    'schedule': dict(workflows=('finance', 'cash_flow', 'review_report'), triggers_calculation=True),
    'financing_assumptions': dict(workflows=('finance', 'cash_flow', 'review_report'), triggers_calculation=True),
    'source_edition': dict(workflows=('binding_revalidation', 'evidence_review'), triggers_calculation=False),
    'metadata': dict(workflows=('presentation',), triggers_calculation=False),
}

FINANCE_INDICATOR_KEYS = (
    'revenue', 'cost_before_finance', 'finance_cost',
    'scoped_margin_before_finance', 'scoped_margin_after_finance',
    'construction_cost_coverage_ratio', 'construction_and_financing_cost_coverage_ratio',
    'pre_financing_max_cash_shortfall', 'maximum_cash_deficit',
    'first_shortfall_month', 'maximum_cash_deficit_month',
)


def _dec(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        d = Decimal(str(value))
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def _numeric_delta(prev_val, curr_val):
    p, c = _dec(prev_val), _dec(curr_val)
    if p is None or c is None:
        return None, None
    diff = c - p
    rel = str(((diff / abs(p)) * Decimal('100')).quantize(Decimal('0.01'))) if p != 0 else None
    return str(diff), rel


def _classify_change(field, domain, prev_val, curr_val, *, edition=False, metadata=False):
    if prev_val is None and curr_val is None:
        return dict(field=field, domain=domain, change_state='NOT_COMPARABLE',
                    previous=None, current=None, absolute_change=None, relative_change_pct=None,
                    reason='both_values_missing')
    if prev_val is None:
        return dict(field=field, domain=domain, change_state='NEWLY_AVAILABLE',
                    previous=None, current=curr_val, absolute_change=None, relative_change_pct=None)
    if curr_val is None:
        return dict(field=field, domain=domain, change_state='NO_LONGER_AVAILABLE',
                    previous=prev_val, current=None, absolute_change=None, relative_change_pct=None)
    p_dec, c_dec = _dec(prev_val), _dec(curr_val)
    if (p_dec == c_dec) if (p_dec is not None and c_dec is not None) else (prev_val == curr_val):
        return dict(field=field, domain=domain, change_state='UNCHANGED',
                    previous=prev_val, current=curr_val,
                    absolute_change='0' if p_dec is not None else None,
                    relative_change_pct='0.00' if p_dec is not None and p_dec != 0 else None)
    if edition:
        return dict(field=field, domain=domain, change_state='EDITION_CHANGED',
                    previous=prev_val, current=curr_val, absolute_change=None, relative_change_pct=None)
    if metadata:
        return dict(field=field, domain=domain, change_state='METADATA_CHANGED',
                    previous=prev_val, current=curr_val, absolute_change=None, relative_change_pct=None)
    abs_diff, rel_pct = _numeric_delta(prev_val, curr_val)
    return dict(field=field, domain=domain, change_state='VALUE_CHANGED',
                previous=prev_val, current=curr_val,
                absolute_change=abs_diff, relative_change_pct=rel_pct)


def _applied_inputs(finance_input):
    """Read applied calculation input groups directly without lossy summary proxies."""
    if not isinstance(finance_input, dict):
        return {}
    scenario = finance_input.get('scenario') or {}
    plan = finance_input.get('plan') or {}
    loan = (finance_input.get('finance') or {}).get('loan') or {}
    return dict(
        construction_rate_krw_m2=scenario.get('construction_rate_krw_m2'),
        construction_total_krw=(finance_input.get('p33_construction_total') or {}).get('total_krw')
            if isinstance(finance_input.get('p33_construction_total'), dict) else None,
        price_rows=scenario.get('price_rows'),
        units=plan.get('units'),
        areas=plan.get('areas'),
        products=plan.get('products'),
        project_schedule=finance_input.get('project_schedule'),
        annual_rate_bps=loan.get('annual_rate_bps'),
        source_version=plan.get('source_version'),
        plan_id=plan.get('plan_id'),
        scenario_id=scenario.get('scenario_id'),
    )


def validate_reassessment_intent(intent):
    if not isinstance(intent, dict) or set(intent) - ALLOWED_FIELDS:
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
    return dict(project_id=project_id.strip(), baseline_version=baseline_version,
                compare_against=compare_against, recalculate=recalculate,
                reassessment_objective=objective)


def _check_session_project_compatibility(project, active_envelope):
    """C4: require positive matching site identity under registration['site']['id']."""
    if active_envelope is None:
        return False, 'active_session_not_provided'
    reg_site = (project.get('registration') or {}).get('site') or {}
    reg_site_id = reg_site.get('id') if isinstance(reg_site, dict) else None
    view = active_envelope.get('view') or {}
    source = view.get('source') or {}
    records = source.get('records') or []
    curr_site_id = records[0].get('site_id') if records and isinstance(records[0], dict) else None
    if not reg_site_id or not curr_site_id:
        return False, 'project_identity_unverified'
    if reg_site_id != curr_site_id:
        return False, 'project_site_binding_mismatch'
    return True, None


def _finance_results_comparable(left, right):
    """C9: verify comparable accounting basis between preserved and current Finance results."""
    if not isinstance(left, dict) or not isinstance(right, dict):
        return False, 'comparable_finance_calculations_required'
    if left.get('status') not in ('calculated', 'blocked_missing_inputs') or right.get('status') not in ('calculated', 'blocked_missing_inputs'):
        return False, 'comparable_finance_calculations_required'
    lb, rb = left.get('binding') or {}, right.get('binding') or {}
    for key in ('site_id', 'model_version', 'contract_version'):
        if not lb.get(key) or lb.get(key) != rb.get(key):
            return False, 'finance_comparison_basis_mismatch'
    if left.get('currency') != right.get('currency') or left.get('period_unit') != right.get('period_unit'):
        return False, 'finance_comparison_basis_mismatch'
    if (left.get('economics') or {}).get('profit_basis') != (right.get('economics') or {}).get('profit_basis'):
        return False, 'finance_comparison_basis_mismatch'
    lp = [row.get('month') for row in (left.get('periods') or [])]
    rp = [row.get('month') for row in (right.get('periods') or [])]
    if lp and rp and lp != rp:
        return False, 'finance_comparison_horizon_mismatch'
    return True, None


def _detached_preview(current_fin_input, *, run_c1):
    """C2: invoke existing x1_session.binding/calculate and c1_engine.calculate directly."""
    request = deepcopy(current_fin_input)
    c1_preview = None
    if run_c1:
        try:
            c1_preview = c1_calculate(deepcopy(request.get('plan') or {}))
        except (C1ContractError, ValueError, TypeError) as error:
            c1_preview = dict(status='unavailable', reason=str(error) or type(error).__name__)
    reason = semantic_reason(request)
    if reason:
        fin_preview = dict(status='blocked', reason=reason)
    else:
        try:
            token = x1_session.binding(request)
            fin_preview = x1_session.calculate(request, token)
        except (ValueError, TypeError, KeyError) as error:
            fin_preview = dict(status='unavailable', reason=type(error).__name__)
    return dict(detached_read_only=True, model_version=MODEL,
                c1_preview=c1_preview, finance_preview=fin_preview)


def reassess_project(management_service, intent, *, operation_id=None, active_envelope=None):
    """Execute read-only E8-A reassessment for a registered Management project."""
    if management_service is None:
        return dict(path='reassess', operation_id=operation_id, status='blocked',
                    reason='management_storage_unconfigured', read_only=True,
                    limitations=['사업관리 저장소가 구성되지 않아 등록 사업 재검토를 수행할 수 없습니다.'])

    validated = validate_reassessment_intent(intent)
    project_id = validated['project_id']
    baseline_version = validated['baseline_version']

    try:
        project = management_service.get(project_id)
        baseline_record = management_service.baseline(project_id, baseline_version)
    except ManagementError as error:
        return dict(path='reassess', operation_id=operation_id, status='blocked', reason=error.code,
                    read_only=True, project_binding=dict(project_id=project_id, baseline_version=baseline_version),
                    limitations=[f'등록 사업 또는 기준선 조회 실패({error.code}).'])

    # C3: consume actual Management registration_decision() contract: {status, snapshot, reason}.
    try:
        reg_decision_resp = management_service.registration_decision(project_id)
        decision_status = reg_decision_resp.get('status', 'unsupported')
        decision_snapshot = reg_decision_resp.get('snapshot')
        decision_reason = reg_decision_resp.get('reason')
    except ManagementError as error:
        decision_status, decision_snapshot, decision_reason = 'fetch_failed', None, error.code

    # C3: consume actual Management baseline_calculations() contract: {baseline, calculations: [newest..oldest]}.
    try:
        base_calcs_resp = management_service.baseline_calculations(project_id, baseline_version)
        historical_calcs = base_calcs_resp.get('calculations') or []
        historical_calcs_status = 'available'
    except ManagementError:
        historical_calcs, historical_calcs_status = [], 'fetch_failed'

    try:
        mgmt_fin_comp = management_service.financial_comparison(project_id)
    except ManagementError:
        mgmt_fin_comp = None

    baseline_fin_input = (baseline_record.get('snapshot') or {}).get('finance_input')
    # Prefer registration-time result ONLY for baseline v1 when captured; never for revised baselines.
    baseline_calc_result = None
    if baseline_version == 1 and decision_status == 'captured' and isinstance(decision_snapshot, dict):
        baseline_calc_result = decision_snapshot.get('result')
        if baseline_fin_input is None:
            baseline_fin_input = (baseline_calc_result or {}).get('input_snapshot')
    if baseline_calc_result is None and historical_calcs:
        baseline_calc_result = historical_calcs[0].get('result')

    compare_against = validated['compare_against']
    if compare_against is None:
        if active_envelope is not None and _check_session_project_compatibility(project, active_envelope)[0]:
            compare_against = 'current_session'
        else:
            compare_against = 'forecast'

    reg_source_snap = ((project.get('registration') or {}).get('source_snapshot') or {}).get('snapshot_id')
    current_fin_input = current_calc_result = None
    current_source_snap = reg_source_snap

    if compare_against == 'current_session':
        ok, mismatch_reason = _check_session_project_compatibility(project, active_envelope)
        if not ok:
            return dict(path='reassess', operation_id=operation_id, status='blocked',
                        reason=mismatch_reason, read_only=True,
                        project_binding=dict(project_id=project_id, baseline_version=baseline_version,
                                             compare_against=compare_against),
                        limitations=['활성 세션과 등록 사업의 동일 사업지 결속을 확인할 수 없어 재검토를 차단했습니다.'])
        view = active_envelope['view']
        current_fin_input = view.get('request')
        current_calc_result = view.get('result') if view.get('calculation_state') == 'current' else None
        current_source_snap = (view.get('source') or {}).get('snapshot_id')
    elif compare_against == 'latest_baseline':
        latest_base = management_service.baseline(project_id, project.get('baseline_version', 1))
        current_fin_input = (latest_base.get('snapshot') or {}).get('finance_input')
    else:
        current_fin_input = (project.get('forecast') or {}).get('finance_input')

    prev_in, curr_in = _applied_inputs(baseline_fin_input), _applied_inputs(current_fin_input)
    field_specs = (
        ('construction_rate_krw_m2', 'construction_cost', False, False),
        ('construction_total_krw', 'construction_cost', False, False),
        ('price_rows', 'sale_prices', False, False),
        ('units', 'development_quantities', False, False),
        ('areas', 'development_quantities', False, False),
        ('products', 'development_quantities', False, False),
        ('project_schedule', 'schedule', False, False),
        ('annual_rate_bps', 'financing_assumptions', False, False),
        ('source_version', 'source_edition', True, False),
        ('plan_id', 'metadata', False, True),
        ('scenario_id', 'metadata', False, True),
    )
    field_changes = [
        _classify_change('source_snapshot', 'source_edition', reg_source_snap, current_source_snap, edition=True),
        *(_classify_change(f, d, prev_in.get(f), curr_in.get(f), edition=ed, metadata=md)
          for f, d, ed, md in field_specs),
    ]
    if historical_calcs_status == 'fetch_failed':
        field_changes.append(dict(field='historical_baseline_calculations', domain='metadata',
                                  change_state='FETCH_FAILED', previous=None, current=None,
                                  absolute_change=None, relative_change_pct=None))

    changed_domains, affected_workflows, calc_input_changed = [], [], False
    for row in field_changes:
        if row['change_state'] in ('VALUE_CHANGED', 'NEWLY_AVAILABLE', 'NO_LONGER_AVAILABLE', 'EDITION_CHANGED'):
            dom = row['domain']
            if dom not in changed_domains:
                changed_domains.append(dom)
            spec = STATIC_IMPACT_MAP.get(dom) or {}
            if spec.get('triggers_calculation'):
                calc_input_changed = True
            for wf in spec.get('workflows', ()):
                if wf not in affected_workflows:
                    affected_workflows.append(wf)

    preview_calc = None
    recalc_triggered = False
    recalc_reason = 'no_applied_calculation_input_changes'
    explicit_calc = validated['reassessment_objective'] in ('full', 'finance', 'quantities')
    if validated['recalculate'] and current_fin_input is not None and (
            calc_input_changed or (explicit_calc and current_calc_result is None)):
        recalc_triggered = True
        recalc_reason = ('applied_calculation_inputs_changed' if calc_input_changed
                         else 'explicit_reassessment_objective_missing_current_result')
        preview_calc = _detached_preview(
            current_fin_input,
            run_c1=('development_quantities' in changed_domains or validated['reassessment_objective'] == 'quantities'),
        )
        if current_calc_result is None and (preview_calc['finance_preview'] or {}).get('status') in ('calculated', 'blocked_missing_inputs'):
            current_calc_result = preview_calc['finance_preview']

    comparable, comp_reason = _finance_results_comparable(baseline_calc_result, current_calc_result)
    if comparable:
        prev_ind, curr_ind = finance_metrics(baseline_calc_result), finance_metrics(current_calc_result)
        indicator_comparisons = [
            _classify_change(k, 'finance_indicator', prev_ind.get(k), curr_ind.get(k))
            for k in FINANCE_INDICATOR_KEYS
        ]
    else:
        indicator_comparisons = [
            dict(field=k, domain='finance_indicator', change_state='NOT_COMPARABLE',
                 previous=None, current=None, absolute_change=None, relative_change_pct=None,
                 reason=comp_reason)
            for k in FINANCE_INDICATOR_KEYS
        ]

    reasons = []
    if calc_input_changed:
        reasons.append(f"적용 계산 입력 변경({', '.join(d for d in changed_domains if STATIC_IMPACT_MAP.get(d, {}).get('triggers_calculation'))}).")
    if 'source_edition' in changed_domains:
        reasons.append('원천 판본 변경으로 결속 및 근거 재확인이 필요합니다.')
    if project.get('baseline_version', 1) > baseline_version:
        reasons.append(f"등록 기준선(v{baseline_version}) 이후 개정 기준선(v{project['baseline_version']})이 존재합니다.")
    if not reasons:
        reasons.append('보존 기준선 대비 적용 계산 입력 변경이 감지되지 않았습니다.')

    limitations = [
        '읽기 전용(또는 분리된 preview) 재검토이며 등록 기준선·예측안·의사결정·리스크·사용자 입력을 변경하지 않습니다.',
        '보존되지 않은 과거 근거를 현행 자료로 역구성하지 않습니다.',
        'E8-B(과거 AX 보고서·시장·법령·모집단 장기 이력 보존 및 전수 변화 추적)는 범위 외로 유보됩니다.',
    ]
    if decision_status != 'captured':
        limitations.append(f'등록 의사결정 기록 상태({decision_status}: {decision_reason})로 기준선·과거 계산만으로 비교했습니다.')

    if baseline_fin_input is None and baseline_calc_result is None:
        status, reason = 'blocked', 'historical_baseline_evidence_unavailable'
    elif decision_status != 'captured' or not comparable or historical_calcs_status == 'fetch_failed':
        status, reason = 'partial', comp_reason if not comparable else 'partial_historical_evidence'
    else:
        status, reason = 'supported', None

    return dict(
        path='reassess', operation_id=operation_id, status=status, reason=reason, read_only=True,
        project_binding=dict(
            project_id=project_id, baseline_version=baseline_version,
            baseline_kind='registration_baseline' if baseline_version == 1 else 'revised_baseline',
            latest_baseline_version=project.get('baseline_version'),
            forecast_version=project.get('forecast_version'),
            compare_against=compare_against,
        ),
        registration_decision=dict(status=decision_status, reason=decision_reason, snapshot=decision_snapshot),
        field_changes=field_changes,
        indicator_comparisons=indicator_comparisons,
        impact_analysis=dict(
            changed_domains=changed_domains, affected_workflows=affected_workflows,
            recalculation_triggered=recalc_triggered, recalculation_reason=recalc_reason,
            preview_calculation=preview_calc,
        ),
        reassessment_reasons=reasons,
        management_financial_comparison=mgmt_fin_comp,
        limitations=limitations,
    )
