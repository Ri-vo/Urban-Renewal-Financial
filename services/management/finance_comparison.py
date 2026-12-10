"""Financial projections over saved X1/DEV1 results."""
from domain.finance.dev1_model import MODEL, is_legacy_pre_simplification_result

from .comparison import cell, valid_amount


PERIOD_FIELDS = (
    'month', 'opening_cash', 'receipts', 'payments',
    'interest_paid', 'fees_paid', 'closing_cash', 'cash_deficit',
)
UNSUPPORTED = {
    'pf_limit_excess_shortfall': 'pf_limit_excess_not_modeled',
    'bridge_loan_balance': 'loan_tranches_not_modeled',
    'main_pf_balance': 'loan_tranches_not_modeled',
    'contracted_total_project_cost': 'contracted_cost_not_modeled',
    'actual_refinancing_allocation': 'actual_refinancing_not_modeled',
    'multiple_tranches': 'loan_tranches_not_modeled',
    'guarantee_realization': 'guarantee_realization_not_modeled',
    'actual_lender_approval': 'lender_approval_not_assessed',
}
METRICS = {
    'scoped_margin_after_finance': ('KRW', 'dev1_economics_scoped_margin_after_finance'),
    'first_shortfall_month': ('month', 'first_positive_month_end_cash_deficit'),
    'first_shortfall_amount': ('KRW', 'cash_deficit_at_first_shortfall_month'),
    'periods': ('KRW', 'dev1_monthly_finance_path'),
}


def metric(name, *args, **kwargs):
    unit, definition = METRICS[name]
    return dict(cell(*args, **kwargs), unit=unit, definition=definition)


def projection(calculation, status, reason):
    binding = None if calculation is None else dict(
        calculation_id=calculation['id'], **calculation['binding'],
    )
    output = dict(status=status, reason=reason, binding=binding)
    if status != 'calculated':
        state = 'stale' if status == 'stale' else 'not_calculated'
        output.update({name: metric(name, state, reason=reason) for name in METRICS})
        if calculation is not None and status == 'not_calculated':
            result = calculation['result']
            output['missing_inputs'] = result.get('missing_inputs', [])
            if metrics := result.get('scoped_metrics'):
                output['scoped_metrics'] = metrics
            for key in ('finance_cost_assumption', 'finance_cost_scenarios'):
                if key in result:
                    output[key] = result[key]
            margin = (result.get('scoped_metrics') or {}).get('scoped_margin_after_finance')
            if margin is not None and (result.get('finance_cost_assumption') or {}).get('mode') == 'total':
                output['scoped_margin_after_finance'] = metric('scoped_margin_after_finance', 'confirmed', margin)
        return output

    result = calculation['result']
    rows = result['periods']
    first = next((row for row in rows if row['cash_deficit'] > 0), None)
    margin = result['economics']['scoped_margin_after_finance']
    output.update(
        scoped_margin_after_finance=(
            metric('scoped_margin_after_finance', 'confirmed', margin) if margin is not None else
            metric('scoped_margin_after_finance', 'not_calculated', reason='incomplete_scope')
        ),
        first_shortfall_month=(
            metric('first_shortfall_month', 'confirmed', first['month']) if first else
            metric('first_shortfall_month', 'not_applicable', reason='no_shortfall')
        ),
        first_shortfall_amount=metric('first_shortfall_amount', 'confirmed', first['cash_deficit'] if first else 0),
        periods=metric('periods', 'confirmed', [
            {key: row[key] for key in PERIOD_FIELDS} for row in rows
        ]),
    )
    return output


def saved_results(project, snapshot, canonical_json, *, current):
    finance_input = snapshot.get('finance_input')
    if not isinstance(finance_input, dict):
        return projection(None, 'not_calculated', 'finance_input_missing'), None
    from services.review_ui.pf_adoption import validate_calculation_bound
    from services.review_ui.atlas_parcels import InventoryUnavailable
    from services.x1_consumer.sessions import SessionError
    try:
        captured = project.get('registration_decision') or {}
        validate_calculation_bound({'revision': 0, 'request': finance_input, 'claim_boundary': {
            'verified_site_identity': captured.get('verified_site_identity'),
            'reviewed_project_binding': captured.get('reviewed_project_binding')}})
    except (SessionError, InventoryUnavailable):
        return projection(None, 'stale', 'pf_evidence_changed_or_unavailable'), None
    serialized = canonical_json(finance_input)
    calculations = [
        calc for calc in project['calculations'].values()
        if calc['binding']['project_id'] == project['id'] and calc['binding']['model_version'] == MODEL
    ]
    for calc in sorted(calculations, key=lambda item: item['timestamp'], reverse=True):
        binding = calc['binding']
        if binding['baseline_version'] != project['baseline_version']:
            continue
        forecast_version = binding['forecast_version']
        if (
            (current and forecast_version != project['forecast_version'])
            or not 1 <= forecast_version <= project['forecast_version']
            or canonical_json(calc['input']) != serialized
            or calc['result']['binding'] != binding['x1_binding']
        ):
            continue
        result = calc['result']
        if is_legacy_pre_simplification_result(result, calc.get('input')):
            if current and forecast_version == project['forecast_version']:
                return projection(None, 'stale', 'stale_pre_simplification_calculation'), None
            continue
        if result['status'] == 'calculated':
            return projection(calc, 'calculated', None), calc
        return projection(calc, 'not_calculated', result.get('reason') or 'missing_finance_inputs'), None
    if current and calculations:
        return projection(None, 'stale', 'no_current_finance_calculation'), None
    return projection(None, 'not_calculated', 'matching_finance_calculation_missing'), None


def profit_delta(baseline, current, base_view, current_view):
    meta = dict(unit='KRW', definition='current_scoped_margin_after_finance_minus_baseline_scoped_margin_after_finance')
    if not baseline or not current:
        status = 'stale' if current_view['status'] == 'stale' else 'not_calculated'
        return dict(cell(status, reason='comparable_finance_calculations_required'), **meta)
    left, right = baseline['result'], current['result']
    identity = ('site_id', 'plan_id', 'scenario_id', 'source_version', 'model_version', 'contract_version')
    if (
        any(left['binding'][key] != right['binding'][key] for key in identity)
        or left['currency'] != right['currency']
        or left['period_unit'] != right['period_unit']
        or [row['month'] for row in left['periods']] != [row['month'] for row in right['periods']]
        or left['economics']['profit_basis'] != right['economics']['profit_basis']
    ):
        return dict(cell('not_calculated', reason='finance_comparison_basis_mismatch'), **meta)
    lhs = base_view['scoped_margin_after_finance']['value']
    rhs = current_view['scoped_margin_after_finance']['value']
    if lhs is None or rhs is None:
        return dict(cell('not_calculated', reason='incomplete_scope'), **meta)
    amount = rhs - lhs
    if not valid_amount(amount):
        return dict(cell('unsupported', reason='amount_out_of_range'), **meta)
    return dict(cell('confirmed', amount), **meta)


def finance_comparison(project, canonical_json):
    snapshot = project['baselines'][-1]['snapshot']
    baseline, baseline_calc = saved_results(
        project, snapshot, canonical_json, current=False,
    )
    decision = project.get('registration_decision')
    if (
        baseline_calc is None and baseline['status'] != 'stale' and decision
        and decision['baseline_version'] == project['baseline_version']
        and canonical_json(snapshot.get('finance_input')) == canonical_json(decision['result']['input_snapshot'])
    ):
        token = decision['calculation_binding']
        baseline_calc = dict(
            id=decision['id'], result=decision['result'],
            binding=dict(
                project_id=project['id'], baseline_version=1, forecast_version=1,
                model_version=token['model_version'], input_hash=decision['input_hash'],
                x1_binding=token, kind='registration_decision',
            ),
        )
        if decision['result']['status'] == 'calculated' and not is_legacy_pre_simplification_result(
                decision['result'], decision['result'].get('input_snapshot')):
            baseline = projection(baseline_calc, 'calculated', None)
        elif decision['result']['status'] == 'calculated':
            baseline = projection(baseline_calc, 'stale', 'stale_pre_simplification_calculation')
            baseline_calc = None
        else:
            baseline = projection(baseline_calc, 'not_calculated', 'missing_finance_inputs')
            baseline_calc = None
    current, current_calc = saved_results(project, project['forecast'], canonical_json, current=True)
    return dict(
        scope='scenario_only', actual_pf_eligibility='not_assessed', distribution_eligibility='not_assessed',
        source_snapshot=project['registration']['source_snapshot'], baseline=baseline, current=current,
        project_profit_delta=profit_delta(baseline_calc, current_calc, baseline, current),
        actuals_integration=cell('not_calculated', reason='actuals_not_in_finance_model'),
        unsupported={name: cell('unsupported', reason=reason) for name, reason in UNSUPPORTED.items()},
    )
