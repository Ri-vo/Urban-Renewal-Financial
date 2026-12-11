"""Read-only AX-06 diagnosis over the current review and existing analysis engines."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import json

from services.data_adapter.service import digest
from services.x1_consumer.p33 import exact, integer, target
from services.x1_consumer.sessions import SessionError

from .comparables import collect
from .evidence import observation_conflicts

COVERAGE = 'construction_cost_coverage_ratio'
GOALS = {COVERAGE, 'construction_and_financing_cost_coverage_ratio',
         'scoped_margin_before_finance', 'scoped_margin_after_finance',
         'additional_funding_required', 'pre_financing_max_cash_shortfall',
         'maximum_cash_deficit'}
CORE = {COVERAGE, 'revenue', 'cost_before_finance', 'scoped_margin_before_finance'}
RATIOS = {COVERAGE, 'construction_and_financing_cost_coverage_ratio'}
FIELDS = {'construction_contract', 'construction_cost_amendment', 'development_plan',
          'total_units', 'gross_floor_area_m2', 'observed_total_gfa_m2',
          'general_sale_units', 'housing_models', 'supply_announcements'}


def decimal(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
        return number if number.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def unit(metric):
    return 'ratio' if metric in RATIOS else 'KRW'


def operation_id(baseline, kind, terms):
    # Existing engine idempotency: identical inputs and binding reuse their result.
    return 'axd-' + kind + '-' + digest(dict(baseline=baseline, terms=terms))[:48]


def numeric_difference(applied, reference):
    a, b = decimal(applied), decimal(reference)
    return str(a - b) if a is not None and b is not None else None


def assumptions(view, comparisons, project):
    request = view['request']
    plan, scenario = request['plan'], request['scenario']
    base_evidence = request['budget']['base_evidence']
    scope = (request.get('semantic_scope') or {}).get('cost_finance') or {}
    construction_scope = scope.get('construction') or {}
    explicit = request.get('p33_construction_total')
    result = []
    cost = (comparisons.get('construction_cost') or {}).get('evidence') or {}
    applied = explicit.get('value') if explicit is not None else scenario.get('construction_rate_krw_m2')
    ref = cost.get('total_construction_cost_krw') if explicit is not None else cost.get('unit_rate_p50_krw_m2')
    cost_unit = 'KRW' if explicit is not None else 'KRW/m2'
    cost_evidence = explicit if explicit is not None else base_evidence.get('construction') or {}
    # For numerical comparisons require the same declared area and VAT basis.
    # A historical/peer benchmark is a reference, never a risk threshold or
    # an assertion that the actual contract scope is identical.
    comparable = (cost.get('classification') == 'supported_benchmark'
                  and explicit is None and plan.get('construction_basis') == 'total_gfa_m2'
                  and cost.get('area_basis') == 'total_gfa_m2'
                  and cost_evidence.get('vat_basis') in ('included', 'excluded')
                  and cost.get('vat_basis') == cost_evidence.get('vat_basis')
                  and construction_scope.get('includes_finance') is False)
    difference = numeric_difference(applied, ref) if comparable else None
    comparison_status = ('comparison_basis_unconfirmed' if difference is None else
                         'reference_match' if Decimal(difference) == 0 else 'reference_difference')
    result.append(dict(field='construction_cost', applied=applied, unit=cost_unit,
                       applied_evidence=cost_evidence, reference=ref, reference_evidence=cost,
                       status=comparison_status, difference=difference,
                       reason='Comparable benchmark reference; confirm contract scope and date.'))
    schedule = request.get('project_schedule') or {}
    duration = (comparisons.get('construction_duration') or {}).get('evidence') or {}
    start, end = schedule.get('construction_start'), schedule.get('construction_end')
    months = None
    if isinstance(start, str) and isinstance(end, str):
        try:
            sy, sm = map(int, start.split('-'))
            ey, em = map(int, end.split('-'))
            if 1 <= sm <= 12 and 1 <= em <= 12:
                n = (ey - sy) * 12 + em - sm + 1
                months = n if n > 0 else None
        except ValueError:
            pass
    result.append(dict(field='construction_duration', applied=months, unit='month',
                       applied_evidence=(request.get('construction_benchmark') or {}).get('duration'),
                       reference=duration.get('base_months_p50'), reference_evidence=duration,
                       status='reference_only', difference=None,
                       reason='Verify that construction-duration definitions and dates match.'))
    result.append(dict(field='development_scale', applied=dict(total_units=plan.get('total_units'),
                       areas=plan.get('areas'), allocations=plan.get('allocations')),
                       applied_evidence=dict(status=plan.get('evidence_status'), ids=plan.get('evidence_ids'),
                                             source_version=plan.get('source_version')),
                       reference_evidence=comparisons.get('development_scale'),
                       status='reference_only', reason='Total GFA, FAR GFA and allocations are distinct.'))
    if not project.get('identity_conflict'):
        # Compare official reviewed totals only; competing editions remain separate.
        for obs in project.get('observations') or []:
            if (obs.get('field') == 'total_units' and obs.get('kind') in ('approved_plan', 'published_plan')
                    and obs.get('verification') == 'reviewed' and obs.get('unit') in ('세대', 'units')
                    and obs.get('edition') and obs.get('reference_date')):
                delta = numeric_difference(plan.get('total_units'), obs.get('value'))
                if delta is not None and Decimal(delta) != 0:
                    result.append(dict(field='total_units', applied=plan.get('total_units'), unit='units',
                                       reference=obs.get('value'), difference=delta, reference_evidence=obs,
                                       status='reference_difference', reason='Check official plan edition and scope.'))
    products = {row['type_id']: row for row in plan.get('products') or []}
    market = comparisons.get('market') or {}
    prototypes = (market.get('reviewed_supply') or {}).get('prototypes') or []
    for row in scenario.get('price_rows') or []:
        product = products.get(row.get('type_id')) or {}
        area = decimal(product.get('private_m2'))
        references = []
        if area is not None and area > 0:
            for prototype in prototypes:
                for model in prototype.get('models') or []:
                    price = model.get('max_advertised_price_krw')
                    if decimal(model.get('exclusive_m2')) == area and type(price) is int and price > 0:
                        references.append(dict(value=price, unit='KRW_per_dwelling',
                                               basis='maximum_advertised_price', source=prototype['source'],
                                               model_key=model.get('key'), vat_basis='unknown'))
        result.append(dict(field='sale_price', row_id=row.get('row_id'), applied=row.get('price_krw'),
                           unit='KRW_per_dwelling', applied_evidence=base_evidence.get('general_sale'),
                           references=references[:5], status='reference_only' if references else 'insufficient_evidence',
                           reason='Reference notice maxima are neither actual contract prices nor demand forecasts.'))
    result.append(dict(field='finance_cost', applied_evidence=request.get('finance', {}).get('loan'),
                       status='review_required', reason='Interest effects require eligible balance, period and rate basis.'))
    if construction_scope.get('includes_finance') is not False or cost_evidence.get('vat_basis') not in ('included', 'excluded'):
        result.append(dict(field='construction_semantics', status='review_required',
                           applied_evidence=cost_evidence, semantic_scope=construction_scope,
                           reason='Confirm area, VAT and separation of finance costs.'))
    return result


def research_items(view, conflicts, findings, metrics, target_metric):
    result = view.get('result') if view.get('calculation_state') == 'current' else None
    result = result or {}
    by_input = defaultdict(set)
    reasons = defaultdict(set)
    for metric, detail in (result.get('unavailable_metrics') or {}).items():
        if metrics.get(metric) is not None or not isinstance(detail, dict):
            continue
        for field in detail.get('missing_inputs') or []:
            if isinstance(field, str):
                by_input[field].add(metric)
                if detail.get('reason'):
                    reasons[field].add(detail['reason'])
    priorities = [dict(field=field, affected_metrics=sorted(affected),
                       priority='P1' if affected & (CORE | {target_metric}) else 'P2',
                       reasons=sorted(reasons[field]), state='unconfirmed',
                       limitation='All other required inputs must also be available.')
                  for field, affected in sorted(by_input.items())]
    # The engine's global missing list is not a per-metric dependency graph.
    for field in result.get('missing_inputs') or []:
        if isinstance(field, str) and field not in by_input:
            priorities.append(dict(field=field, affected_metrics=[], priority='P2',
                                   reasons=[result.get('reason') or 'missing_input'], state='unconfirmed',
                                   limitation='Metric-specific dependency not returned by the current engine.'))
    for conflict in conflicts:
        priorities.append(dict(field=conflict.get('field') or 'project_identity',
                               affected_metrics=[], priority='P1', state='unconfirmed',
                               reasons=[conflict.get('reason')], evidence=conflict))
    # Alias existing findings to the engine's recorded input names only.
    # This is not a separate metric dependency table or a promise of resolution.
    input_aliases = {
        'construction_cost': ('construction', 'construction.vat_basis'),
        'construction_semantics': ('construction', 'construction.vat_basis', 'semantic_scope'),
        'sale_price': ('general_sale', 'general_sale.vat_basis'),
    }
    for finding in findings:
        if finding['status'] in ('insufficient_evidence', 'comparison_basis_unconfirmed', 'review_required',
                                 'reference_difference'):
            aliases = input_aliases.get(finding['field'], ())
            related = sorted(field for field in aliases if field in by_input)
            affected = sorted({metric for field in related for metric in by_input[field]})
            priorities.append(dict(field=finding['field'], row_id=finding.get('row_id'),
                                   affected_metrics=affected, related_missing_inputs=related,
                                   priority='P3', state='unconfirmed', reasons=[finding['reason']],
                                   evidence=finding,
                                   limitation='Related existing engine gaps; this evidence check alone does not resolve them.'))
    if not metrics:
        priorities.append(dict(field='current_calculation', affected_metrics=[], priority='P1',
                               state='unconfirmed', reasons=['eligible_current_run_required']))
    return sorted(priorities, key=lambda item: (item['priority'], item['field'], item.get('row_id') or ''))


def target_condition(rule, metrics, binding, origin):
    metric, op, threshold = target(rule)
    raw = metrics.get(metric)
    actual = None
    if raw is not None:
        try:
            actual = (Fraction(integer(raw['numerator']), integer(raw['denominator']))
                      if metric in RATIOS else integer(raw))
        except (SessionError, KeyError, TypeError, ZeroDivisionError):
            pass
    met = None if actual is None else actual >= threshold if op == '>=' else actual <= threshold
    return dict(metric=metric, operator=op, value=exact(threshold), current=raw, unit=unit(metric),
                status='unconfirmed' if met is None else 'met' if met else 'unmet',
                origin=origin, binding=binding)


def attempt(fn):
    try:
        return fn()
    except SessionError as error:
        # Stale sessions must abort the whole diagnosis rather than mix results.
        if error.code == 'risk_baseline_changed':
            raise
        return dict(status='blocked', reason=error.code)


def analysis_state(item):
    """Normalize existing engine outcomes without treating infeasibility as failure."""
    if 'result' not in item:
        status = item.get('status')
        if status in ('solved', 'all_feasible', 'infeasible'):
            return 'supported'
        if status in ('running', 'incomplete', 'calculating'):
            return 'partial'
        return 'blocked'
    reply = item['result']
    if item.get('kind') == 'construction_cost':
        result = reply.get('result') or {}
        if result.get('state') == 'calculated':
            return ('partial' if set(result.get('metric_reasons') or {}) & (CORE | GOALS)
                    else 'supported')
        return 'partial' if result.get('state') == 'calculating' else 'blocked'
    points = reply.get('points') or []
    if any(point.get('state') == 'calculated' for point in points):
        return ('supported' if all(point.get('state') == 'calculated' and
                    not any(isinstance(metric, dict) and metric.get('reason')
                            for metric in (point.get('metrics') or {}).values())
                    for point in points) else 'partial')
    return 'partial' if reply.get('state') == 'calculating' else 'blocked'


def diagnosis_status(metrics, comparisons, conflicts, limitations, sensitivity, reversals, intent, rule):
    """Assess the implemented, selected scope; pending producers remain explicit."""
    selected = [item for item in sensitivity if item.get('kind') not in ('interest_rate', 'schedule')
                and (item.get('kind') != 'sale_price' or intent.get('sale_price_krw') is not None)]
    selected += [item for item in reversals if not (
        item.get('variable') == 'sale_price_krw' and item.get('reason') == 'price_row_not_unique'
        and intent.get('price_row_id') is None)]
    usable_metrics = any(value is not None for value in metrics.values())
    usable_evidence = bool(conflicts) or any(
        (item.get('evidence') or item).get('classification') in
        ('direct_contract_evidence', 'supported_benchmark', 'reference_only')
        or item.get('state') in ('available', 'partial')
        for item in comparisons.values())
    if not usable_metrics:
        return 'partial' if usable_evidence else 'blocked'
    if (limitations or not usable_evidence
            or any(metrics.get(name) is None for name in CORE | {rule['metric']})
            or not selected or any(analysis_state(item) != 'supported' for item in selected)):
        return 'partial'
    return 'supported'


def reverse_search(reverse, baseline, context, variable, row_index, current, rule):
    value = decimal(current)
    if value is None or value <= 0:
        return dict(status='blocked', reason='baseline_variable_unavailable')
    center = int(value)
    step = max(1, center // 10)
    lower = max(0, center - 5 * step)
    # Preserve the complete finite grid, and its exact bounds in the response.
    upper = lower + 15 * step
    if upper >= 10**16:
        return dict(status='blocked', reason='grid_outside_wire_integer_range')
    terms = dict(variable=variable, price_row=row_index, lower=str(lower), upper=str(upper),
                 step=str(step), targets=[rule])
    op = dict(baseline=baseline, operation_id=operation_id(baseline, 'reverse', terms))
    reply = attempt(lambda: reverse.dispatch(baseline['session_id'], 'run', dict(op, **terms)))
    return dict(variable=variable, baseline_value=current, search=terms,
                scope='finite_grid_only', status=reply.get('status'),
                reason=reply.get('reason'), best=reply.get('best'),
                baseline_impact=reply.get('baseline_impact'), candidate=reply.get('candidate'),
                regions=reply.get('regions'), operation=op,
                approval=dict(op, candidate_hash=reply['candidate_hash']) if reply.get('candidate_hash') else None)


def diagnose(reverse, context, envelope, request_id, intent, *, shared_comparisons=None):
    if set(intent) - {'path', 'goal', 'price_row_id', 'sale_price_krw'}:
        raise SessionError('ax_invalid_diagnose_input')
    row_id, scenario_price = intent.get('price_row_id'), intent.get('sale_price_krw')
    if row_id is not None and (not isinstance(row_id, str) or not row_id or len(row_id) > 128):
        raise SessionError('ax_invalid_diagnose_input')
    if scenario_price is not None and (row_id is None or integer(scenario_price) < 0):
        raise SessionError('ax_invalid_diagnose_input')
    rule = intent.get('goal')
    if rule is not None:
        metric, _, _ = target(rule)
        if metric not in GOALS:
            raise SessionError('ax_unsupported_diagnose_goal', 422)
    else:
        rule = dict(metric=COVERAGE, op='>=', value=dict(numerator='1', denominator='1'))
    view = envelope['view']
    project = (view.get('source') or {}).get('project_review') or {}
    binding = dict(session_id=envelope['session_id'], event_version=envelope['event_version'],
                   revision=view.get('revision'), source_snapshot=view.get('snapshot_id'),
                   site_id=view['request']['plan']['site_id'])
    conflicts = observation_conflicts(project.get('observations') or [], FIELDS)
    if project.get('identity_conflict'):
        conflicts.append(dict(status='conflicting', reason='project_identity_conflict'))
    for link in (project.get('identification') or {}).get('relationships') or []:
        if link.get('status') in ('conflicting', 'ambiguous'):
            conflicts.append(dict(status=link['status'], reason='identity_relationship', source=link))
    comparisons, limitations = {}, []
    if shared_comparisons is not None:
        comparisons, limitations = shared_comparisons
        limitations = list(limitations)
    elif not project.get('identity_conflict'):
        for purposes in ({'construction_cost', 'construction_duration', 'development_scale'}, {'market'}):
            try:
                comparisons.update(collect(view, purposes))
            except Exception:
                limitations.append(dict(reason='comparison_retrieval_failed', purposes=sorted(purposes)))
    findings = assumptions(view, comparisons, project)
    try:
        context = reverse.baseline(envelope['session_id'])
    except SessionError as error:
        if error.code != 'risk_baseline_not_calculable':
            raise
        context = None
        limitations.append(dict(reason=error.code))
    metrics, sensitivity, reversals = {}, [], []
    if context:
        baseline = json.loads(json.dumps(context['baseline']))
        if baseline['event_version'] != envelope['event_version']:
            raise SessionError('risk_baseline_changed', 409)
        binding['run'] = baseline
        metrics = context['current']['metrics']
        store = reverse.store
        if metrics.get('cost_before_finance') is not None:
            terms = dict(version='fixed-stress-1', mode='cost_only', construction_increase_percent=10,
                         receipt_delay_months=0, sales_start={}, streams=[], financing_fixed=True)
            sensitivity.append(dict(kind='construction_cost', terms=terms,
                                    result=attempt(lambda: store.run_fixed_stress(
                                        baseline, operation_id(baseline, 'auto-stress', terms), terms,
                                        automatic=True)),
                                    assumption_origin='ax_default_scenario', user_confirmed=False,
                                    scope='hypothetical_cost_shock_financing_held_fixed'))
        else:
            sensitivity.append(dict(kind='construction_cost', status='blocked', reason='construction_cost_unavailable'))
        rows = [(i, row) for i, row in enumerate(context['rows']) if row.get('id')
                and type(row.get('units')) is int and row['units'] > 0
                and decimal(row.get('value')) is not None and decimal(row['value']) > 0]
        chosen = [(i, row) for i, row in rows if row['id'] == row_id] if row_id else rows
        if scenario_price is not None and len(chosen) == 1:
            _, row = chosen[0]
            terms = dict(row_id=row['id'], values=[integer(scenario_price)])
            sensitivity.append(dict(kind='sale_price', terms=terms,
                                    result=attempt(lambda: store.run_risk(
                                        baseline, operation_id(baseline, 'price', terms), 'sale_price',
                                        terms['values'], row_id=row['id'])),
                                    scope='explicit_single_row_scenario_other_prices_fixed'))
        else:
            sensitivity.append(dict(kind='sale_price', status='blocked',
                                    reason='explicit_comparable_price_scenario_required' if scenario_price is None
                                    else 'price_row_not_unique'))
        if metrics.get(rule['metric']) is not None:
            if len(chosen) == 1:
                index, row = chosen[0]
                reversal = reverse_search(reverse, baseline, context, 'sale_price_krw', index, row['value'], rule)
                reversal['row_id'] = row['id']
                reversals.append(reversal)
            else:
                reversals.append(dict(variable='sale_price_krw', status='blocked', reason='price_row_not_unique'))
            for variable, value in context['variables'].items():
                reversals.append(reverse_search(reverse, baseline, context, variable, 0, value, rule))
        else:
            reversals.append(dict(status='blocked', reason='goal_metric_unavailable', metric=rule['metric']))
    else:
        sensitivity.append(dict(status='blocked', reason='eligible_current_run_required'))
        reversals.append(dict(status='blocked', reason='eligible_current_run_required'))
    # #411 owns the schedule and rate producer. Do not calculate these by
    # changing the annual-rate metadata, or manufacture a monthly schedule.
    sensitivity.extend(dict(kind=kind, status='unsupported', reason='ax411_producer_not_connected')
                       for kind in ('interest_rate', 'schedule'))
    priorities = research_items(view, conflicts, findings, metrics, rule['metric'])
    conditions = [target_condition(rule, metrics, binding,
                                   'user_goal' if 'goal' in intent else 'direct_cost_coverage_not_bid_approval')]
    conditions.extend(dict(field=item['field'], row_id=item.get('row_id'), status='unconfirmed',
                           reason=item['reasons'], affected_metrics=item['affected_metrics'],
                           evidence=item.get('evidence'), related_missing_inputs=item.get('related_missing_inputs', []),
                           binding=binding) for item in priorities)
    status = diagnosis_status(metrics, comparisons, conflicts, limitations, sensitivity, reversals, intent, rule)
    for item in sensitivity + reversals:
        item['analysis_status'] = ('unsupported' if item.get('status') == 'unsupported' else analysis_state(item))
    return dict(path='diagnose', status=status, status_scope='implemented_selected_analyses',
                operation_id=request_id, binding=binding,
                baseline_metrics=metrics, assumption_findings=findings, conflicts=conflicts,
                sensitivity_results=sensitivity, reverse_results=reversals,
                research_priorities=priorities, review_conditions=conditions,
                limitations=limitations + [
                    'Current session observations only; no fresh disclosure search or automatic adoption.',
                    'Price sensitivity requires an explicit row and price; notice maxima are reference only.',
                    'Grid boundaries are not global extrema; no overall profit, IRR or bid approval.',
                    'AX-411 schedule/rate producer and AX-403 additional dependency coverage are pending.'
                ])
