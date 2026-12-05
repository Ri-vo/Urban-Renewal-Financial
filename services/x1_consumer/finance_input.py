"""X1-only semantic preflight. Raw DEV1 is unchanged; no free-text classification."""
from copy import deepcopy
from services.data_adapter.service import digest

VERSION='x1-finance-input-1'


def model_request(request):
    value=deepcopy(request)
    value.pop('semantic_scope',None)
    value.pop('p33_construction_total',None)
    value.pop('p32_price_adoption', None)
    value.pop('p32_price_adoptions', None)
    value.pop('pf_maturity_adoption', None)
    value.pop('project_schedule', None)
    value.pop('construction_benchmark', None)
    return value


def reason(request):
    return _scope_reason(request) or _revenue_reason(request) or _cost_reason(request)


# Scoped totals whose meaning each declaration side establishes (#296).
REVENUE_TOTALS=('revenue','scoped_margin_before_finance')
COST_TOTALS=('cost_before_finance','scoped_margin_before_finance')


def unsupported_totals(request):
    """Scoped totals invalidated by the semantic declaration; finance-path totals are independent."""
    if _scope_reason(request):
        return set(REVENUE_TOTALS+COST_TOTALS)
    return ({*REVENUE_TOTALS} if _revenue_reason(request) else set()) | (
        {*COST_TOTALS} if _cost_reason(request) else set())


def _scope_reason(request):
    scope=request.get('semantic_scope')
    if not isinstance(scope,dict) or set(scope)!={'version','revenue_kinds','cost_finance','source_ref'}:
        return 'semantic_classification_required'
    if scope['version']!=VERSION or not isinstance(scope['source_ref'],str) or not scope['source_ref'].strip():
        return 'semantic_scope_unverified'
    return None


def _revenue_reason(request):
    kinds=request['semantic_scope']['revenue_kinds']
    if not isinstance(kinds,dict) or set(kinds)!=set(request['budget']['revenues']):
        return 'refundability_unresolved'
    for key,item in request['budget']['revenues'].items():
        if kinds[key] not in ('nonrefundable','refundable','unknown'):
            return 'refundability_unresolved'
        amount=any((item.get(k) or {}).get('value',0) for k in ('economic_total','cash_total')) if item else False
        if amount and kinds[key]!='nonrefundable':
            return 'refundable_amount_unsupported' if kinds[key]=='refundable' else 'refundability_unresolved'
    return None


def _cost_reason(request):
    costs=request['semantic_scope']['cost_finance']
    definitions=dict(construction=request['budget']['base_evidence']['construction'],**request['budget']['costs'])
    if not isinstance(costs,dict) or set(costs)!=set(definitions):
        return 'finance_cost_scope_unresolved'
    for key,original in definitions.items():
        entry=costs[key]
        if not isinstance(entry,dict) or set(entry)!={'includes_finance','evidence_ref','periods','vat_basis'}:
            return 'finance_cost_scope_unresolved'
        if (not isinstance(entry['evidence_ref'],str) or not entry['evidence_ref'].strip()
                or entry['periods']!=request['scenario']['periods'] or original is None
                or entry['vat_basis']!=original['vat_basis']):
            return 'finance_cost_scope_unresolved'
        if entry['includes_finance'] is True:
            return 'finance_inclusive_cost_unsupported'
        if entry['includes_finance'] is not False:
            return 'finance_cost_scope_unresolved'
    return None


def fixture_scope(request):
    """Explicit declaration for the fixed offline example only, not arbitrary inputs.

    Called by build_pipeline after loading its known synthetic example, and by
    corrective tests for independently specified nonrefundable/disjoint controls.
    Never called automatically for user edits or incoming external requests.
    """
    definitions=dict(construction=request['budget']['base_evidence']['construction'],**request['budget']['costs'])
    return dict(version=VERSION,source_ref='explicit-offline-nonrefundable-disjoint-assumptions',
                revenue_kinds={k:'nonrefundable' for k in request['budget']['revenues']},
                cost_finance={k:dict(includes_finance=False,evidence_ref='explicit-offline-cost:'+k,
                    periods=deepcopy(request['scenario']['periods']),vat_basis=v['vat_basis']) for k,v in definitions.items()})
