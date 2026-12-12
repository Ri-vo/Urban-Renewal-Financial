"""Bounded composite execution and continuation over the existing executors."""
from hashlib import sha256
from time import monotonic
from uuid import uuid4

from services.x1_consumer.sessions import SessionError

from .candidate_economics import analyze_candidate
from .economics import fixed_value_checks
from .evidence import EVIDENCE_FIELDS, MARKET_FIELDS
from .preliminary import comparison_result
from .query import TIME_BUDGET, decompose, route_queries, structured_queries, structured_route
from .review import select_report, update_composite_review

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


def execute_task(store, envelope, child_id, intent, item, results, prior, execute_intent, report_candidates):
    path = intent['path']
    scope = intent.pop('result_scope', None)
    if item['depends_on'] or scope == 'candidate':
        if path != 'diagnose' or scope not in (None, 'candidate'):
            return dict(status='unsupported', reason='dependency_binding_not_supported')
        candidate, reason = candidate_for(item, results, prior)
        if candidate is None:
            return dict(status='blocked', reason=reason or 'candidate_reference_unavailable')
        return analyze_candidate(envelope, child_id, candidate, intent)
    if path in ('adjust', 'diagnose') and intent.get('fixed_values'):
        checks = fixed_value_checks(envelope['view'], intent['fixed_values'])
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
        if not prior or not prior['review']:
            return dict(status='blocked', reason='review_reference_unavailable')
        return dict(path='review', status='supported', operation_id=child_id,
                    report=select_report(prior['review']['report'], section_ids=intent.get('section_ids', []),
                                         table_ids=intent.get('table_ids', [])))
    if 'section_ids' in intent or 'table_ids' in intent:
        return dict(status='unsupported', reason='report_selection_requires_previous_report')
    if path == 'review':
        return execute_intent(store, envelope, child_id, intent, from_message=True,
                              report_candidates=report_candidates)
    return execute_intent(store, envelope, child_id, intent, from_message=True)


def route_context(prior):
    if not prior:
        return {}
    snapshot = (prior['review'] or {}).get('snapshot') or {}
    return dict(
        candidate_available=prior['candidate'] is not None,
        candidate_conditions=(prior['candidate'] or {}).get('requested_conditions', {}),
        previous_conditions=prior['decomposition']['conditions'],
        previous_tasks=[dict(query_id=item['query_id'], path=item.get('path'), status=item['status'])
                        for item in prior['results'].values()],
        sections=[dict(id=section['id'], table_ids=section['table_ids'])
                  for section in (prior['review'] or {}).get('report', {}).get('sections', [])],
        snapshot_hash=snapshot.get('snapshot_hash'))


def execute_composite(store, envelope, operation_id, message, execute_intent, *,
                      context_ref=None, answer_to=None, tasks=None, answer_intent=None, structured=False):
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
        if structured:
            intents = {answer_to: answer_intent}
            message = previous['message']
        else:
            message = previous['message'] + '\nClarification answer: ' + message
        if len(message) > 5000:
            raise SessionError('ax_clarification_limit', 422)
    store.check_review_binding(envelope)
    if structured:
        conditions = {condition['id']: condition for condition in decomposition['conditions']}
        routed = {q['id']: structured_route(intents[q['id']], q,
                  [conditions[ref] for ref in q['condition_refs']], message, EVIDENCE) for q in todo}
    else:
        routed = route_queries(message, dict(decomposition, queries=todo), EVIDENCE, deadline,
                               context=route_context(prior),
                               clarification=pending.get('clarification') if answer_to else None)
    if answer_to and routed[answer_to]['disposition'] == 'failed':
        raise SessionError('ax_clarification_not_resolved', 422)
    if answer_to and pending.get('path') and routed[answer_to]['disposition'] == 'routable':
        old_intent = routes[answer_to]['intent']
        new_intent = routed[answer_to]['intent']
        # A price-row question can fill or disambiguate the selector only.
        selectors = {'housing_type', 'floor', 'price_row_id'}
        if ({key: value for key, value in old_intent.items() if key not in selectors} !=
                {key: value for key, value in new_intent.items() if key not in selectors}):
            raise SessionError('ax_clarification_changes_task', 422)
        if not set(new_intent) & selectors:
            raise SessionError('ax_clarification_selector_required', 422)
    routes.update(routed)
    selected = {q['id'] for q in todo}
    comparison_tasks = [q for q in todo if not q['depends_on'] and not q['condition_refs']
                        and routes[q['id']].get('intent', {}).get('path') == 'comparables']
    comparison_ids = {q['id'] for q in comparison_tasks}
    # A failed combined call gets the same per-task budget as normal execution.
    comparison_batch = None
    changed = []
    report_candidates = []
    for q in decomposition['queries']:
        qid = q['id']
        if qid not in selected and not (
                set(q['depends_on']) & {item['query_id'] for item in changed}
                and results[qid]['status'] == 'blocked'
                and results[qid].get('reason') in ('dependency_unavailable', 'candidate_context_unavailable')):
            continue
        route = routes[qid]
        item = dict(query_id=qid, query=q['query'], source_quotes=q['source_quotes'], depends_on=q['depends_on'],
                    condition_refs=q['condition_refs'])
        disposition = route['disposition']
        if disposition != 'routable':
            item.update(status='needs_clarification' if disposition == 'ambiguous' else disposition)
            if route.get('reason'):
                item['reason'] = route['reason']
            if disposition == 'ambiguous':
                item['clarification'] = route.get('clarification') or '이 작업에 필요한 조건을 구체적으로 알려 주세요.'
        elif monotonic() >= deadline:
            item.update(status='blocked', reason='execution_budget_exhausted')
        else:
            intent = dict(route['intent'])
            item['path'] = intent['path']
            if item['path'] == 'comparables':
                item['purposes'] = intent['purposes']
            if item['path'] == 'evidence':
                item['required_fields'] = intent['required_fields']
            child_id = 'axq-' + sha256((operation_id + ':' + qid).encode()).hexdigest()
            store.check_review_binding(envelope)
            try:
                if qid in comparison_ids and len(comparison_tasks) > 1:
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
                                              execute_intent, report_candidates)
                else:
                    result = execute_task(store, envelope, child_id, intent, item, results, prior, execute_intent, report_candidates)
                item.update(status=result.get('status', 'failed'), result=result)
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

    review = update_composite_review(envelope['view'], (prior or {}).get('review'), changed)
    candidates = [item['result'] for item in results.values() if item['status'] in ('supported', 'partial')
                  and item.get('path') == 'preliminary' and item.get('result', {}).get('quantity')]
    # Singular implicit references are available only when unambiguous.
    candidates = candidates or report_candidates[-1:]
    candidate = candidates[0] if len(candidates) == 1 else None if candidates else (prior or {}).get('candidate')
    token = uuid4().hex
    store.save_ax_review_context(envelope, original, dict(
        token=token, decomposition=decomposition, message=message, results=results,
        candidate=candidate, routes=routes, review=review))
    view = envelope['view']
    return dict(schema_version='ax-composite-1', operation_id=operation_id, context_ref=token,
                status=('blocked' if not any(x['status'] in ('supported', 'partial') or x.get('result', {}).get('status') == 'partial'
                                            for x in results.values()) else
                        'supported' if all(x['status'] == 'supported' for x in results.values()) else 'partial'),
                binding=dict(session_id=envelope['session_id'], event_version=envelope['event_version'],
                             revision=view.get('revision'), source_snapshot=view.get('snapshot_id')),
                objective=decomposition['objective'], conditions=decomposition['conditions'],
                review=review, results=list(results.values()))
