"""Read-only economics for an explicitly selected preliminary calculation."""
from domain.finance import p33_underwriting as p33_engine
from services.data_adapter.service import digest
from services.x1_consumer.p33 import (analysis_inputs, candidate_request, evaluate_candidate,
                                      integer, model_for)
from services.review_ui.pf_adoption import validate_calculation_bound
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.x1_consumer.session import binding, calculate
from services.x1_consumer.sessions import SessionError

from .association import association_burden, scenario_rows
from .economics import (VARIABLES, delta_rows, eligible_price_rows, fixed_value_checks, goal_checks, scenario_result,
                        validate_intent, with_timing)
from .review import compare_development_finance


def pricing_points(view, intent, allowed, rules, notice_only):
    variables = [key for key in ('sale_price_krw', 'construction_total_krw', 'construction_rate_krw_m2')
                 if key in intent]
    if not variables:
        return []
    base = view['result']
    request = view['request']
    results = []
    for key in variables:
        family = 'sale_price' if key == 'sale_price_krw' else 'construction_cost'
        item = dict(kind=family, terms=dict(variable=key, value=intent[key]), status='blocked')
        try:
            if family not in allowed:
                raise ValueError('fixed_conditions_conflicting')
            if notice_only:
                raise ValueError('notice_maximum_price_reference_only')
            model = model_for(view)
            if candidate_request(model, request) != request:
                raise ValueError('candidate_p33_inputs_not_replayable')
            inputs = analysis_inputs(view)
            index = 0
            if family == 'sale_price':
                rows = eligible_price_rows(view, inputs, intent)
                if len(rows) != 1:
                    raise ValueError('price_row_not_unique')
                index, row = rows[0]
                item['terms']['row_id'] = row['id']
            elif key not in inputs['variables']:
                raise ValueError('construction_cost_basis_mismatch')
            alternative = p33_engine.candidate(model, key, integer(intent[key]), index)
            finance = base if model == alternative else evaluate_candidate(alternative, request)
            if finance['status'] not in ('calculated', 'blocked_missing_inputs'):
                raise ValueError('candidate_point_finance_unavailable')
            before, after = with_timing(base), with_timing(finance)
            rows = delta_rows(before['metrics'], after['metrics'],
                              base.get('unavailable_metrics'), finance.get('unavailable_metrics'))
            if not any(row['reason'] is None and row['alternative'] is not None for row in rows):
                raise ValueError('candidate_point_metrics_unavailable')
            item.update(status='supported' if finance['status'] == 'calculated' else 'partial',
                        comparison=rows, alternative_binding=finance['binding'],
                        goal_checks=goal_checks(rules, after['metrics']),
                        scope='unadopted_candidate_explicit_point')
        except (ValueError, KeyError, TypeError, ArithmeticError) as error:
            item['reason'] = str(error)[:160] if isinstance(error, ValueError) else 'candidate_point_unavailable'
        results.append(item)
    return results


def analyze_candidate(envelope, operation_id, candidate, intent):
    rules = validate_intent(intent)
    original = envelope['view']
    request = candidate.get('candidate_request')
    quantity = candidate.get('quantity')
    ref = candidate.get('binding') or {}
    current = dict(session_id=envelope['session_id'], event_version=envelope['event_version'],
                   revision=original['revision'], source_snapshot=original['snapshot_id'])
    result = dict(path='diagnose', operation_id=operation_id, status='blocked',
                  binding=dict(current, origin='unadopted_preliminary_candidate'),
                  approval=None)
    if any(ref.get(key) != value for key, value in current.items()):
        return dict(result, reason='candidate_binding_changed')
    if (not request or not quantity or request['plan']['site_id'] != original['request']['plan']['site_id']
            or request['plan']['reference_date'] != original['request']['plan']['reference_date']
            or original['source_state'] not in ('ready', 'partial', 'missing_fields')
            or ((original.get('source') or {}).get('project_review') or {}).get('identity_conflict')):
        return dict(result, reason='candidate_context_unavailable')
    if any(row.get('final_check') == 'above_conditional_limit'
           for row in candidate.get('legal_constraint_application', [])):
        return dict(result, reason='candidate_conditions_conflicting')
    result['binding']['input_hash'] = digest(request)
    view = dict(original, request=request, quantity_result=quantity)
    checks = fixed_value_checks(view, intent.get('fixed_values', {}))
    result['fixed_value_checks'] = checks
    if any(row['status'] == 'unmet' for row in checks):
        return dict(result, reason='fixed_conditions_conflicting')
    if any(row['status'] == 'unconfirmed' for row in checks):
        return dict(result, reason='fixed_conditions_missing')
    if ('search_bounds' in intent or 'association_assumptions' in intent
            or set(intent) & {'price_row_id', 'housing_type', 'floor'} and 'sale_price_krw' not in intent):
        return dict(result, status='unsupported', reason='candidate_registered_run_required')
    try:
        validate_calculation_bound(view)
        expected = binding(request)
        finance = candidate.get('finance')
        if finance is None:
            finance = calculate(request, expected)
        if (finance.get('binding') != expected
                or finance.get('status') not in ('calculated', 'blocked_missing_inputs')):
            return dict(result, reason='candidate_finance_unavailable')
    except (SessionError, InventoryUnavailable, ValueError, KeyError, TypeError):
        return dict(result, reason='candidate_finance_binding_unavailable')
    notice_only = (candidate.get('assumptions') or {}).get('sale_prices', {}).get('basis') == (
        'comparable_notice_max_advertised_price')
    view['result'] = finance
    economics = compare_development_finance(original, dict(candidate, finance=finance), {})
    metrics = {} if notice_only else with_timing(finance)['metrics']
    goals = goal_checks(rules, {key: value for key, value in metrics.items()
                               if key not in (economics.get('unavailable_metrics') or {})})
    fixed = set(intent.get('fixed', [])) | set(intent.get('fixed_values', {}))
    allowed = set(intent.get('allowed_variables', VARIABLES)) - fixed
    cache = {expected['input_hash']: finance}
    scenarios = pricing_points(view, intent, allowed, rules, notice_only)
    for terms in intent.get('alternatives', []):
        family = 'interest_rate' if terms['kind'] == 'interest_rate' else 'schedule'
        if notice_only or family not in allowed:
            scenarios.append(dict(kind=family, terms=terms, status='blocked',
                                  reason='notice_maximum_price_reference_only' if notice_only
                                  else 'fixed_conditions_conflicting'))
        else:
            scenarios.append(scenario_result(view, terms, fixed, rules, cache))
    for index, scenario in enumerate(scenarios):
        scenario['association_burden'] = association_burden(
            scenario_rows(scenario), baseline_binding=result['binding'],
            alternative_ref=dict(section='sensitivity_results', index=index,
                                 calculation_binding=scenario.get('alternative_binding'),
                                 candidate_input_hash=scenario.get('candidate_input_hash')),
            scope=scenario.get('scope'), terms=scenario.get('terms'), fixed_conditions=sorted(fixed))
    available = any(row.get('value') is not None for row in economics.get('rows', []))
    return dict(result, status=('supported' if available and economics['status'] == 'supported'
                               and all(row['status'] == 'supported' for row in scenarios)
                               else 'partial' if available else 'blocked'),
                scope='candidate_current_terms_and_explicit_scenarios',
                candidate_economics=economics, goal_checks=goals, sensitivity_results=scenarios,
                fixed_conditions=sorted(fixed), missing_inputs=finance.get('missing_inputs', []),
                limitations=candidate.get('limitations', []))
