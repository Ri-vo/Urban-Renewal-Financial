"""Sequential, read-only composite execution over the existing workflow registry."""
from hashlib import sha256
from time import monotonic

from services.x1_consumer.sessions import SessionError

from .evidence import EVIDENCE_FIELDS, MARKET_FIELDS
from .query import TIME_BUDGET, decompose, route_queries


def execute_composite(store, envelope, operation_id, message, execute_intent):
    deadline = monotonic() + TIME_BUDGET
    decomposition = decompose(message)
    store.check_review_binding(envelope)
    routes = route_queries(message, decomposition, set(EVIDENCE_FIELDS) | MARKET_FIELDS, deadline)
    store.check_review_binding(envelope)
    results = {}
    for q in decomposition['queries']:
        qid = q['id']
        route = routes[qid]
        item = dict(query_id=qid, query=q['query'], depends_on=q['depends_on'],
                    condition_refs=q['condition_refs'])
        disposition = route['disposition']
        if disposition != 'routable':
            item.update(status='needs_clarification' if disposition == 'ambiguous' else disposition)
            if route.get('reason'):
                item['reason'] = route['reason']
            if route.get('clarification'):
                item['clarification'] = route['clarification']
        elif monotonic() >= deadline:
            item.update(status='blocked', reason='execution_budget_exhausted')
        elif q['depends_on']:
            # Do not execute a dependent task on the old baseline or pretend a
            # partial predecessor supplies the required value. Typed adapters are
            # a separate integration, not a generic result-to-intent mechanism.
            item.update(status='blocked', reason='dependency_binding_not_supported'
                        if all(results[d]['status'] in ('supported', 'partial') for d in q['depends_on'])
                        else 'dependency_unavailable')
        else:
            intent = dict(route['intent'])
            item['path'] = intent['path']
            if intent['path'] == 'evidence':
                catalog = ((envelope['view'].get('source') or {}).get('project_review') or {}).get('catalog_id')
                if not catalog:
                    item.update(status='blocked', reason='catalog_id_missing')
                    results[qid] = item
                    continue
                intent['catalog_id'] = catalog
            # Stable per-task operation ID, within the existing P33 ID limit.
            child_id = 'axq-' + sha256((operation_id + ':' + qid).encode()).hexdigest()
            store.check_review_binding(envelope)
            try:
                result = execute_intent(store, envelope, child_id, intent, from_message=True)
                status = result.get('status', 'failed')
                item.update(status=status, result=result)
            except SessionError as error:
                item.update(status='needs_clarification' if error.code in (
                    'ax_price_row_ambiguous', 'ax_housing_type_required', 'ax_ambiguous_request',
                    'ax_price_row_not_found') else 'failed', reason=error.code)
            except Exception:
                item.update(status='failed', reason='ax_operation_failed')
            store.check_review_binding(envelope)
        results[qid] = item
    store.check_review_binding(envelope)
    view = envelope['view']
    return dict(schema_version='ax-composite-1', operation_id=operation_id,
                status=('blocked' if not any('result' in x for x in results.values()) else
                        'supported' if all(x['status'] == 'supported' for x in results.values()) else 'partial'),
                binding=dict(session_id=envelope['session_id'], event_version=envelope['event_version'],
                             revision=view.get('revision'), source_snapshot=view.get('snapshot_id')),
                objective=decomposition['objective'], conditions=decomposition['conditions'],
                results=list(results.values()))
