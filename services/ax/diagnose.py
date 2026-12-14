"""Read-only AX-06 diagnosis over the current review and existing analysis engines."""
from collections import defaultdict
from decimal import Decimal
from fractions import Fraction
import json

from services.x1_consumer.p33 import exact, integer, target
from services.x1_consumer.sessions import SessionError

from .association import association_burden, scenario_rows
from .comparables import collect
from .evidence import observation_conflicts
from .economics import decimal, produce, validate_intent, pf_reference, macro_reference, attempt, fixed_value_checks
from .standard_economics import POLICY, standard_produce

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


def unit(metric):
    return 'ratio' if metric in RATIOS else 'KRW'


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


def research_items(view, conflicts, findings, metrics, target_metrics):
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
                       priority='P1' if affected & (CORE | target_metrics) else 'P2',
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


def analysis_state(item):
    """Normalize existing engine outcomes without treating infeasibility as failure."""
    if item.get('analysis_status') in ('supported', 'partial', 'blocked'):
        return item['analysis_status']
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


def diagnosis_status(metrics, comparisons, conflicts, limitations, sensitivity, reversals, intent, target_metrics):
    """Assess the implemented, selected scope; pending producers remain explicit."""
    selected = [item for item in sensitivity if item.get('terms') is not None
                or item.get('kind') == 'construction_cost'
                or (item.get('kind') == 'sale_price' and intent.get('sale_price_krw') is not None)]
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
            or any(metrics.get(name) is None for name in CORE | target_metrics)
            or not selected or any(analysis_state(item) != 'supported' for item in selected)):
        return 'partial'
    return 'supported'


def diagnose(reverse, context, envelope, request_id, intent, *, shared_comparisons=None, shared_pf=None, shared_macro=None, allow_approval=True,
             standard_review=False, standard_baseline=None):
    rules = validate_intent(intent)
    if standard_review and (intent != {'path': 'diagnose'} or allow_approval or standard_baseline is None):
        raise SessionError('ax_invalid_standard_review_policy')
    target_metrics = {rule['metric'] for rule in rules}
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
    detached = standard_baseline is not None and standard_baseline.provenance['origin'] == 'detached_report'
    if detached:
        standard_baseline.check_binding(reverse.store, envelope)
    if detached and standard_baseline.provenance.get('report_basis') == 'expected_report':
        view = standard_baseline.view
    findings = assumptions(view, comparisons, project)
    if standard_review or detached:
        context = standard_baseline.analysis
        binding['report_baseline'] = standard_baseline.reference
    else:
        try:
            context = reverse.baseline(envelope['session_id'])
        except SessionError as error:
            if error.code != 'risk_baseline_not_calculable':
                raise
            context = None
            limitations.append(dict(reason=error.code))
    metrics, sensitivity, reversals = {}, [], []
    fixed_checks = fixed_value_checks(view, intent.get('fixed_values', {}))
    if context:
        if not standard_review and not detached:
            baseline = json.loads(json.dumps(context['baseline']))
            if baseline['event_version'] != envelope['event_version']:
                raise SessionError('risk_baseline_changed', 409)
            binding['run'] = baseline
        metrics = context['current']['metrics']
        produced = (standard_produce(reverse, dict(envelope, view=standard_baseline.view), context)
                    if standard_review else
                    produce(reverse, dict(envelope, view=standard_baseline.view) if detached else envelope,
                            context, intent, rules, allow_approval=allow_approval and not detached,
                            detached_baseline=standard_baseline.reference if detached else None))
        fixed_checks = produced.get('fixed_value_checks', [])
        sensitivity, reversals = produced['sensitivity'], produced['reversals']
    else:
        sensitivity.append(dict(status='blocked', reason='eligible_current_run_required'))
        if standard_review:
            reason = standard_baseline.provenance['analysis_reason'] or 'risk_baseline_not_calculable'
            sensitivity[0]['reason'] = reason
            reversals.extend(dict(kind=kind, status='blocked', reason=reason,
                                  assumption_origin=POLICY, **detail)
                             for kind, detail in (
                                 ('construction_cost', dict(reference_goal=COVERAGE)),
                                 ('sale_price_level', dict(source_scenario='construction_cost')),
                                 ('sale_price_level', dict(source_scenario='finance_cost'))))
        elif rules:
            reversals.append(dict(status='blocked', reason='eligible_current_run_required'))
    priorities = research_items(view, conflicts, findings, metrics, target_metrics)
    metric_result = (standard_baseline.result if standard_review or detached else
                     view.get('result') if view.get('calculation_state') == 'current' else None)
    gaps = (metric_result or {}).get('unavailable_metrics') or {}
    metric_gaps = []
    for name, detail in sorted(gaps.items()):
        if not isinstance(detail, dict):
            continue
        reason = detail.get('reason')
        category = ('scope_excluded' if reason == 'finance_cost_excluded' else
                    'range_only' if reason == 'finance_cost_range_only' else
                    'scope_or_meaning_unresolved' if reason in ('finance_cost_scope_unresolved',
                        'semantic_classification_required', 'semantic_scope_unverified', 'refundability_unresolved',
                        'finance_inclusive_cost_unsupported', 'refundable_amount_unsupported') else
                    'unsupported_calculation' if reason == 'financing_cost_requires_debt_schedule' else
                    'invalid_denominator' if reason == 'nonpositive_construction_cost' else
                    'missing_input' if detail.get('missing_inputs') else 'unclassified_engine_reason')
        metric_gaps.append(dict(metric=name, reason=reason, category=category,
                                missing_inputs=detail.get('missing_inputs', [])))
    # These are the current engine's recorded reasons, not a new dependency graph.
    # #403 may later supply more granular input recovery evidence.
    for item in sensitivity:
        if item.get('kind') in ('interest_rate', 'schedule') and item.get('status') == 'blocked':
            priorities.append(dict(field=item['kind'], affected_metrics=[], priority='P2', state='unconfirmed',
                                   reasons=[item.get('reason')], limitation='Conditional analysis requires eligible inputs.'))
    conditions = [target_condition(rule, metrics, binding, 'user_goal') for rule in rules]
    conditions.extend(dict(item, binding=binding, origin='user_fixed_value') for item in fixed_checks)
    conditions.extend(dict(field=item['field'], row_id=item.get('row_id'), status='unconfirmed',
                           reason=item['reasons'], affected_metrics=item['affected_metrics'],
                           evidence=item.get('evidence'), related_missing_inputs=item.get('related_missing_inputs', []),
                           binding=binding) for item in priorities)
    status = diagnosis_status(metrics, comparisons, conflicts, limitations, sensitivity, reversals, intent, target_metrics)
    for item in sensitivity + reversals:
        item['analysis_status'] = ('unsupported' if item.get('status') == 'unsupported' else analysis_state(item))
    # Reuse completed scenario comparisons and preserve their exact producer reference.
    for index, item in enumerate(sensitivity):
        item['association_burden'] = association_burden(
            scenario_rows(item) if not project.get('identity_conflict') else [],
            baseline_binding=binding, alternative_ref=dict(section='sensitivity_results', index=index,
                candidate_input_hash=item.get('candidate_input_hash') or
                    ((item.get('candidate') or {}).get('binding') or {}).get('input_hash'),
                risk_run=next((point.get('run') for point in (item.get('result') or {}).get('points') or []
                               if point.get('state') == 'calculated'), None)),
            scope=item.get('scope'), terms=item.get('terms'), fixed_conditions=item.get('fixed_conditions'),
            assumptions=intent.get('association_assumptions'))
    for index, item in enumerate(reversals):
        item['association_burden'] = association_burden(
            scenario_rows(item) if not project.get('identity_conflict') else [],
            baseline_binding=binding, alternative_ref=dict(section='reverse_results', index=index,
                candidate_input_hash=item.get('candidate_input_hash') or
                ((item.get('candidate') or {}).get('binding') or {}).get('input_hash')),
            scope=item.get('scope') or 'existing_p33_candidate_comparison', terms=item.get('terms') or item.get('search'),
            fixed_conditions=item.get('fixed_conditions'), assumptions=intent.get('association_assumptions'))
    pf = shared_pf
    if pf is None:
        try:
            pf = (dict(status='unavailable', reason='project_identity_conflict') if project.get('identity_conflict')
                  else pf_reference(project.get('catalog_id')))
        except Exception:
            pf = dict(status='unavailable', reason='pf_retrieval_failed')
    macro = shared_macro
    if macro is None:
        try:
            macro = macro_reference()
        except Exception:
            macro = dict(status='unavailable', reason='macro_retrieval_failed',
                         scope='national_reference_only', applied_to_finance=False)
    return dict(path='diagnose', status=status, status_scope='implemented_selected_analyses',
                fixed_conditions=sorted(set(intent.get('fixed', [])) | set(intent.get('fixed_values', {}))),
                fixed_value_checks=fixed_checks, user_goals=rules,
                explicit_economic_analysis=bool(rules or intent.get('alternatives') or set(intent) & {
                    'sale_price_krw', 'construction_total_krw', 'construction_rate_krw_m2'}),
                reference_policy=POLICY if standard_review else None,
                rate_references=dict(pf=pf, macro=macro),
                operation_id=request_id, binding=binding,
                baseline_metrics=metrics, assumption_findings=findings, conflicts=conflicts,
                sensitivity_results=sensitivity, reverse_results=reversals,
                research_priorities=priorities, metric_gaps=metric_gaps, review_conditions=conditions,
                limitations=limitations + [
                    'Current session observations only; no fresh disclosure search or automatic adoption.',
                    ('Standard default: cost, financing amount and schedule shocks; price compensation uses all eligible general-sale rows. No inferred rate elasticity.'
                     if standard_review else 'Default price shock is single-row and hypothetical; notice maxima are reference only.'),
                    'Grid boundaries are not global extrema; no overall profit, IRR or bid approval.',
                    'Rate and schedule alternatives are conditional previews; no actual PF balance or contract is inferred.'
                ])
