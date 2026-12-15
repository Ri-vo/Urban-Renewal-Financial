"""Bounded composite execution and continuation over the existing executors."""
from hashlib import sha256
from time import monotonic
from uuid import uuid4

from services.x1_consumer.sessions import SessionError

from .association import scenario_rows
from .candidate_economics import analyze_candidate
from .diagnose import diagnose
from .documents import document
from .economics import fixed_value_checks, goal_checks, validate_intent
from .evidence import EVIDENCE_FIELDS, MARKET_FIELDS
from .interpretation import interpret_composite
from .preliminary import comparable_workflow, comparison_result, preliminary_workflow
from .query import (TIME_BUDGET, decompose, has_explicit_economic_condition,
                    resolve_clarification, route_queries, structured_queries, structured_route)
from .review import DETAIL_TABLES, compare_development_finance, economic_scenarios, select_report, task_tables, update_composite_review

from .workflow import ECONOMIC_INPUTS

EVIDENCE = set(EVIDENCE_FIELDS) | MARKET_FIELDS
PRICE_CLARIFICATIONS = {
    'ax_price_row_ambiguous': '검토할 주택형과 층을 지정해 주세요.',
    'ax_price_row_not_found': '현재 검토에 있는 주택형과 층을 지정해 주세요.',
    'ax_housing_type_required': '검토할 주택형을 알려 주세요.',
    'ax_ambiguous_request': '이 작업에서 확인하려는 조건을 지정해 주세요.',
}


def candidate_for(item, results, prior):
    dependencies = [results[qid] for qid in item['depends_on']]
    if dependencies:
        if len(dependencies) != 1:
            return None, 'dependency_binding_not_supported'
        predecessor = dependencies[0]
        if predecessor['status'] not in ('supported', 'partial'):
            return None, 'dependency_unavailable'
        if predecessor.get('path') != 'preliminary':
            return None, 'dependency_binding_not_supported'
        return predecessor['result'], None
    if prior is None:
        return None, 'candidate_reference_required'
    return prior['candidate'], None


def alternative_options(alternatives):
    return [(result, field, row, result.get('selected_alternative_ref') or dict(
                operation=result.get('operation_id') or result.get('operation'),
                field=field, index=index))
            for result in alternatives for field, index, row in economic_scenarios(result)]


def alternative_state(prior, changed, *, resuming=False):
    """Keep a bounded result group; a failed change is not an implicit selection."""
    previous = prior or {}
    alternatives = list(previous.get('alternatives', []))
    active = previous.get('active_alternative_ref')
    failure = previous.get('alternative_failure')
    # During clarification, retain independent successes of this request only.
    # A previously unresolved request must not grow the old alternative group.
    fresh = resuming and any(item.get('result') in alternatives
                             for item in previous.get('results', {}).values()
                             if item['status'] in ('supported', 'partial'))
    for item in changed:
        result = item.get('result') or {}
        eligible = item['status'] in ('supported', 'partial')
        if eligible and (result.get('snapshot') or
                item.get('path') == 'preliminary' and result.get('candidate_request')):
            alternatives, active, failure, fresh = [], None, None, False
        elif result.get('reused_alternative'):
            selected = result.get('selected_alternative_ref')
            if eligible and any(ref == selected for _, _, _, ref in alternative_options(alternatives)):
                active, failure = selected, None
        elif eligible and item.get('path') in ('diagnose', 'adjust') and economic_scenarios(result):
            if not fresh:
                alternatives, fresh = [], True
            alternatives.append(result)
            options = alternative_options(alternatives)
            current_options = alternative_options([result]) if resuming else options
            active = current_options[0][3] if len(current_options) == 1 else None
            failure = None
        elif eligible and result.get('operation') == 'economic_search':
            # Standalone search candidates are not legacy sensitivity/reverse alternatives.
            # Do not let a later implicit reference select an earlier alternative.
            alternatives, active, failure, fresh = [], None, None, False
        elif item.get('economic_change_requested'):
            # Retain prior evidence for an explicit re-selection, but never
            # interpret it as the result of the failed or pending new request.
            active = None
            failure = dict(query_id=item['query_id'], status=item['status'],
                           reason=item.get('reason') or 'eligible_replacement_unavailable')
    return alternatives, active, failure


def execute_task(store, envelope, child_id, intent, item, results, prior, execute_intent,
                 report_candidates, report_baselines, changed, *, resuming=False, deadline=None,
                 management_service=None):
    previous_review = (prior or {}).get('review')
    current_review = next((task['result'] for task in reversed(changed)
                           if task['status'] in ('supported', 'partial')
                           and task.get('result', {}).get('snapshot')), previous_review)
    path = intent['path']
    baseline = report_baselines[-1] if report_baselines else (prior or {}).get('report_baseline')
    expected = bool(current_review and baseline and baseline.reference.get('report_basis') == 'expected_report')
    if 'association_assumptions' in intent:
        raise SessionError('ax_association_assumptions_require_structured_confirmation', 422)
    if path in ('discover', 'compare_projects', 'reassess', 'precedents', 'exception_alternative'):
        return execute_intent(store, envelope, child_id, intent, from_message=True,
                              deadline=deadline, management_service=management_service)
    if path == 'document':
        if item['depends_on'] and any(
                results[qid]['status'] not in ('supported', 'partial')
                or not results[qid].get('result', {}).get('snapshot') for qid in item['depends_on']):
            return dict(status='blocked', reason='dependency_unavailable')
        # Consume only existing eligible review and compatible explicit task outputs.
        retained = update_composite_review(envelope['view'], previous_review, changed)
        return document(envelope, retained, child_id, intent)
    scope = intent.pop('result_scope', None)
    if scope == 'alternative':
        dependencies = item['depends_on']
        alternatives, active, failure = alternative_state(prior, changed, resuming=resuming)
        index = intent.pop('alternative_index', None)
        if dependencies:
            alternatives = [results[qid]['result'] for qid in dependencies
                            if results[qid]['status'] in ('partial', 'supported')
                            and economic_scenarios(results[qid].get('result', {}))]
            if len(dependencies) != 1 or not alternatives:
                return dict(status='blocked', reason='dependency_unavailable')
            active = None
        elif index is None and failure:
            return dict(status='blocked', reason='economic_alternative_change_unresolved',
                        previous_change=failure)
        elif index is not None and changed:
            # The model saw the prior context's numbering, not a newly replaced
            # group. Same-request new results must use their dependency reference.
            old_refs = [ref for _, _, _, ref in alternative_options((prior or {}).get('alternatives', []))]
            new_refs = [ref for _, _, _, ref in alternative_options(alternatives)]
            if old_refs != new_refs:
                return dict(status='blocked', reason='candidate_reference_unavailable')
        options = alternative_options(alternatives)
        if not options:
            return dict(status='blocked', reason='candidate_reference_required')
        if index is not None and not 1 <= index <= len(options):
            return dict(status='blocked', reason='candidate_reference_unavailable')
        if index is None and active is not None:
            index = next((i for i, option in enumerate(options, 1) if option[3] == active), None)
            if index is None:
                return dict(status='blocked', reason='candidate_reference_unavailable')
            implicit_selection = True
        else:
            implicit_selection = index is None
        if index is None and len(options) != 1:
            return dict(status='needs_clarification', reason='economic_alternative_ambiguous',
                        clarification='다시 검토할 대안의 변경조건을 지정해 주세요.')
        retained, field, scenario, alternative_ref = options[(index or 1) - 1]
        rules = validate_intent(intent)
        requested = set(intent) - {'path', 'goal', 'goals', 'fixed', 'fixed_values'}
        fixed = set(intent.get('fixed', []))
        retained_values = {check['field']: check.get('expected')
                           for check in retained.get('fixed_value_checks', []) if check['status'] == 'met'}
        if (requested or fixed - set(retained.get('fixed_conditions') or [])
                or any(retained_values.get(key) != value for key, value in intent.get('fixed_values', {}).items())):
            return dict(status='blocked', reason='alternative_conditions_not_bound')
        metrics = {row['metric']: row['alternative'] for row in scenario_rows(scenario)
                   if not row.get('reason') and row.get('alternative') is not None}
        points = (scenario.get('result') or {}).get('points') or []
        if len(points) == 1:
            metrics.update({key: row['alternative'] for key, row in (points[0].get('metrics') or {}).items()
                            if 'alternative' in row and not row.get('reason')})
        return dict(path='diagnose', operation_id=child_id, status=scenario.get('analysis_status') or scenario['status'],
                    binding=retained['binding'], reused_alternative=True,
                    selected_alternative=not implicit_selection or bool(dependencies),
                    selected_alternative_ref=alternative_ref,
                    explicit_economic_analysis=retained.get('explicit_economic_analysis'),
                    user_goals=retained.get('user_goals'),
                    **{field: [{key: value for key, value in scenario.items() if key != 'approval'}]},
                    goal_checks=goal_checks(rules, metrics),
                    fixed_conditions=retained.get('fixed_conditions'),
                    fixed_value_checks=retained.get('fixed_value_checks', []))
    if item['depends_on'] and ((path == 'review' and scope == 'previous_report') or (
            path in ('diagnose', 'adjust') and scope is None and all(
                results[qid].get('result', {}).get('snapshot') for qid in item['depends_on']))):
        if any(results[qid]['status'] not in ('supported', 'partial') for qid in item['depends_on']):
            return dict(status='blocked', reason='dependency_unavailable')
    elif item['depends_on'] or scope == 'candidate':
        if path != 'diagnose' or scope not in (None, 'candidate'):
            return dict(status='unsupported', reason='dependency_binding_not_supported')
        candidate, reason = candidate_for(item, results, prior)
        if candidate is None:
            return dict(status='blocked', reason=reason or 'candidate_reference_unavailable')
        return analyze_candidate(envelope, child_id, candidate, intent)
    if path in ('adjust', 'diagnose') and intent.get('fixed_values'):
        if expected:
            baseline.check_binding(store, envelope)
        checks = fixed_value_checks(baseline.view if expected else envelope['view'], intent['fixed_values'])
        if any(check['status'] != 'met' for check in checks):
            return dict(path=path, status='blocked', fixed_value_checks=checks,
                        reason=('fixed_conditions_conflicting' if any(check['status'] == 'unmet' for check in checks)
                                else 'fixed_conditions_missing'))
    if path == 'review' and scope == 'previous_task':
        reference = (prior or {}).get('results', {}).get(intent['reference_query_id'], {})
        if not reference.get('result') or 'referenced_result' in reference['result']:
            return dict(status='blocked', reason='task_result_reference_unavailable')
        return dict(path='review', status='supported', operation_id=child_id,
                    reference_query_id=reference['query_id'], referenced_result=reference['result'])
    if path == 'evidence':
        catalog = ((envelope['view'].get('source') or {}).get('project_review') or {}).get('catalog_id')
        if not catalog:
            return dict(status='blocked', reason='catalog_id_missing')
        intent['catalog_id'] = catalog
    if path == 'review' and scope == 'previous_report':
        selected_review = update_composite_review(envelope['view'], previous_review, changed)
        if not selected_review:
            return dict(status='blocked', reason='review_reference_unavailable')
        selection = select_report(selected_review['report'], section_ids=intent.get('section_ids', []),
                                  table_ids=intent.get('table_ids', []), row_number=intent.get('row_number'))
        updates = selected_review.get('section_updates', {})
        retained_tables = {table_id for section in selection['sections'] if updates.get(section['id'], {}).get('stale')
                           for table_id in section['table_ids']}
        if retained_tables:
            selection['tables'] = [dict(table, rows=[dict(row, stale=True) for row in table['rows']])
                                   if table['id'] in retained_tables else table for table in selection['tables']]
        return dict(path='review', status='supported', operation_id=child_id, report=selection,
                    snapshot_hash=selected_review['snapshot']['snapshot_hash'],
                    section_updates={section['id']: updates[section['id']]
                                     for section in selection['sections']
                                     if section['id'] in updates})
    if 'section_ids' in intent or 'table_ids' in intent:
        return dict(status='unsupported', reason='report_selection_requires_previous_report')
    if path == 'review':
        return execute_intent(store, envelope, child_id, intent, from_message=True,
                              report_candidates=report_candidates, report_baselines=report_baselines)
    if (path == 'comparables' and expected and 'construction_cost' in intent.get('purposes', [])
            and 'cohort_filters' not in intent):
        baseline.check_binding(store, envelope)
        result = comparable_workflow(store.reverse, None, dict(envelope, view=baseline.view), child_id, intent)
        baseline.check_binding(store, envelope)
        return result
    if path == 'preliminary' and expected:
        baseline.check_binding(store, envelope)
        result = preliminary_workflow(store.reverse, None, dict(envelope, view=baseline.view), child_id, intent,
                                      report_baseline=baseline)
        baseline.check_binding(store, envelope)
        result['report_baseline_reference'] = baseline.reference
        result['report_candidate_economics'] = compare_development_finance(
            baseline.view, result, current_review['snapshot']['sections']['economics'])
        return result
    if path in ('adjust', 'diagnose') and 'economic_search' in intent:
        from .economic_search import run_economic_search
        use_baseline = baseline if current_review else None
        if use_baseline is not None and use_baseline.view is None:
            return dict(status='blocked', reason=use_baseline.provenance['reason'] or 'eligible_current_run_required')
        result = run_economic_search(
            store.reverse, envelope, child_id, dict(intent, path='diagnose'),
            deadline=deadline, standard_baseline=use_baseline,
        )
        return dict(result, path=path)
    if current_review and path in ('adjust', 'diagnose'):
        sections = current_review['snapshot']['sections']
        # Preserve the registered legacy inverse workflow when its dedicated input is used.
        if path == 'diagnose' or set(intent) & ECONOMIC_INPUTS:
            if baseline is not None and baseline.view is None:
                return dict(status='blocked', reason=baseline.provenance['reason'] or 'eligible_current_run_required')
            result = diagnose(store.reverse, None, envelope, child_id, dict(intent, path='diagnose'),
                              standard_baseline=baseline,
                              shared_comparisons=(sections['comparisons'], []), shared_pf=sections['pf'],
                              shared_macro=sections.get('macro'))
            if baseline:
                baseline.check_binding(store, envelope)
            return dict(result, path=path)
        if baseline and baseline.reference['origin'] == 'detached_report':
            return dict(status='blocked', reason='eligible_registered_run_required')
    return execute_intent(store, envelope, child_id, intent, from_message=True)


def route_context(prior):
    if not prior:
        return {}
    snapshot = (prior['review'] or {}).get('snapshot') or {}
    tables = (prior['review'] or {}).get('report', {}).get('tables', [])
    return dict(
        retained_evidence={table['id']: [dict(row_number=index, label=next((row.get(key) for key in (
            'project_name', 'name', 'label', 'field', 'issuer', 'sample_id') if row.get(key)), None))
            for index, row in enumerate(table['rows'][:30], 1)]
            for table in tables if table['id'] in DETAIL_TABLES},
        candidate_available=prior['candidate'] is not None,
        candidate_conditions=(prior['candidate'] or {}).get('requested_conditions', {}),
        economic_alternatives=[dict(alternative_index=index, kind=row.get('kind'),
                                    terms=row.get('terms') or row.get('search'),
                                    fixed_conditions=row.get('fixed_conditions'),
                                    active=ref == prior.get('active_alternative_ref'))
                               for index, (_, _, row, ref) in enumerate(
                                   alternative_options(prior.get('alternatives', [])), 1)],
        alternative_failure=prior.get('alternative_failure'),
        previous_conditions=[c for q in prior['decomposition']['queries'] for c in q.get('conditions', [])],
        previous_tasks=[dict(query_id=item['query_id'], path=item.get('path'), status=item['status'])
                        for item in prior['results'].values()],
        sections=[dict(id=section['id'], table_ids=section['table_ids'])
                  for section in (prior['review'] or {}).get('report', {}).get('sections', [])],
        snapshot_hash=snapshot.get('snapshot_hash'))


def execute_composite(store, envelope, operation_id, message, execute_intent, *,
                      context_ref=None, answer_to=None, tasks=None, answer_intent=None, structured=False,
                      management_service=None):
    deadline = monotonic() + TIME_BUDGET
    original = store.ax_review_context(envelope, context_ref)
    previous = original if context_ref else None
    if answer_to is None:
        prior = previous
        if structured:
            decomposition, message, intents = structured_queries(tasks)
        else:
            decomposition = decompose(message, route_context(prior))
        todo = decomposition['queries']
        results = {}
        routes = {}
    else:
        if not previous or answer_to not in previous['results']:
            raise SessionError('ax_invalid_clarification_reference', 409)
        pending = previous['results'][answer_to]
        if pending['status'] != 'needs_clarification':
            raise SessionError('ax_invalid_clarification_reference', 409)
        prior = previous
        decomposition = previous['decomposition']
        results = dict(previous['results'])
        routes = dict(previous['routes'])
        todo = [q for q in decomposition['queries'] if q['id'] == answer_to]
        if not todo:
            raise SessionError('ax_invalid_clarification_reference', 409)
        raw_answer = message
        if structured:
            intents = {answer_to: answer_intent}
            message = previous['message']
        else:
            message = previous['message'] + '\nClarification answer: ' + message
        if len(message) > 5000:
            raise SessionError('ax_clarification_limit', 422)
    store.check_review_binding(envelope)
    if structured:
        routed = {q['id']: structured_route(intents[q['id']], q,
                  q.get('conditions', []), message, EVIDENCE) for q in todo}
    elif answer_to and pending.get('path') and (routes.get(answer_to) or {}).get('intent'):
        routed = {answer_to: resolve_clarification(
            raw_answer, pending, routes[answer_to]['intent'], todo[0], message, EVIDENCE,
            context=route_context(prior))}
    else:
        routed = route_queries(message, dict(decomposition, queries=todo), EVIDENCE, deadline,
                               context=route_context(prior),
                               clarification=pending.get('clarification') if answer_to else None,
                               answer=raw_answer if answer_to else None)
    if answer_to and routed[answer_to]['disposition'] == 'failed':
        raise SessionError('ax_clarification_not_resolved', 422)
    if answer_to and pending.get('path') and routed[answer_to]['disposition'] == 'routable':
        old_intent = routes[answer_to]['intent']
        new_intent = routed[answer_to]['intent']
        # For E1 only the unresolved single exclusion may change; all other filters stay bound.
        if pending.get('reason') == 'cohort_sample_not_unique':
            old_filters = old_intent.get('cohort_filters') or {}
            new_filters = new_intent.get('cohort_filters') or {}
            if (len(old_filters.get('exclude_samples', [])) != 1
                    or len(new_filters.get('exclude_samples', [])) != 1
                    or {k: v for k, v in old_filters.items() if k != 'exclude_samples'} !=
                       {k: v for k, v in new_filters.items() if k != 'exclude_samples'}):
                raise SessionError('ax_clarification_changes_task', 422)
            cohort_selector = {'cohort_filters'}
        else:
            cohort_selector = set()
        # An answer can fill or disambiguate the selector only.
        selectors = cohort_selector or ({'alternative_index'} if pending.get('reason') == 'economic_alternative_ambiguous'
                     else {'housing_type', 'floor', 'price_row_id'})
        if ({key: value for key, value in old_intent.items() if key not in selectors} !=
                {key: value for key, value in new_intent.items() if key not in selectors}):
            raise SessionError('ax_clarification_changes_task', 422)
        if not set(new_intent) & selectors:
            raise SessionError('ax_clarification_selector_required', 422)
    routes.update(routed)
    document_only = not answer_to and all(
        routes[q['id']].get('intent', {}).get('path') == 'document' for q in todo)
    if document_only:
        # A fresh document request may use the eligible live review without a
        # token. It does not replace the retained task/candidate/review context.
        prior = original
    selected = {q['id'] for q in todo}
    comparison_tasks = [q for q in todo if not q['depends_on'] and not q.get('conditions')
                        and routes[q['id']].get('intent', {}).get('path') == 'comparables'
                        and 'cohort_filters' not in routes[q['id']]['intent']]
    comparison_ids = {q['id'] for q in comparison_tasks}
    # A failed combined call gets the same per-task budget as normal execution.
    comparison_batch = None
    changed = []
    report_candidates = []
    report_baselines = []
    for q in decomposition['queries']:
        qid = q['id']
        if qid not in selected and not (
                set(q['depends_on']) & {item['query_id'] for item in changed}
                and results[qid]['status'] == 'blocked'
                and results[qid].get('reason') in ('dependency_unavailable', 'candidate_context_unavailable')):
            continue
        route = routes[qid]
        item = dict(query_id=qid, query=q['query'], source_quotes=q['source_quotes'], depends_on=q['depends_on'],
                    conditions=q.get('conditions', []))
        disposition = route['disposition']
        routed_intent = route.get('intent') or {}
        if (routed_intent.get('path') in ('diagnose', 'adjust')
                and routed_intent.get('result_scope') != 'alternative'
                and (routed_intent['path'] == 'adjust' or set(routed_intent) & {
                    'goal', 'goals', 'search_bounds', 'alternatives', 'sale_price_krw',
                    'construction_total_krw', 'construction_rate_krw_m2', 'economic_search'})):
            item['economic_change_requested'] = True
            # Preserve the requested path even if its execution budget is exhausted.
            item['path'] = routed_intent['path']
        elif (disposition in ('ambiguous', 'failed', 'blocked', 'unsupported')
                and has_explicit_economic_condition(q)):
            # No executor was confirmed, but this explicit economic change is unresolved.
            item['economic_change_requested'] = True
        if disposition != 'routable':
            item.update(status='needs_clarification' if disposition == 'ambiguous' else disposition)
            if route.get('path'):
                item['path'] = route['path']
            if route.get('reason'):
                item['reason'] = route['reason']
            if disposition == 'ambiguous':
                item['clarification'] = route.get('clarification') or '이 작업에 필요한 조건을 구체적으로 알려 주세요.'
        elif monotonic() >= deadline:
            item.update(status='blocked', reason='execution_budget_exhausted')
        else:
            intent = dict(route['intent'])
            result_scope = intent.get('result_scope')
            item['path'] = intent['path']
            if result_scope == 'previous_report':
                item['presentation_only'] = True
            if item['path'] == 'comparables':
                item['purposes'] = intent['purposes']
                if 'cohort_filters' in intent:
                    item['presentation_only'] = True
                    item['cohort_reselection'] = True
            if item['path'] == 'evidence':
                item['required_fields'] = intent['required_fields']
            child_id = 'axq-' + sha256((operation_id + ':' + qid).encode()).hexdigest()
            store.check_review_binding(envelope)
            try:
                active_baseline = report_baselines[-1] if report_baselines else (prior or {}).get('report_baseline')
                expected_comparison = (active_baseline is not None
                                       and active_baseline.reference.get('report_basis') == 'expected_report')
                if qid in comparison_ids and len(comparison_tasks) > 1 and not expected_comparison:
                    if comparison_batch is None:
                        purposes = sorted({purpose for task in comparison_tasks
                                           for purpose in routes[task['id']]['intent']['purposes']})
                        try:
                            comparison_batch = execute_intent(store, envelope, child_id,
                                dict(path='comparables', purposes=purposes), from_message=True)
                        except Exception:
                            # Recover each original call independently.
                            comparison_batch = {}
                    if comparison_batch:
                        result = comparison_result(envelope, child_id, {
                            purpose: comparison_batch['purposes'][purpose] for purpose in intent['purposes']})
                    elif monotonic() >= deadline:
                        result = dict(status='blocked', reason='execution_budget_exhausted')
                    else:
                        result = execute_task(store, envelope, child_id, intent, item, results, prior,
                                              execute_intent, report_candidates, report_baselines, changed,
                                              resuming=answer_to is not None, deadline=deadline,
                                              management_service=management_service)
                else:
                    result = execute_task(store, envelope, child_id, intent, item, results, prior,
                                          execute_intent, report_candidates, report_baselines, changed,
                                          resuming=answer_to is not None, deadline=deadline,
                                          management_service=management_service)
                status = result.get('status', 'failed')
                if item['path'] == 'adjust' and status in ('solved', 'all_feasible') and economic_scenarios(result):
                    status = 'supported'
                item.update(status=status, result=result)
                if result.get('clarification'):
                    item['clarification'] = result['clarification']
                if result.get('reason'):
                    item['reason'] = result['reason']
                if (item['path'] in ('adjust', 'diagnose') and item['status'] != 'supported'
                        and any(row.get('reason') == 'price_row_not_unique'
                                for key in ('sensitivity_results', 'reverse_results')
                                for row in result.get(key, []))
                        and set(intent) & {'goal', 'goals', 'sale_price_krw', 'housing_type', 'price_row_id'}):
                    item.update(status='needs_clarification', reason='ax_price_row_ambiguous',
                                clarification=PRICE_CLARIFICATIONS['ax_price_row_ambiguous'])
            except SessionError as error:
                question = PRICE_CLARIFICATIONS.get(error.code)
                item.update(status='needs_clarification' if question else
                            'blocked' if error.status in (409, 422) else 'failed', reason=error.code)
                if question:
                    item['clarification'] = question
            except Exception:
                item.update(status='failed', reason='ax_operation_failed')
            store.check_review_binding(envelope)
        results[qid] = item
        changed.append(item)

    preserve_failed_context = (not answer_to and original is not None and
        not any(item['status'] in ('supported', 'partial', 'needs_clarification') for item in changed))
    if preserve_failed_context:
        prior = original
    previous_review = (prior or {}).get('review')
    review = update_composite_review(envelope['view'], previous_review, changed, operation_id)
    candidates = [item['result'] for item in results.values() if item['status'] in ('supported', 'partial')
                  and item.get('path') == 'preliminary' and item.get('result', {}).get('quantity')]
    # Singular implicit references are available only when unambiguous.
    candidates = candidates or report_candidates[-1:]
    candidate = candidates[0] if len(candidates) == 1 else None if candidates else (prior or {}).get('candidate')
    alternatives, active_alternative, alternative_failure = alternative_state(
        prior, [] if preserve_failed_context else changed, resuming=answer_to is not None)
    report_baseline = report_baselines[-1] if report_baselines else (prior or {}).get('report_baseline')
    rendered_results = [dict(item, tables=task_tables(item)) for item in results.values()]
    objective = decomposition.get('objective') or message
    all_conditions = [c for q in decomposition['queries'] for c in q.get('conditions', [])]
    snap_hash = (review or {}).get('snapshot', {}).get('snapshot_hash')
    retained_interp = (prior or {}).get('interpretation')
    interpretation = None
    try:
        interpretation = interpret_composite(
            objective, results=rendered_results, review=review,
            operation_id=operation_id, conditions=all_conditions, changed=changed,
            review_updated=review is not previous_review, deadline=deadline,
        )
    except Exception:
        # Interpretation is optional; its failure must not discard completed analysis.
        pass
    # Row references are valid only for the report used in this invocation.
    legal_summaries = interpretation.pop('legal_summaries', {}) if interpretation else {}
    response_review = review
    if legal_summaries and review and review.get('report'):
        report = review['report']
        tables = [
            dict(table, rows=[{**row, **legal_summaries.get(index, {})}
                              for index, row in enumerate(table['rows'])])
            if table['id'] == 'legal_evidence' else table
            for table in report['tables']
        ]
        response_review = dict(review, report=dict(report, tables=tables))
    retained_next = (interpretation if interpretation and interpretation.get('scope') == 'integrated_review'
                     else retained_interp if (retained_interp and snap_hash
                                              and retained_interp.get('snapshot_hash') == snap_hash)
                     else None)
    if document_only or preserve_failed_context:
        token = (original or {}).get('token')
        if preserve_failed_context and not document_only and review is not previous_review:
            store.save_ax_review_context(envelope, original, dict(original, review=review,
                                                                 interpretation=retained_next))
    else:
        token = uuid4().hex
        # Drafts are response-only, not retained for previous-task lookup.
        retained_results = {key: ({k: v for k, v in value.items() if k != 'result'}
                            if value.get('path') == 'document' else value)
                            for key, value in results.items()}
        store.save_ax_review_context(envelope, original, dict(
            token=token, decomposition=decomposition, message=message, results=retained_results,
            candidate=candidate, alternatives=alternatives, active_alternative_ref=active_alternative,
            alternative_failure=alternative_failure, report_baseline=report_baseline,
            routes=routes, review=review, interpretation=retained_next))
    view = envelope['view']
    return dict(schema_version='ax-composite-1', operation_id=operation_id, context_ref=token,
                status=('blocked' if not any(x['status'] in ('supported', 'partial') or x.get('result', {}).get('status') == 'partial'
                                            for x in results.values()) else
                        'supported' if all(x['status'] == 'supported' for x in results.values()) else 'partial'),
                binding=dict(session_id=envelope['session_id'], event_version=envelope['event_version'],
                             revision=view.get('revision'), source_snapshot=view.get('snapshot_id')),
                objective=objective,
                conditions=all_conditions,
                alternative_context=dict(active_index=next((i for i, option in enumerate(
                    alternative_options(alternatives), 1) if option[3] == active_alternative), None),
                    alternative_count=len(alternative_options(alternatives)), unresolved_change=alternative_failure),
                review=response_review, results=rendered_results,
                **({'interpretation': interpretation} if interpretation else {}),
                 **({'report_interpretation': retained_next} if retained_next and retained_next is not interpretation else {}))
