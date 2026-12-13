"""E8-A — Read-only registered project reassessment over preserved Management records."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import re

from domain.finance.dev1_model import MODEL, is_legacy_pre_simplification_result
from domain.quantity.c1_engine import ContractError as C1ContractError, calculate as c1_calculate
from services.management.service import ManagementError, json_value
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.pf_adoption import validate_calculation_bound
from services.x1_consumer import session as x1_session
from services.x1_consumer.comparison import _basis, _comparable_basis
from services.x1_consumer.finance_input import reason as semantic_reason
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
    """Extract actual C1 and DEV1 calculation-driving inputs vs informational metadata (R1, R2)."""
    if not isinstance(finance_input, dict):
        return {}
    scenario = finance_input.get('scenario') or {}
    plan = finance_input.get('plan') or {}
    allocations = plan.get('allocations') or {}
    base_ev = (finance_input.get('budget') or {}).get('base_evidence') or {}
    finance = finance_input.get('finance') or {}
    loan = finance.get('loan') or {}
    loan_meta = {
        k: loan[k] for k in ('facility_id', 'borrower_id', 'purpose', 'terms_note', 'annual_rate_bps')
        if loan.get(k) is not None
    }
    return dict(
        construction_rate_krw_m2=scenario.get('construction_rate_krw_m2'),
        construction_total_krw=(finance_input.get('p33_construction_total') or {}).get('value')
            if isinstance(finance_input.get('p33_construction_total'), dict) else None,
        construction_vat_basis=(base_ev.get('construction') or {}).get('vat_basis'),
        price_rows=scenario.get('price_rows'),
        general_sale_vat_basis=(base_ev.get('general_sale') or {}).get('vat_basis'),
        total_units=plan.get('total_units'),
        general_sale_units=allocations.get('general_sale'),
        member_units=allocations.get('member_including_reserved'),
        rental_units=allocations.get('rental'),
        areas=plan.get('areas'),
        products=plan.get('products'),
        construction_basis=plan.get('construction_basis'),
        construction_basis_area_m2=plan.get('construction_basis_area_m2'),
        periods=scenario.get('periods'),
        receipt_weights=scenario.get('receipt_weights'),
        payment_weights=scenario.get('payment_weights'),
        project_schedule=finance_input.get('project_schedule'),
        finance_cost_assumption=finance.get('cost_assumption'),
        finance_schedule=finance.get('schedule'),
        loan_interest_mode=loan.get('interest_mode'),
        opening_cash=finance.get('opening_cash'),
        opening_balance_date=finance.get('opening_balance_date'),
        semantic_scope=finance_input.get('semantic_scope'),
        source_version=plan.get('source_version'),
        loan_metadata=loan_meta or None,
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
    records = ((active_envelope.get('view') or {}).get('source') or {}).get('records') or []
    curr_site_id = records[0].get('site_id') if records and isinstance(records[0], dict) else None
    if not reg_site_id or not curr_site_id:
        return False, 'project_identity_unverified'
    if reg_site_id != curr_site_id:
        return False, 'project_site_binding_mismatch'
    return True, None


def _evidence_valid(request, decision_snapshot):
    if not isinstance(request, dict):
        return False
    captured = decision_snapshot if isinstance(decision_snapshot, dict) else {}
    try:
        validate_calculation_bound({
            'revision': 0,
            'request': request,
            'claim_boundary': {
                'verified_site_identity': captured.get('verified_site_identity'),
                'reviewed_project_binding': captured.get('reviewed_project_binding'),
            },
        })
        return True
    except (SessionError, InventoryUnavailable):
        return False


def _select_eligible_baseline_calc(calculations, expected_input, *, project_id, baseline_version, decision_snapshot):
    """R3: select newest eligible stored calculation bound to the exact baseline version and input."""
    if not isinstance(expected_input, dict):
        return None
    serialized = json_value(expected_input)
    for calc in calculations or ():
        if not isinstance(calc, dict):
            continue
        binding = calc.get('binding') or {}
        result = calc.get('result') or {}
        if (binding.get('project_id') != project_id
                or binding.get('baseline_version') != baseline_version
                or binding.get('model_version') != MODEL):
            continue
        if result.get('status') != 'calculated' or result.get('binding') != binding.get('x1_binding'):
            continue
        if is_legacy_pre_simplification_result(result, calc.get('input')):
            continue
        try:
            if json_value(calc.get('input')) != serialized:
                continue
        except ManagementError:
            continue
        if _evidence_valid(calc.get('input'), decision_snapshot):
            return result
    return None


def _select_forecast_calc(management_service, project_id, project, mgmt_fin_comp, expected_input):
    """R3: reuse Management's existing financial_comparison / calculation(historical=False) result."""
    if not isinstance(expected_input, dict):
        return None, 'finance_input_missing'
    serialized = json_value(expected_input)
    fin_cur = ((mgmt_fin_comp or {}).get('finance') or {}).get('current') or {}
    if fin_cur.get('status') == 'stale':
        return None, fin_cur.get('reason') or 'stale_forecast_calculation'
    calc_id = (fin_cur.get('binding') or {}).get('calculation_id')
    if fin_cur.get('status') == 'calculated' and calc_id:
        try:
            calc = management_service.calculation(project_id, calc_id, historical=False)
            if (json_value(calc.get('input')) == serialized
                    and (calc.get('result') or {}).get('binding') == (calc.get('binding') or {}).get('x1_binding')):
                return calc['result'], 'management_forecast_calculation'
        except ManagementError:
            pass
    for cid, meta in sorted((project.get('calculations') or {}).items()):
        if meta.get('status') != 'current' or (meta.get('binding') or {}).get('model_version') != MODEL:
            continue
        try:
            calc = management_service.calculation(project_id, cid, historical=False)
        except ManagementError:
            continue
        res = calc.get('result') or {}
        if (res.get('status') in ('calculated', 'blocked_missing_inputs')
                and res.get('binding') == (calc.get('binding') or {}).get('x1_binding')
                and json_value(calc.get('input')) == serialized):
            return res, 'management_forecast_calculation'
    return None, fin_cur.get('reason') or 'matching_finance_calculation_missing'


def _accounting_basis(request):
    """R4: normalize X1 accounting basis excluding project-only IDs and provenance timestamps."""
    try:
        basis = _comparable_basis(_basis({'request': request}))
    except (KeyError, TypeError, ValueError):
        return None
    qdef = dict(basis.get('quantity_definition') or {})
    qdef.pop('source_version', None)
    streams = {
        kind: {
            k: (v[0], v[1]) if isinstance(v, (tuple, list)) and len(v) >= 2 else v
            for k, v in (basis.get('stream_definitions') or {}).get(kind, {}).items()
        }
        for kind in ('revenues', 'costs')
    }
    return dict(
        currency=basis.get('currency'), periods=basis.get('periods'), model=basis.get('model'),
        contract=basis.get('contract'), scope_note=basis.get('scope_note'), coverage=basis.get('coverage'),
        quantity_definition=qdef, semantic_scope=basis.get('semantic_scope'),
        base_definitions=basis.get('base_definitions'), stream_definitions=streams,
        interest_mode=basis.get('interest_mode'),
    )


def _finance_results_comparable(left, right):
    """C9 & R4: verify comparable accounting basis between preserved and current Finance results."""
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
    l_snap, r_snap = left.get('input_snapshot'), right.get('input_snapshot')
    if not isinstance(l_snap, dict) or not isinstance(r_snap, dict):
        return False, 'compatibility_basis_missing'
    l_basis, r_basis = _accounting_basis(l_snap), _accounting_basis(r_snap)
    if l_basis is None or r_basis is None:
        return False, 'compatibility_basis_missing'
    if l_basis != r_basis:
        return False, 'finance_comparison_basis_mismatch'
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

    try:
        reg_decision_resp = management_service.registration_decision(project_id)
        decision_status = reg_decision_resp.get('status', 'unsupported')
        decision_snapshot = reg_decision_resp.get('snapshot')
        decision_reason = reg_decision_resp.get('reason')
    except ManagementError as error:
        decision_status, decision_snapshot, decision_reason = 'fetch_failed', None, error.code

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
    baseline_calc_result = None
    baseline_calc_source = 'unavailable'
    if baseline_version == 1 and decision_status == 'captured' and isinstance(decision_snapshot, dict):
        d_res = decision_snapshot.get('result') or {}
        if baseline_fin_input is None:
            baseline_fin_input = d_res.get('input_snapshot')
        if (isinstance(d_res, dict) and d_res.get('status') == 'calculated'
                and d_res.get('binding') == decision_snapshot.get('calculation_binding')
                and not is_legacy_pre_simplification_result(d_res, d_res.get('input_snapshot'))
                and _evidence_valid(d_res.get('input_snapshot'), decision_snapshot)):
            baseline_calc_result = d_res
            baseline_calc_source = 'registration_decision'
    if baseline_calc_result is None:
        eligible_hist = _select_eligible_baseline_calc(
            historical_calcs, baseline_fin_input,
            project_id=project_id, baseline_version=baseline_version, decision_snapshot=decision_snapshot,
        )
        if eligible_hist is not None:
            baseline_calc_result = eligible_hist
            baseline_calc_source = 'management_baseline_calculation'

    compare_against = validated['compare_against']
    if compare_against is None:
        if active_envelope is not None and _check_session_project_compatibility(project, active_envelope)[0]:
            compare_against = 'current_session'
        else:
            compare_against = 'forecast'

    reg_source_snap = ((project.get('registration') or {}).get('source_snapshot') or {}).get('snapshot_id')
    current_fin_input = current_calc_result = None
    current_calc_source = 'unavailable'
    current_source_snap = reg_source_snap
    current_input_fetch_failed = False
    latest_calcs_status = 'available'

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
        current_source_snap = (view.get('source') or {}).get('snapshot_id')
        if view.get('calculation_state') == 'current' and isinstance(view.get('result'), dict):
            current_calc_result = view['result']
            current_calc_source = 'current_session'
    elif compare_against == 'latest_baseline':
        latest_ver = project.get('baseline_version', 1)
        latest_calcs = []
        if latest_ver == baseline_version:
            current_fin_input = (baseline_record.get('snapshot') or {}).get('finance_input')
            latest_calcs = historical_calcs
            latest_calcs_status = historical_calcs_status
        else:
            try:
                latest_base = management_service.baseline(project_id, latest_ver)
            except ManagementError:
                current_input_fetch_failed = True
                latest_base = None
            if latest_base is not None:
                current_fin_input = (latest_base.get('snapshot') or {}).get('finance_input')
                try:
                    latest_calcs = management_service.baseline_calculations(project_id, latest_ver).get('calculations') or []
                except ManagementError:
                    latest_calcs_status = 'fetch_failed'
        reused = _select_eligible_baseline_calc(
            latest_calcs, current_fin_input,
            project_id=project_id, baseline_version=latest_ver, decision_snapshot=decision_snapshot,
        )
        if reused is not None:
            current_calc_result = reused
            current_calc_source = 'management_latest_baseline_calculation'
        elif not current_input_fetch_failed and latest_ver == 1 and baseline_calc_source == 'registration_decision':
            current_calc_result = baseline_calc_result
            current_calc_source = 'registration_decision'
    else:
        current_fin_input = (project.get('forecast') or {}).get('finance_input')
        reused, reused_src = _select_forecast_calc(
            management_service, project_id, project, mgmt_fin_comp, current_fin_input,
        )
        if reused is not None:
            current_calc_result = reused
            current_calc_source = reused_src

    prev_in, curr_in = _applied_inputs(baseline_fin_input), _applied_inputs(current_fin_input)
    field_specs = (
        ('construction_rate_krw_m2', 'construction_cost', False, False),
        ('construction_total_krw', 'construction_cost', False, False),
        ('construction_vat_basis', 'construction_cost', False, False),
        ('price_rows', 'sale_prices', False, False),
        ('general_sale_vat_basis', 'sale_prices', False, False),
        ('total_units', 'development_quantities', False, False),
        ('general_sale_units', 'development_quantities', False, False),
        ('member_units', 'development_quantities', False, False),
        ('rental_units', 'development_quantities', False, False),
        ('areas', 'development_quantities', False, False),
        ('products', 'development_quantities', False, False),
        ('construction_basis', 'development_quantities', False, False),
        ('construction_basis_area_m2', 'development_quantities', False, False),
        ('periods', 'schedule', False, False),
        ('receipt_weights', 'schedule', False, False),
        ('payment_weights', 'schedule', False, False),
        ('project_schedule', 'schedule', False, False),
        ('finance_cost_assumption', 'financing_assumptions', False, False),
        ('finance_schedule', 'financing_assumptions', False, False),
        ('loan_interest_mode', 'financing_assumptions', False, False),
        ('opening_cash', 'financing_assumptions', False, False),
        ('opening_balance_date', 'financing_assumptions', False, False),
        ('semantic_scope', 'financing_assumptions', False, False),
        ('source_version', 'source_edition', True, False),
        ('loan_metadata', 'metadata', False, True),
        ('plan_id', 'metadata', False, True),
        ('scenario_id', 'metadata', False, True),
    )
    if current_input_fetch_failed:
        field_changes = [
            _classify_change('source_snapshot', 'source_edition', reg_source_snap, current_source_snap, edition=True),
            *(dict(field=f, domain=d, change_state='FETCH_FAILED', previous=prev_in.get(f), current=None,
                   absolute_change=None, relative_change_pct=None, reason='comparison_baseline_fetch_failed')
              for f, d, _, _ in field_specs),
        ]
    else:
        field_changes = [
            _classify_change('source_snapshot', 'source_edition', reg_source_snap, current_source_snap, edition=True),
            *(_classify_change(f, d, prev_in.get(f), curr_in.get(f), edition=ed, metadata=md)
              for f, d, ed, md in field_specs),
        ]
    if historical_calcs_status == 'fetch_failed':
        field_changes.append(dict(field='historical_baseline_calculations', domain='metadata',
                                  change_state='FETCH_FAILED', previous=None, current=None,
                                  absolute_change=None, relative_change_pct=None))
    if latest_calcs_status == 'fetch_failed' and compare_against == 'latest_baseline' and project.get('baseline_version', 1) != baseline_version:
        field_changes.append(dict(field='latest_baseline_calculations', domain='metadata',
                                  change_state='FETCH_FAILED', previous=None, current=None,
                                  absolute_change=None, relative_change_pct=None,
                                  reason='baseline_calculations_fetch_failed'))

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
    recalc_reason = ('comparison_baseline_fetch_failed' if current_input_fetch_failed else
                     'reused_eligible_calculation' if current_calc_result is not None else
                     'no_applied_calculation_input_changes')
    explicit_calc = validated['reassessment_objective'] in ('full', 'finance', 'quantities')
    if (validated['recalculate'] and current_fin_input is not None
            and current_calc_result is None
            and (calc_input_changed or explicit_calc)):
        recalc_triggered = True
        recalc_reason = ('applied_calculation_inputs_changed' if calc_input_changed
                         else 'explicit_reassessment_objective_missing_current_result')
        preview_calc = _detached_preview(
            current_fin_input,
            run_c1=('development_quantities' in changed_domains or validated['reassessment_objective'] == 'quantities'),
        )
        if (preview_calc['finance_preview'] or {}).get('status') in ('calculated', 'blocked_missing_inputs'):
            current_calc_result = preview_calc['finance_preview']
            current_calc_source = 'detached_preview'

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
    if current_input_fetch_failed:
        reasons.append('비교 대상 기준선 조회에 실패하여 입력 변경 여부를 판별할 수 없습니다.')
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
    elif current_input_fetch_failed:
        status, reason = 'partial', 'comparison_baseline_fetch_failed'
    elif decision_status != 'captured' or not comparable or historical_calcs_status == 'fetch_failed' or latest_calcs_status == 'fetch_failed':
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
            baseline_calculation_source=baseline_calc_source,
            current_calculation_source=current_calc_source,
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
