"""DEV5 support disclosure over the unchanged DEV1 ledger, not a new policy engine."""

VERSION = 'x1-finance-safety-1'
UNSUPPORTED = ('refundable_liability_schedule', 'finance_inclusive_cost_reconciliation',
               'distribution_eligibility', 'tranches_waterfall_covenants')


def _next_action(reason, calculation_error):
    """P15 remedies over existing reasons; no readiness state or model policy."""
    if reason in ('refundable_amount_unsupported', 'finance_inclusive_cost_unsupported'):
        return 'Review model support and product policy for this structure; additional data alone cannot enable it'
    if reason == 'stale':
        return 'Recalculate current Site/Plan/Scenario and source versions; keep prior decisions separate from current results'
    if reason == 'error':
        code = (calculation_error or {}).get('code')
        if code == 'calculation_cancelled':
            return 'Restart the calculation for the current inputs when ready'
        if code == 'calculation_snapshot_changed':
            return 'Refresh the changed source or screening snapshot and recalculate the current inputs'
        return 'Keep numeric output hidden; send the reproducible failure to development and retry after verification'
    if reason == 'calculating':
        return 'Wait for the current version-bound calculation; do not reuse a previous run'
    if reason == 'scenario_only_declared_scope':
        return 'Review declared assumptions and modeled scope; distribution eligibility requires separate model/policy review, not this calculation'
    if reason == 'not_yet_calculated':
        return 'Run calculation to evaluate the current inputs within the declared model scope'
    if reason == 'partial_inputs_available':
        return 'Partial metrics calculated; supply missing inputs for full monthly cash flow, or review available scoped metrics'
    if reason == 'financing_cost_requires_debt_schedule':
        return 'Switch interest mode to explicit_schedule or review pre-financing cash flow; opening_balance_rate depended on the removed debt schedule'
    return 'Supply missing required finance values or explicit semantic declarations, then recalculate; unresolved values are not zero'


def has_partial_metrics(result):
    return bool(
        result
        and result.get('status') == 'blocked_missing_inputs'
        and (result.get('scoped_metrics') or result.get('project_cash_flow') or result.get('priced_sale_rows'))
    )


def derive_calculation_status(view):
    """Single authoritative calculation_status mapping aligned with calculationStatusSchema."""
    state = view.get('calculation_state')
    if state == 'error':
        return 'calculation_failed'
    if state == 'calculating':
        return 'calculating'
    if state == 'stale':
        return 'recalculation_required' if view.get('request_sequence', 0) > 0 else 'not_yet_calculated'
    result = view.get('result')
    if result and result.get('status') == 'calculated':
        return 'calculated'
    if has_partial_metrics(result):
        return 'partially_calculated'
    return 'missing_or_conflicting_inputs'


def finance_safety(view):
    calc_status = derive_calculation_status(view)
    result = view.get('result') if view.get('calculation_state') == 'current' else None
    calculated = calc_status == 'calculated'
    partial = calc_status == 'partially_calculated'
    reasons = []
    if calculated:
        if any(p['cash_deficit'] > 0 for p in result['periods']):
            reasons.append('cash_deficit')
    # Free descriptions do not establish refundability, account identity or covenant
    # compliance. Same amounts alone are not evidence of a duplicate economic fee.
    if calculated:
        reason = 'scenario_only_declared_scope'
    elif result and result.get('status') == 'blocked_missing_inputs':
        reason = result.get('reason') or ('partial_inputs_available' if partial else 'missing_financial_inputs')
    elif calc_status == 'not_yet_calculated':
        reason = 'not_yet_calculated'
    else:
        reason = view['calculation_state']
    support = 'limited' if calculated else ('partial' if partial else 'not_calculable')
    return dict(version=VERSION, support=support,
                calculation_status=calc_status,
                reason=reason,
                semantic_validation='not_assessed', unsupported=list(UNSUPPORTED),
                warnings=reasons, distribution_eligibility='not_assessed',
                actual_pf_eligibility='not_assessed',
                next_action=_next_action(reason, view.get('calculation_error')))
