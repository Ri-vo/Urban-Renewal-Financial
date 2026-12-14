"""Translate supported AX paths to existing review operations."""
from fractions import Fraction
import json
import re

from services.x1_consumer.p33 import integer
from services.x1_consumer.sessions import SessionError

from .gemini import interpret

METRIC = 'construction_cost_coverage_ratio'
GRID = ('lower', 'upper', 'step')
ECONOMIC_INPUTS = {'goal', 'goals', 'fixed', 'allowed_variables', 'search_bounds', 'alternatives',
                   'price_row_id', 'sale_price_krw', 'construction_total_krw',
                   'construction_rate_krw_m2', 'fixed_values', 'economic_search'}


def adjust(reverse, context, envelope, operation_id, intent):
    if set(intent) & ECONOMIC_INPUTS:
        result = diagnose(reverse, context, envelope, operation_id, dict(intent, path='diagnose'))
        return dict(result, path='adjust')
    assumptions = intent.get('association_assumptions')
    if 'association_assumptions' in intent and not valid_assumptions(assumptions):
        raise SessionError('ax_invalid_association_assumptions', 422)
    allowed = {'path', 'housing_type', 'floor', *GRID, 'association_assumptions'}
    if set(intent) - allowed or not all(
        isinstance(value, str) and value.strip() for key, value in intent.items()
        if key != 'association_assumptions'
    ):
        raise SessionError('ax_invalid_adjust_input')
    housing_type = intent.get('housing_type', '').strip().casefold()
    if not housing_type:
        raise SessionError('ax_housing_type_required')

    request = envelope['view']['request']
    rows = request['scenario']['price_rows'] or []
    types = {row['type_id'] for row in rows if row['type_id'].casefold() == housing_type}
    if not types and (area := re.fullmatch(r'([0-9]+(?:[.][0-9]+)?)\s*(?:㎡|m²|m2)', housing_type)):
        types = {
            product['type_id'] for product in request['plan']['products']
            if product['allocation'] == 'general_sale' and product['private_m2'] is not None
            and Fraction(product['private_m2']) == Fraction(area[1])
        }
    floor = intent.get('floor')
    matches = [
        index for index, row in enumerate(rows)
        if row['type_id'] in types and (
            floor is None or (row.get('floor') is not None and str(row['floor']) == floor.strip())
        )
    ]
    if len(matches) != 1:
        raise SessionError('ax_price_row_ambiguous' if matches else 'ax_price_row_not_found')
    index = matches[0]
    row = context['rows'][index]
    baseline_price = row['value']
    if baseline_price is None or baseline_price == '0':
        raise SessionError('ax_baseline_price_missing', 422)
    if type(row['units']) is not int or row['units'] <= 0:
        raise SessionError('ax_price_row_units_missing', 422)

    provided = set(GRID) & intent.keys()
    if provided == set(GRID):
        bounds = {field: intent[field] for field in GRID}
    elif provided:
        raise SessionError('ax_incomplete_search_grid')
    else:
        price = integer(baseline_price)
        step = max(1, price // 10)
        bounds = dict(lower=str(max(0, price - 5 * step)),
                      upper=str(price + 10 * step), step=str(step))

    # P33 retains the request reference and compares it to subsequent JSON
    # result/apply requests. Normalize internal tuples to wire-format arrays.
    baseline = json.loads(json.dumps(context['baseline']))
    sid = baseline['session_id']
    operation = dict(baseline=baseline, operation_id=operation_id)
    search = dict(variable='sale_price_krw', price_row=index, **bounds,
                  targets=[dict(metric=METRIC, op='>=', value=dict(numerator='1', denominator='1'))])
    result = reverse.dispatch(sid, 'run', dict(operation, **search))
    best = result.get('best')
    status = result['status']
    detail = envelope['view']['result'].get('unavailable_metrics', {}).get(METRIC, {})
    candidate_hash = result.get('candidate_hash')
    approval = dict(operation, candidate_hash=candidate_hash) if candidate_hash else None
    comparison = (delta_rows(p33_timing(result.get('baseline_impact'))['metrics'],
                             p33_timing(result['candidate'])['metrics'])
                  if result.get('candidate') else [])
    burden = association_burden(
        comparison if not (((envelope['view'].get('source') or {}).get('project_review') or {}).get('identity_conflict')) else [],
        baseline_binding=baseline, alternative_ref=dict(candidate_hash=candidate_hash, search=search)
        if candidate_hash else None, scope='existing_p33_candidate_comparison', terms=search,
        assumptions=assumptions)
    return dict(
        path='adjust', status=status, reason=result.get('reason') or detail.get('reason') or {
            'unsupported_metric': 'construction_cost_coverage_unavailable',
            'incomplete': 'search_incomplete',
        }.get(status),
        missing_inputs=detail.get('missing_inputs', []),
        price_row_id=row['id'], price_unit='KRW_per_dwelling',
        baseline_price=baseline_price, minimum_grid_price=best,
        baseline_coverage=context['current']['metrics'][METRIC],
        candidate_coverage=result.get('candidate', {}).get('metrics', {}).get(METRIC),
        target_met=True if best is not None else False if status == 'infeasible' else None,
        search=search, coverage=context['coverage'], assumptions=context['assumptions'],
        operation=operation,
        binding=dict(run=baseline), fixed_conditions=[], explicit_economic_analysis=True,
        reverse_results=[dict(kind='sale_price', row_id=row['id'], terms=search, status=status,
                              analysis_status='supported', assumption_origin='explicit_user_scenario',
                              scope='existing_p33_candidate_comparison', comparison=comparison,
                              association_burden=burden, approval=approval)] if comparison and candidate_hash and
                              status in ('solved', 'all_feasible') else [],
        association_burden=burden,
        approval=approval,
    )


from .evidence import evidence
from .preliminary import comparable_workflow, preliminary_workflow
from .diagnose import diagnose
from .review import review, preliminary_association
from .association import association_burden, valid_assumptions
from .economics import delta_rows, p33_timing

WORKFLOWS = {'adjust': adjust, 'evidence': evidence,
             'comparables': comparable_workflow, 'preliminary': preliminary_workflow,
             'diagnose': diagnose, 'review': review}


def apply_preliminary(store, envelope, operation_id, intent):
    required = {'path', 'preview_intent', 'event_version', 'candidate_hash', 'scope', 'confirmed'}
    preview_intent = intent.get('preview_intent')
    if (set(intent) != required or intent.get('confirmed') is not True
            or type(intent.get('event_version')) is not int
            or not isinstance(intent.get('candidate_hash'), str)
            or not re.fullmatch(r'[a-f0-9]{64}', intent['candidate_hash'])
            or not isinstance(preview_intent, dict) or preview_intent.get('path') != 'preliminary'):
        raise SessionError('ax_development_approval_required', 422)
    if intent['event_version'] != envelope['event_version']:
        raise SessionError('ax_development_baseline_changed', 409)
    preview = preliminary_workflow(store.reverse, None, envelope, operation_id, preview_intent)
    approval = preview.get('approval') or {}
    if (approval.get('candidate_hash') != intent['candidate_hash']
            or approval.get('scope') != intent['scope']):
        raise SessionError('ax_development_candidate_changed_or_unavailable', 409)
    from services.review_ui.project_review import build_project
    from services.x1_consumer.pipeline import Pipeline
    request = preview.get('approval_candidate_request') or preview['candidate_request']
    try:
        fork = build_project(envelope['view']['source'], request)
        if fork.request != request:
            raise SessionError('ax_development_candidate_binding_changed', 409)
        if not fork.accept(Pipeline.execute(fork.begin(), fork.screening_service)):
            raise SessionError('ax_development_candidate_replay_failed', 409)
        applied_view = fork.view()
        actual = applied_view.get('result')
        if (actual is None or applied_view.get('quantity_result') != preview['quantity']
                or (intent['scope'] == 'candidate_request' and preview['finance'] is not None
                    and actual != preview['finance'])):
            raise SessionError('ax_development_candidate_replay_failed', 409)
    except SessionError:
        raise
    except (ValueError, TypeError, KeyError):
        raise SessionError('ax_development_application_unavailable', 422) from None
    target = store.rebind(envelope['session_id'], envelope['event_version'], operation_id,
                          {'candidate_hash': intent['candidate_hash']}, lambda origin: fork,
                          development=True)
    return dict(path='preliminary_apply', status='applied', alternative=target,
                baseline=dict(session_id=envelope['session_id'], event_version=envelope['event_version']))


def execute_global(store, body, *, management_service=None):
    """Execute session-less Extension AX operations (E7-A, E7-B, E8-A) without creating artificial sessions."""
    if not isinstance(body, dict):
        raise SessionError('ax_invalid_request')
    if set(body) not in ({'operation_id', 'message'}, {'operation_id', 'intent'}):
        raise SessionError('ax_invalid_request')
    operation_id = body['operation_id']
    if not isinstance(operation_id, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,96}', operation_id):
        raise SessionError('p33_invalid_request')

    if 'message' in body:
        message = body['message']
        if (not isinstance(message, str) or not 0 < len(message.strip()) <= 2000
                or re.search(r'(?i)\b(?:[a-f0-9]{32}|[a-f0-9]{64})\b', message)):
            raise SessionError('ax_invalid_message')
        from .discovery import discover, interpret_discovery_message
        intent = interpret_discovery_message(message.strip())
        return discover(intent, operation_id=operation_id)

    intent = body.get('intent')
    if not isinstance(intent, dict) or not isinstance(intent.get('path'), str):
        raise SessionError('ax_invalid_intent')
    path = intent['path']
    if path == 'discover':
        from .discovery import discover
        return discover(intent, operation_id=operation_id)
    if path == 'compare_projects':
        from .interpretation import interpret_global
        from .project_comparison import compare_projects
        result = compare_projects(store, intent, operation_id=operation_id)
        try:
            interpretation = interpret_global(body.get('message') or '선택한 사업지 비교 검토', result)
        except Exception:
            interpretation = None
        return dict(result, interpretation=interpretation) if interpretation else result
    if path == 'reassess':
        from .reassessment import reassess_project
        return reassess_project(management_service, intent, operation_id=operation_id)
    raise SessionError('ax_global_path_not_supported', 422)


def execute(store, session_id, body, *, management_service=None):
    if not isinstance(body, dict):
        raise SessionError('ax_invalid_request')
    fields = set(body)
    expected = body.get('expected_review')
    has_expected = 'expected_review' in fields
    fields = fields - {'expected_review'}
    common = {'operation_id', 'query_mode'}
    message_fields = common | {'message'}
    tasks_fields = common | {'tasks'}
    answer_fields = common | {'answer_intent', 'context_ref', 'answer_to'}
    composite = body.get('query_mode') == 'composite' and (
        message_fields <= fields <= message_fields | {'context_ref', 'answer_to'}
        or tasks_fields <= fields <= tasks_fields | {'context_ref'}
        or fields == answer_fields)
    if composite:
        if ('context_ref' in body and (not isinstance(body['context_ref'], str)
                or not re.fullmatch(r'[a-f0-9]{32}', body['context_ref']))):
            raise SessionError('ax_invalid_context_reference', 422)
        if ('answer_to' in body and ('context_ref' not in body or not isinstance(body['answer_to'], str)
                or not re.fullmatch(r'q[1-9][0-9]{0,14}', body['answer_to']))):
            raise SessionError('ax_invalid_clarification_reference', 422)
    if not composite and set(body) not in ({'operation_id', 'message'}, {'operation_id', 'intent'}):
        raise SessionError('ax_invalid_request')
    operation_id = body['operation_id']
    if not isinstance(operation_id, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,96}', operation_id):
        raise SessionError('p33_invalid_request')
    envelope = store.get(session_id)
    if has_expected:
        keys = ('event_version', 'revision', 'request_sequence')
        if (not composite or not isinstance(expected, dict) or set(expected) != set(keys)
                or any(type(expected[key]) is not int or expected[key] < 0 for key in keys)):
            raise SessionError('ax_invalid_review_binding', 422)
        view = envelope['view']
        if expected != dict(event_version=envelope['event_version'], revision=view['revision'],
                            request_sequence=view['request_sequence']):
            raise SessionError('risk_baseline_changed', 409)

    intent = body.get('intent')
    if 'message' in body:
        message = body['message']
        if (not isinstance(message, str) or not 0 < len(message.strip()) <= (4000 if composite else 1000)
                or re.search(r'(?i)\b(?:[a-f0-9]{32}|[a-f0-9]{64})\b', message)):
            raise SessionError('ax_invalid_message')
        if not composite:
            intent = interpret(message.strip())
    if composite:
        from .controller import execute_composite
        return execute_composite(store, envelope, operation_id, body.get('message', '').strip(), execute_intent,
                                 context_ref=body.get('context_ref'), answer_to=body.get('answer_to'),
                                 tasks=body.get('tasks'), answer_intent=body.get('answer_intent'),
                                 structured='message' not in body, management_service=management_service)
    return execute_intent(store, envelope, operation_id, intent, from_message='message' in body,
                          management_service=management_service)


def execute_intent(store, envelope, operation_id, intent, *, from_message, report_candidates=None, report_baselines=None,
                   deadline=None, management_service=None):
    session_id = envelope['session_id']
    if not isinstance(intent, dict) or not isinstance(intent.get('path'), str):
        raise SessionError('ax_invalid_intent')
    path = intent['path']
    if from_message and 'association_assumptions' in intent:
        # A model interpretation is not confirmation of member count or allocation.
        raise SessionError('ax_association_assumptions_require_structured_confirmation', 422)
    if path == 'preliminary_apply':
        if from_message:
            raise SessionError('ax_development_approval_required', 422)
        return apply_preliminary(store, envelope, operation_id, intent)
    if path == 'ambiguous':
        raise SessionError('ax_ambiguous_request', 422)
    if path == 'document':
        from .documents import document
        retained = store.ax_review_context(envelope, None)
        result = document(envelope, (retained or {}).get('review'), operation_id, intent)
        store.check_review_binding(envelope)
        return result
    if path == 'discover':
        from .discovery import discover
        return discover(intent, operation_id=operation_id)
    if path == 'compare_projects':
        from .project_comparison import compare_projects
        return compare_projects(store, intent, operation_id=operation_id,
                                active_envelope=envelope, deadline=deadline)
    if path == 'reassess':
        from .reassessment import reassess_project
        return reassess_project(management_service, intent, operation_id=operation_id,
                                active_envelope=envelope)
    if path == 'precedents':
        from .precedents import compare_precedents
        result = compare_precedents(store, envelope, operation_id, intent, deadline=deadline)
        if store.get(session_id)['event_version'] != envelope['event_version']:
            raise SessionError('risk_baseline_changed', 409)
        return result
    if path == 'exception_alternative':
        from .exception_alternatives import exception_alternative
        result = exception_alternative(store.reverse, None, envelope, operation_id, intent)
        if store.get(session_id)['event_version'] != envelope['event_version']:
            raise SessionError('risk_baseline_changed', 409)
        return result
    if path not in WORKFLOWS:
        raise SessionError('ax_unsupported_path', 422)
    if path == 'review':
        return review(store.reverse, None, envelope, operation_id, intent, candidate_sink=report_candidates,
                      baseline_sink=report_baselines)
    if path == 'diagnose' and 'economic_search' in intent:
        from .economic_search import run_economic_search
        result = run_economic_search(store.reverse, envelope, operation_id, intent, deadline=deadline)
        if store.get(session_id)['event_version'] != envelope['event_version']:
            raise SessionError('risk_baseline_changed', 409)
        return result
    if path in ('evidence', 'comparables', 'preliminary', 'diagnose') or (
            path == 'adjust' and set(intent) & ECONOMIC_INPUTS):
        execution_envelope = envelope
        if (path == 'comparables' and isinstance(intent.get('purposes'), list)
                and 'construction_cost' in intent['purposes'] and 'cohort_filters' not in intent):
            retained = store.ax_review_context(envelope, None) or {}
            baseline = retained.get('report_baseline')
            snapshot = ((retained.get('review') or {}).get('snapshot') or {})
            reference = ((snapshot.get('sections') or {}).get('economics') or {}).get('baseline_reference')
            if (baseline is not None and baseline.reference.get('report_basis') == 'expected_report'
                    and baseline.reference == reference):
                baseline.check_binding(store, envelope)
                execution_envelope = dict(envelope, view=baseline.view)
        result = WORKFLOWS[path](store.reverse, None, execution_envelope, operation_id, intent)
        if path == 'preliminary':
            result['association_burden'] = preliminary_association(envelope['view'], result)
        if store.get(session_id)['event_version'] != envelope['event_version']:
            raise SessionError('risk_baseline_changed', 409)
        return result
    context = store.reverse.baseline(session_id)
    if envelope['event_version'] != context['baseline']['event_version']:
        raise SessionError('risk_baseline_changed', 409)
    return WORKFLOWS[path](store.reverse, context, envelope, operation_id, intent)
