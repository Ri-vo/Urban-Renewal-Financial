"""DEV5 support disclosure over the unchanged DEV1 ledger, not a new policy engine."""

VERSION = 'x1-finance-safety-1'
UNSUPPORTED = ('refundable_liability_schedule', 'finance_inclusive_cost_reconciliation',
               'distribution_eligibility', 'tranches_waterfall_covenants')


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
    return dict(version=VERSION, support='limited' if calculated else 'not_calculable',
                reason='scenario_only_declared_scope' if calculated else
                       result.get('reason','missing_financial_inputs') if result and result.get('status') == 'blocked_missing_inputs'
                       else view['calculation_state'],
                semantic_validation='not_assessed', unsupported=list(UNSUPPORTED),
                warnings=reasons, distribution_eligibility='not_assessed',
                actual_pf_eligibility='not_assessed',
                next_action='Reconcile refundable amounts and finance-inclusive costs; verify distribution terms separately')
