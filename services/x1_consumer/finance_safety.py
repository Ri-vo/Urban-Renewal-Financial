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
    return 'Supply missing required finance values or explicit semantic declarations, then recalculate; unresolved values are not zero'


def finance_safety(view):
    current = view['calculation_state'] == 'current'
    result = view.get('result') if current else None
    calculated = bool(result and result.get('status') == 'calculated')
    reasons = []
    if calculated:
        if any(p['cash_deficit'] > 0 for p in result['periods']):
            reasons.append('cash_deficit')
        if any(p['maturity_unpaid'] for p in result['periods']):
            reasons.append('maturity_unpaid')
        if any(p['equity_distribution'] > 0 and (p['cash_deficit'] > 0 or p['maturity_unpaid'])
               for p in result['periods']):
            reasons.append('distribution_during_funding_shortfall')
    # Free descriptions do not establish refundability, account identity or covenant
    # compliance. Same amounts alone are not evidence of a duplicate economic fee.
    reason = ('scenario_only_declared_scope' if calculated else
              result.get('reason', 'missing_financial_inputs')
              if result and result.get('status') == 'blocked_missing_inputs'
              else view['calculation_state'])
    return dict(version=VERSION, support='limited' if calculated else 'not_calculable',
                reason=reason,
                semantic_validation='not_assessed', unsupported=list(UNSUPPORTED),
                warnings=reasons, distribution_eligibility='not_assessed',
                actual_pf_eligibility='not_assessed',
                next_action=_next_action(reason, view.get('calculation_error')))
