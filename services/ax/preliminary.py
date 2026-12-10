"""Construct an unadopted preliminary review using existing calculation boundaries."""
from copy import deepcopy

from domain.quantity import c1_engine
from services.review_ui.project_review import initialize_development_plan, initialize_project_finance
from services.x1_consumer import session
from services.x1_consumer.sessions import SessionError

from .comparables import PURPOSES, collect


def _purposes(intent):
    if set(intent) != {'path', 'purposes'}:
        raise SessionError('ax_invalid_purposes')
    purposes = intent['purposes']
    if (not isinstance(purposes, list) or not purposes or
            any(not isinstance(p, str) or p not in PURPOSES | {'public_sale_revenue'} for p in purposes) or
            len(set(purposes)) != len(purposes)):
        raise SessionError('ax_invalid_purposes')
    return set(purposes)


def comparable_workflow(reverse, context, envelope, operation_id, intent):
    purposes = _purposes(intent)
    if 'public_sale_revenue' in purposes:
        raise SessionError('ax_invalid_purposes')
    return dict(path='comparables', status='partial', operation_id=operation_id,
                binding=dict(session_id=envelope['session_id'], event_version=envelope['event_version']),
                purposes=collect(envelope['view'], purposes))


def preliminary_workflow(reverse, context, envelope, operation_id, intent):
    purposes = _purposes(intent)
    view = envelope['view']
    source = view.get('source') or {}
    request = initialize_development_plan(source, deepcopy(view['request']))
    original_total = view['request']['plan'].get('total_units')
    if original_total is not None:
        request['plan']['total_units'] = original_total
    plan = request['plan']
    rows = request['scenario'].get('price_rows')
    needs_market = ('public_sale_revenue' in purposes and
                    (not plan.get('products') or not rows or
                     any(row.get('price_krw') is None or row.get('units') is None for row in rows)))
    evidence_purposes = (purposes - {'public_sale_revenue'}) | ({'market'} if needs_market else set())
    evidence = collect(dict(view, request=request), evidence_purposes)
    if 'construction_cost' in purposes:
        cost_evidence = ((request.get('budget') or {}).get('base_evidence') or {}).get('construction') or {}
        if cost_evidence.get('status') not in ('observed', 'derived', 'assumed'):
            request = initialize_project_finance(source, request)

    missing, limitations = [], [
        'Candidate is a preview; no candidate apply operation is provided by this path.',
        'Legal applicability remains unconfirmed and requires expert review.',
    ]
    if 'development_scale' in purposes:
        missing.append('eligible_scope_and_edition_matched_development_scale')
    if needs_market:
        missing.append('reviewed_initial_supply_prototype_and_price_binding')
        limitations.append('Regional supply observations are not automatically converted into a housing allocation.')
    try:
        quantity = c1_engine.calculate(request['plan'])
    except (c1_engine.ContractError, TypeError):
        quantity = None
        missing.append('valid_development_plan')
        limitations.append('C1 quantity calculation is unavailable for the supplied inputs.')
    finance = None
    if {'construction_cost', 'public_sale_revenue'} & purposes:
        try:
            finance = session.calculate(request, session.binding(request))
        except (ValueError, TypeError, KeyError):
            missing.append('valid_finance_inputs')
            limitations.append('Finance calculation is unavailable for the supplied inputs.')
        if finance:
            missing.extend(item for item in finance.get('missing_inputs', []) if item not in missing)
    return dict(path='preliminary', status='partial', operation_id=operation_id,
                binding=dict(session_id=envelope['session_id'], event_version=envelope['event_version']),
                candidate_request=request, evidence=evidence, quantity=quantity, finance=finance,
                missing_inputs=missing, limitations=limitations)
