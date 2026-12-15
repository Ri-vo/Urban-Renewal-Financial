"""C5: bounded, read-only economic reference cases for the Standard report."""
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from fractions import Fraction
import logging
from time import monotonic

from domain.finance.dev1_model import ContractError
from domain.finance import p33_underwriting as p33_engine
from services.data_adapter.service import digest
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui.pf_adoption import validate_calculation_bound
from services.x1_consumer.client import valid_view
from services.x1_consumer.fixed_stress import increase_construction
from services.x1_consumer.risk import validate_analysis_view
from services.x1_consumer.session import binding, calculate, _expected_payment_pattern_bps
from services.x1_consumer.p33 import analysis_inputs, exact, model_for, evaluate_candidate
from services.x1_consumer.sessions import SessionError

from .association import scenario_rows
from .expected_development import is_auto_contract_cost
from .economics import (COVERAGE, decimal, delta_rows, produce, scenario_result,
                        shift_month, with_timing, assumed, goal_checks)

POLICY = 'standard-economic-reference-1'
LOGGER = logging.getLogger(__name__)
COST_PERCENT = 10
FINANCE_PERCENT = 10
SCHEDULE_MONTHS = 1
PLAN_FIXED = ['development_scale', 'general_sale_units', 'housing_units', 'total_units']
BEFORE = 'scoped_margin_before_finance'
AFTER = 'scoped_margin_after_finance'
FINANCE_COVERAGE = 'construction_and_financing_cost_coverage_ratio'


@dataclass(frozen=True)
class ReviewBaseline:
    """Report-owned data. Consumers read the calculation view and never publish it."""
    view: dict | None
    provenance: dict
    analysis: dict | None

    @property
    def result(self):
        return self.view['result'] if self.view is not None else None

    @property
    def reference(self):
        return {key: self.provenance[key] for key in (
            'origin', 'session_binding', 'calculation_binding', 'calculation_sequence',
            'registered_session_result', 'report_approval_eligible', 'report_basis')
                if key in self.provenance}

    def check_binding(self, store, envelope):
        if self.provenance.get('report_basis') == 'expected_report':
            ref = self.provenance['session_binding']
            current = envelope['view']
            if (ref['session_id'] != envelope['session_id']
                    or ref['event_version'] != envelope['event_version']
                    or ref['source_snapshot'] != current['snapshot_id']
                    or ref['input_hash'] != digest(current['request'])):
                raise SessionError('risk_baseline_changed', 409)
        if self.provenance['origin'] == 'detached_report' and self.view is not None:
            try:
                validate_calculation_bound(self.view)
            except (SessionError, InventoryUnavailable):
                raise SessionError('risk_baseline_changed', 409) from None
        store.check_review_binding(envelope)


def review_baseline(store, envelope, report_binding):
    view = envelope['view']
    request = view['request']
    result = view.get('result') or {}
    origin, reason = 'not_executed', None
    project = (view.get('source') or {}).get('project_review') or {}
    if project.get('identity_conflict'):
        selected, reason = None, 'project_identity_conflict'
    elif (view['snapshot_id'] != view['source']['snapshot_id']
          or view['mapping']['snapshot_id'] != view['snapshot_id']
          or view['mapping']['plan_site_id'] != request['plan']['site_id']):
        selected, reason = None, 'invalid_run_binding'
    elif view['source_state'] not in ('ready', 'partial', 'missing_fields'):
        selected, reason = None, 'source_state_requires_explicit_refresh_or_fallback_selection'
    elif view['calculation_state'] == 'current' and valid_view(view) and result.get('status') in (
            'calculated', 'blocked_missing_inputs'):
        selected, origin = view, 'canonical'
    else:
        selected, reason = store.detached_review_calculation(envelope)
        if selected is not None:
            origin = 'detached_report'
            if (any(selected[key] != view[key] for key in ('request', 'revision', 'snapshot_id', 'mapping'))
                    or selected['request_sequence'] != view['request_sequence'] + 1
                    or not valid_view(selected)
                    or selected['result'].get('status') not in ('calculated', 'blocked_missing_inputs')):
                selected, reason = None, 'invalid_run_binding'
        elif reason == 'canonical_calculation_pending':
            origin = 'canonical_pending'
    analysis, analysis_reason = None, reason
    if selected is not None:
        try:
            validate_analysis_view(selected)
            analysis = analysis_inputs(selected)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
            analysis_reason = str(error) if isinstance(error, ValueError) else 'risk_baseline_not_calculable'
    selected_result = selected['result'] if selected is not None else {}
    provenance = dict(
        origin=origin, reason=reason, session_binding=report_binding,
        canonical_calculation_state=view['calculation_state'],
        registered_session_result=origin == 'canonical',
        report_approval_eligible=False, session_updated=False,
        calculation_sequence=selected['request_sequence'] if selected is not None else None,
        calculation_binding=selected_result.get('binding'), finance_status=selected_result.get('status'),
        analysis_eligible=analysis is not None, analysis_reason=analysis_reason,
        assumptions=dict(
            base_evidence=request['budget']['base_evidence'],
            direct_construction=request.get('p33_construction_total'),
            construction_benchmark=request.get('construction_benchmark'),
            sale_price_adoption=request.get('p32_price_adoptions', request.get('p32_price_adoption')),
            sale_price_benchmarks=request.get('sale_price_benchmarks'),
            finance_cost=request['finance'].get('cost_assumption'),
            financing_terms=request['finance'].get('loan'),
            quantity_evidence=dict(status=request['plan'].get('evidence_status'),
                                   ids=request['plan'].get('evidence_ids'))))
    return ReviewBaseline(selected, provenance, analysis)


def expected_review_baseline(envelope, original, candidate):
    """Reuse one server-calculated preliminary result as a report-only baseline."""
    current = envelope['view']
    request, quantity, finance = (candidate.get(k) for k in ('candidate_request', 'quantity', 'finance'))
    # A missing Screening attachment blocks the registered Pipeline run, not
    # this separately calculated, non-approvable AX expected report.
    if (not request or request == current['request'] or not quantity or not finance
            or original.provenance.get('reason') not in (
                None, 'canonical_calculation_pending', 'screening_attachment_required')
            or finance.get('status') not in ('calculated', 'blocked_missing_inputs')
            or (candidate.get('assumptions') or {}).get('sale_prices', {}).get('basis') == 'comparable_notice_max_advertised_price'
            or ((current.get('source') or {}).get('project_review') or {}).get('identity_conflict')):
        LOGGER.info('AX expected baseline prerequisites not met: origin=%s finance_status=%s',
                    original.provenance.get('origin'), (finance or {}).get('status'))
        return original
    previous = current['request']
    plan = request['plan']
    old = previous['plan']
    if (plan.get('site_id') != old.get('site_id') or plan.get('reference_date') != old.get('reference_date')
            or candidate.get('requested_conditions') or candidate.get('fixed')):
        LOGGER.info('AX expected baseline skipped: project or requested conditions differ')
        return original
    # Filling missing data is not permission to replace an existing input.
    for key in ('total_units', 'products', 'construction_basis_area_m2'):
        if old.get(key) is not None and old[key] != plan.get(key):
            LOGGER.info('AX expected baseline skipped: existing plan input differs (%s)', key)
            return original
    for group in ('areas', 'allocations'):
        if any(value is not None and value != (plan.get(group) or {}).get(key)
               for key, value in (old.get(group) or {}).items()):
            LOGGER.info('AX expected baseline skipped: existing plan input differs (%s)', group)
            return original
    replaced_auto_cost = (is_auto_contract_cost(previous)
                          and (candidate.get('assumptions') or {}).get('construction_cost_reference_replaced')
                          and (original.result or {}).get('semantic_reason') in (
                              'finance_cost_scope_unresolved', 'finance_inclusive_cost_unsupported'))
    if not replaced_auto_cost:
        old_rate = previous['scenario'].get('construction_rate_krw_m2')
        if old_rate is not None and old_rate != request['scenario'].get('construction_rate_krw_m2'):
            return original
        old_total = previous.get('p33_construction_total')
        if old_total is not None and old_total != request.get('p33_construction_total'):
            return original
    old_prices = previous['scenario'].get('price_rows') or []
    new_prices = {row['row_id']: row for row in request['scenario'].get('price_rows') or []}
    if any(any(value is not None and value != new_prices.get(row['row_id'], {}).get(key)
               for key, value in row.items()) for row in old_prices):
        LOGGER.info('AX expected baseline skipped: existing sale price row differs')
        return original
    try:
        if finance.get('binding') != binding(request) or finance.get('input_snapshot') != request:
            LOGGER.info('AX expected baseline skipped: Finance binding or input snapshot differs')
            return original
        # The detached view stays bound to the original session, never registered.
        selected = dict(current, request=request, quantity_result=quantity, result=finance,
                        request_sequence=current['request_sequence'] + 1,
                        calculation_state='current', calculation_error=None)
        from services.x1_consumer.finance_safety import derive_calculation_status, finance_safety
        from services.x1_consumer.claims import claim_boundary
        selected['calculation_status'] = derive_calculation_status(selected)
        selected['finance_safety'] = finance_safety(selected)
        selected['claim_boundary'] = claim_boundary(selected)
        if not valid_view(selected):
            LOGGER.info('AX expected baseline skipped: invalid detached calculation view')
            return original
        validate_calculation_bound(selected)
    except (SessionError, InventoryUnavailable, ValueError, KeyError, TypeError, AttributeError) as error:
        LOGGER.info('AX expected baseline validation failed: %s', type(error).__name__)
        return original
    analysis, analysis_reason = None, None
    try:
        validate_analysis_view(selected)
        analysis = analysis_inputs(selected)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError) as error:
        analysis_reason = str(error) if isinstance(error, ValueError) else 'risk_baseline_not_calculable'
    provenance = dict(original.provenance, origin='detached_report', report_basis='expected_report',
        reason=None, registered_session_result=False, report_approval_eligible=False, session_updated=False,
        calculation_sequence=selected['request_sequence'], calculation_binding=finance['binding'],
        finance_status=finance['status'], analysis_eligible=analysis is not None,
        analysis_reason=analysis_reason, assumptions=dict(original.provenance.get('assumptions', {}),
            expected=candidate.get('assumptions', {}), base_evidence=request['budget']['base_evidence'],
            direct_construction=request.get('p33_construction_total'),
            construction_benchmark=request.get('construction_benchmark'),
            sale_price_benchmarks=request.get('sale_price_benchmarks'),
            quantity_evidence=dict(status=plan.get('evidence_status'), ids=plan.get('evidence_ids'))))
    return ReviewBaseline(selected, provenance, analysis)


def blocked(kind, reason, **extra):
    return dict(kind=kind, status='blocked', analysis_status='blocked', reason=reason,
                assumption_origin=POLICY, **extra)


def metric(result, name):
    if name in (result.get('unavailable_metrics') or {}):
        return None
    return decimal(p33_engine.metric(result, name))


def comparison(view, request):
    """One existing Finance run; do not register an approval or change the session."""
    result = calculate(request, binding(request))
    base = view['result']
    if (result.get('status') not in ('calculated', 'blocked_missing_inputs')
            or (result.get('financing_constraints') or {}).get('state') == 'violated'
            or (result.get('binding') or {}).get('input_hash') != digest(request)):
        raise ValueError(result.get('reason') or 'alternative_input_unavailable')
    before, after = with_timing(base), with_timing(result)
    rows = delta_rows(before['metrics'], after['metrics'], base.get('unavailable_metrics'),
                      result.get('unavailable_metrics'))
    state = 'supported' if base['status'] == result['status'] == 'calculated' else 'partial'
    return result, dict(status=state, analysis_status=state, comparison=rows,
                        baseline=before, alternative=after, candidate_input_hash=digest(request),
                        candidate_binding=result['binding'],
                        unavailable_metrics=result.get('unavailable_metrics', {}),
                        scope='same_horizon_read_only_conditional_scenario')


def finance_cost_request(original, *, change_bps=None, total_krw=None, allow_unchanged=False):
    """Shock known cost amounts, never infer a balance or a rate elasticity."""
    if change_bps is not None and total_krw is not None:
        raise ValueError('conflicting_finance_cost_adjustment')
    if change_bps is not None and (type(change_bps) is not int or change_bps < -10000 or change_bps > 100000):
        raise ValueError('invalid_finance_cost_change_bps')
    if total_krw is not None and (type(total_krw) is not int or total_krw < 0 or total_krw >= 10**16):
        raise ValueError('invalid_finance_cost_total_krw')
    candidate = deepcopy(original)
    finance = candidate['finance']
    assumption = finance.get('cost_assumption') or {'mode': 'monthly'}
    mode = assumption['mode']
    if total_krw is not None:
        if mode != 'total':
            raise ValueError('finance_cost_shock_basis_unavailable')
        note = 'Hypothetical total financing cost assumption; not verified financing terms.'
        items = [(assumption, 'total')]
    else:
        bps = FINANCE_PERCENT * 100 if change_bps is None else change_bps
        pct_label = f'{bps / 100:+g}%'
        note = (f'Standard hypothetical {pct_label} total financing cost; not an inferred interest-rate change.'
                if mode == 'total' else
                f'Standard hypothetical {pct_label} monthly interest amounts; fees fixed, not an inferred interest-rate change.')
        if mode == 'total':
            items = [(assumption, 'total')]
        elif mode == 'monthly' and finance['loan'].get('interest_mode') == 'explicit_schedule':
            schedule = finance.get('schedule') or []
            periods = candidate['scenario'].get('periods') or []
            if not periods or [row.get('month') for row in schedule] != periods:
                raise ValueError('finance_cost_shock_basis_unavailable')
            items = [(row, 'interest_paid') for row in schedule]
        else:
            raise ValueError('finance_cost_shock_basis_unavailable')
    changed = False
    for parent, key in items:
        item = parent.get(key) or {}
        value = item.get('value')
        if type(value) is not int or value < 0 or item.get('status') not in ('assumed', 'observed'):
            raise ValueError('finance_cost_shock_basis_unavailable')
        if total_krw is not None:
            updated = total_krw
        else:
            bps = FINANCE_PERCENT * 100 if change_bps is None else change_bps
            updated = int((Decimal(value) * (10000 + bps) / 10000)
                          .quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        if updated != value:
            parent[key] = assumed(item, updated, note)
            changed = True
    if not changed and not allow_unchanged:
        raise ValueError('finance_cost_shock_no_positive_change')
    return candidate, ('total_finance_cost' if mode == 'total' else 'explicit_interest_amounts_fees_fixed')


def finance_shock_terms(basis, before, after):
    """Distinguish the input shock from the recalculated total financing cost change."""
    if basis not in ('total_finance_cost', 'explicit_interest_amounts_fees_fixed'):
        raise ValueError('finance_cost_shock_basis_unavailable')
    if before <= 0 or after <= before:
        raise ValueError('finance_cost_shock_replay_failed')
    monthly = basis == 'explicit_interest_amounts_fees_fixed'
    return dict(basis=basis, shock_target='interest_paid' if monthly else 'finance_cost',
                increase_percent=FINANCE_PERCENT, fees_fixed=True if monthly else None,
                baseline_finance_cost_krw=str(before), alternative_finance_cost_krw=str(after),
                finance_cost_change_krw=str(after - before),
                actual_finance_cost_change_percent=str((after - before) * Decimal(100) / before))


def scale_prices(request, factor, revenue):
    """Scale all eligible priced general-sale rows from the same original price basis."""
    rows = request['scenario'].get('price_rows') or []
    if not rows or factor <= 0:
        raise ValueError('complete_general_sale_prices_required')
    total = 0
    for row in rows:
        units, price = row.get('units'), row.get('price_krw')
        if type(units) is not int or units < 0:
            raise ValueError('complete_general_sale_prices_required')
        if units and (type(price) is not int or price <= 0):
            raise ValueError('complete_general_sale_prices_required')
        if units:
            total += units * price
    if total != revenue or total <= 0:
        raise ValueError('complete_general_sale_prices_required')
    for row in rows:
        price = row.get('price_krw')
        if type(price) is int and price > 0:
            exact_price = price * factor
            row['price_krw'] = -(-exact_price.numerator // exact_price.denominator)
    # Prior market adoptions are baseline evidence, not evidence for changed prices.
    request.pop('p32_price_adoption', None)
    request.pop('p32_price_adoptions', None)
    request.pop('sale_price_benchmarks', None)
    evidence = request['budget']['base_evidence']['general_sale']
    evidence.update(status='assumed', note='Standard proportional price hypothesis; prior evidence is baseline only.')


def compensate(view, shocked_request, shock, kind):
    """Restore the original supported margin after a cost shock, not optimize demand."""
    variable = 'general_sale_price_factor'
    meta = dict(variable=variable, source_scenario=kind,
                fixed_conditions=PLAN_FIXED + ['schedule', 'construction_cost', 'finance_cost'],
                scope='cost_shock_compensation_not_market_price_forecast')
    rows = {row['metric']: row for row in scenario_rows(shock)}
    def side(key, field):
        row = rows.get(key) or {}
        return None if row.get('reason') else decimal(row.get(field))
    try:
        base = view['result']
        revenue = metric(base, 'revenue')
        c0, c1 = side('cost_before_finance', 'baseline'), side('cost_before_finance', 'alternative')
        f0, f1 = side('finance_cost', 'baseline'), side('finance_cost', 'alternative')
        if revenue is None or revenue <= 0 or None in (c0, c1):
            raise ValueError('compensation_revenue_or_cost_unavailable')
        if c0 != metric(base, 'cost_before_finance') or f0 != metric(base, 'finance_cost'):
            raise ValueError('compensation_baseline_mismatch')
        if side('revenue', 'baseline') != revenue or side('revenue', 'alternative') != revenue:
            raise ValueError('compensation_revenue_basis_changed')
        if (f0 is None) != (f1 is None):
            raise ValueError('compensation_finance_cost_unavailable')
        finance_included = f0 is not None and f1 is not None
        if kind == 'finance_cost' and not finance_included:
            raise ValueError('compensation_finance_cost_unavailable')
        goal = AFTER if finance_included else BEFORE
        margin = metric(base, goal)
        if margin is None:
            raise ValueError('compensation_margin_unavailable')
        extra = c1 - c0 + (f1 - f0 if finance_included else 0)
        if extra <= 0:
            raise ValueError('compensation_no_positive_cost_change')
        factor = Fraction(1) + Fraction(extra) / Fraction(revenue)
        request = deepcopy(shocked_request)
        scale_prices(request, factor, revenue)
        result, detail = comparison(view, request)
        actual_margin = metric(result, goal)
        if (actual_margin is None or actual_margin < margin
                or metric(result, 'cost_before_finance') != c1
                or (finance_included and metric(result, 'finance_cost') != f1)):
            raise ValueError('compensation_candidate_replay_failed')
        adjustment = str(Decimal(factor.numerator - factor.denominator) * 100 / Decimal(factor.denominator))
        price_factor = dict(numerator=str(factor.numerator), denominator=str(factor.denominator))
        return dict(detail, **meta, kind='sale_price_level', assumption_origin=POLICY,
                    reference_goal=goal, price_adjustment_percent=adjustment,
                    price_factor=price_factor, additional_cost_krw=str(extra),
                    terms=dict(source_scenario=kind, price_factor=price_factor, adjustment_percent=adjustment,
                        rounding='ceil_each_price_to_KRW', additional_cost_krw=str(extra),
                        finance_scope='included' if finance_included else 'excluded_not_zero',
                        fixed_cost_basis='shocked_scenario',
                        goal_metric=goal, original_margin_krw=str(margin)),
                    goal_checks=[dict(metric=goal, operator='>=', target=str(margin),
                                      actual=str(actual_margin), status='met')],
                    limitation='비용 증가분 보전 참고값이며 시장 수용 가능성, 분양률 및 전체 사업 손익을 의미하지 않음.')
    except (ValueError, ContractError, KeyError, TypeError, InvalidOperation, OverflowError) as error:
        return blocked('sale_price_level', str(error)[:160] or 'compensation_unavailable', **meta)


def duration_terms(request, *, months=SCHEDULE_MONTHS):
    """Extend or shift the end date only when the current payment pattern can be reproduced."""
    if type(months) is not int or months == 0 or abs(months) > 12:
        raise ValueError('construction_duration_shift_invalid')
    schedule = request.get('project_schedule') or {}
    scenario = request['scenario']
    periods = scenario.get('periods') or []
    start, end = schedule.get('construction_start'), schedule.get('construction_end')
    weights = scenario.get('payment_weights') or []
    for pattern in ('uniform', 'mid_concentrated'):
        expected = _expected_payment_pattern_bps(periods, start, end, pattern)
        if expected is not None and len(expected) == len(weights) and all(
                decimal(value) == Decimal(bps) / 10000 for value, bps in zip(weights, expected)):
            return dict(kind='construction_payment', pattern=pattern,
                        construction_end=shift_month(periods, end, months))
    raise ValueError('construction_duration_payment_basis_unavailable')


def cost_boundaries(reverse, view, context):
    """Use the P33 search/evaluator on private copies, not the approval registry."""
    results = []
    model = model_for(view)
    base = view['result']
    cache = {}
    def evaluate(candidate):
        key = digest(candidate)
        if key not in cache:
            cache[key] = evaluate_candidate(candidate, view['request'])
        return cache[key]
    acquired = (len(view['request']['scenario'].get('periods') or []) <= 120
                and reverse.slots.acquire(blocking=False))
    deadline = monotonic() + 6
    def checkpoint():
        if monotonic() > deadline:
            raise TimeoutError('p33_budget_exhausted')
    try:
        for goal in (COVERAGE, FINANCE_COVERAGE):
            rules = [dict(metric=goal, op='>=', value=dict(numerator='1', denominator='1'))]
            for variable, current in context['variables'].items():
                meta = dict(kind='construction_cost', variable=variable, reference_goal=goal,
                            assumption_origin=POLICY, fixed_conditions=PLAN_FIXED + ['sale_price', 'finance_cost', 'schedule'],
                            terms=dict(goal=rules[0], scope='finite_evaluated_grid_not_contract_price'),
                            baseline_value=current, scope='finite_grid_only')
                try:
                    if not acquired:
                        raise ValueError('p33_evaluation_capacity')
                    if (context['current']['metrics'].get(goal) is None
                            or goal in (base.get('unavailable_metrics') or {})):
                        raise ValueError('goal_metric_unavailable')
                    value = decimal(current)
                    if value is None or value <= 0:
                        raise ValueError('baseline_variable_unavailable')
                    # Centre a narrow integer grid on the supported cost capacity.
                    # The existing P33 evaluator still decides feasibility.
                    revenue = metric(base, 'revenue')
                    finance = metric(base, 'finance_cost') if goal == FINANCE_COVERAGE else Decimal(0)
                    capacity = revenue - finance if revenue is not None and finance is not None else None
                    if capacity is not None and capacity <= 0:
                        results.append(dict(meta, status='infeasible', reason='no_positive_cost_capacity',
                                            best=None, boundary_status='no_positive_cost_capacity'))
                        continue
                    area = decimal(((view.get('quantity_result') or {}).get('values') or {})
                                   .get('construction_basis_area_m2'))
                    if capacity is not None and (variable == 'construction_total_krw' or area is not None and area > 0):
                        center = int(capacity if variable == 'construction_total_krw' else capacity / area)
                        step = 1
                        lower, upper = max(1, center - 2), max(2, center + 2)
                        grid_origin = 'supported_cost_capacity_centered_exact_won_grid'
                    else:
                        center = int(value)
                        step = max(1, center // 10)
                        lower = max(1, center - 5 * step)
                        upper = lower + 15 * step
                        grid_origin = 'baseline_centered_hypothetical_grid_not_market_feasibility'
                    if upper >= 10**16:
                        raise ValueError('grid_outside_wire_integer_range')
                    if p33_engine.metric(evaluate(model), goal) != p33_engine.metric(base, goal):
                        raise ValueError('p33_baseline_replay_failed')
                    found = p33_engine.search(model, variable, lower, upper, step,
                                              [(goal, '>=', Fraction(1))], checkpoint=checkpoint,
                                              evaluator=evaluate)
                    best = found['best']
                    detail = dict(meta, status=found['status'],
                                  search=dict(variable=variable, lower=str(lower), upper=str(upper),
                                              step=str(step), targets=rules),
                                  grid_origin=grid_origin,
                                  unit='KRW' if variable == 'construction_total_krw' else 'KRW/m2',
                                  boundary_status=('upper_grid_endpoint_only' if best == upper else
                                                   'feasible_grid_boundary' if best is not None else 'not_established'),
                                  best=exact(best), regions=[[exact(v) for v in region] for region in found['regions']],
                                  evaluations=[dict(point, value=exact(point['value']),
                                      metrics={key: exact(val) for key, val in point.get('metrics', {}).items()})
                                      for point in found['evaluations']])
                    if best is not None:
                        alternative = p33_engine.candidate(model, variable, best, 0)
                        actual = evaluate(alternative)
                        if p33_engine.metric(actual, goal) is None or p33_engine.metric(actual, goal) < 1:
                            raise ValueError('p33_candidate_replay_failed')
                        before, after = with_timing(base), with_timing(actual)
                        detail.update(baseline_impact=before, candidate=after,
                                      candidate_input_hash=actual['binding']['input_hash'],
                                      comparison=delta_rows(before['metrics'], after['metrics'],
                                          base.get('unavailable_metrics'), actual.get('unavailable_metrics')),
                                      goal_checks=goal_checks(rules, after['metrics']))
                    results.append(detail)
                except (ValueError, ContractError, KeyError, TypeError, InvalidOperation, OverflowError, TimeoutError, RuntimeError) as error:
                    results.append(dict(meta, status='blocked', reason=str(error)[:160] or 'p33_calculation_failed'))
    finally:
        if acquired:
            reverse.slots.release()
    return results


def standard_produce(reverse, envelope, context):
    """Standard policy only; explicit diagnosis/adjust requests retain their own rules."""
    view = envelope['view']
    base = view['result']
    result = produce(reverse, envelope, context,
                     dict(path='diagnose', allowed_variables=['construction_cost', 'schedule'],
                          fixed=PLAN_FIXED), [], allow_approval=False, standard_read_only=True)
    sensitivity, reversals = result['sensitivity'], result['reversals']
    for item in sensitivity:
        item['assumption_origin'] = POLICY
    # Existing Fixed Stress is the sole producer of the initial cost shock.
    cost = next((item for item in sensitivity if item.get('kind') == 'construction_cost'), {})
    try:
        if not scenario_rows(cost):
            raise ValueError('construction_shock_unavailable')
        shocked = deepcopy(view['request'])
        increase_construction(shocked, Decimal(COST_PERCENT))
        reversals.append(compensate(view, shocked, cost, 'construction_cost'))
    except (ValueError, ContractError, KeyError, TypeError, InvalidOperation, OverflowError) as error:
        reversals.append(blocked('sale_price_level', str(error)[:160], variable='general_sale_price_factor',
                                 source_scenario='construction_cost'))
    # Amount-based financing stress is independent of the unsupported rate inference.
    try:
        f0 = metric(base, 'finance_cost')
        if f0 is None or f0 <= 0:
            raise ValueError('finance_cost_shock_basis_unavailable')
        shocked, basis = finance_cost_request(view['request'])
        alt, detail = comparison(view, shocked)
        f1 = metric(alt, 'finance_cost')
        if f1 is None or f1 <= f0:
            raise ValueError('finance_cost_shock_replay_failed')
        terms = finance_shock_terms(basis, f0, f1)
        item = dict(detail, kind='finance_cost', terms=terms,
                    assumption_origin=POLICY, fixed_conditions=PLAN_FIXED + ['sale_price', 'construction_cost', 'schedule'],
                    limitation=('월별 이자비용 10% 증가, 수수료 고정. 총금융비용 증감률은 재계산 결과이며 금리 변화가 아님.'
                                if terms['fees_fixed'] else
                                '총금융비용 10% 증가 가정. 이자·수수료 개별 변동 및 실제 PF 금리 변화는 추정하지 않음.'))
        sensitivity.append(item)
        compensated = compensate(view, shocked, item, 'finance_cost')
        # Keep the originating assumption attached to the corresponding reverse result.
        compensated.setdefault('terms', {})['source_finance_shock'] = terms
        reversals.append(compensated)
    except (ValueError, ContractError, KeyError, TypeError, InvalidOperation, OverflowError) as error:
        sensitivity.append(blocked('finance_cost', str(error)[:160]))
        reversals.append(blocked('sale_price_level', 'finance_cost_shock_unavailable',
                                 variable='general_sale_price_factor', source_scenario='finance_cost'))
    # Preserve the established schedule transformation; no inferred financing effect.
    try:
        terms = duration_terms(view['request'])
        item = scenario_result(view, terms, set(PLAN_FIXED), [], {digest(view['request']): base})
        item.update(assumption_origin=POLICY, scenario_kind='construction_duration')
        sensitivity.append(item)
    except (ValueError, ContractError, KeyError, TypeError, InvalidOperation, OverflowError) as error:
        sensitivity.append(blocked('schedule', str(error)[:160], scenario_kind='construction_duration'))
    # P33 remains the bounded search producer. These are separate reference boundaries,
    # not acceptance criteria or a multi-variable optimization.
    reversals.extend(cost_boundaries(reverse, view, context))
    for item in sensitivity + reversals:
        item.setdefault('baseline_provenance', context.get('provenance'))
    return result
