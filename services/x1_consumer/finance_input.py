"""X1-only semantic preflight. Raw DEV1 is unchanged; no free-text classification."""
from copy import deepcopy
import json
from services.data_adapter.service import digest

VERSION='x1-finance-input-1'
ESTABLISHED_COST_PREFIXES = (
    'urf-r3-consolidated-lookup-rules-v1:',
    'user-input-construction',
    'user-confirmed-construction',
)


def _has_user_confirmation_note(note):
    if not isinstance(note, str) or not note.strip().startswith('{'):
        return False
    try:
        parsed = json.loads(note)
    except ValueError:
        return False
    return isinstance(parsed, dict) and parsed.get('confirmation') == 'user'


def _has_established_construction_definition(request):
    budget = request.get('budget') or {}
    construction = (budget.get('base_evidence') or {}).get('construction')
    if not isinstance(construction, dict):
        return False
    scenario = request.get('scenario') or {}
    p33_total = request.get('p33_construction_total')
    has_cost = (
        construction.get('status') != 'unknown'
        or scenario.get('construction_rate_krw_m2') is not None
        or p33_total is not None
    )
    if not has_cost:
        return True
    if construction.get('status') not in ('assumed', 'observed', 'derived'):
        return False
    if construction.get('vat_basis') not in ('included', 'excluded', 'not_applicable'):
        return False
    source_ref = str(construction.get('source_ref') or '')
    if source_ref.startswith(ESTABLISHED_COST_PREFIXES):
        return True
    if _has_user_confirmation_note(construction.get('note')):
        return True
    if isinstance(p33_total, dict) and _has_user_confirmation_note(p33_total.get('note')):
        return True
    return False


def sync_construction_semantic_scope(
    request,
    *,
    includes_finance=False,
    preserve_includes_finance=True,
    evidence_ref=None,
    create_if_missing=True,
):
    """Keep semantic_scope aligned with construction evidence, VAT basis, and periods."""
    construction = ((request.get('budget') or {}).get('base_evidence') or {}).get('construction')
    if not isinstance(construction, dict):
        return request
    periods = list((request.get('scenario') or {}).get('periods') or [])
    ref = evidence_ref or construction.get('source_ref') or 'user-confirmed-construction'
    vat_basis = construction.get('vat_basis') or 'not_applicable'
    scope = request.get('semantic_scope')
    if isinstance(scope, dict):
        if not (request.get('budget') or {}).get('revenues'):
            scope['revenue_kinds'] = {}
        cf = scope.setdefault('cost_finance', {})
        existing = cf.get('construction') if isinstance(cf.get('construction'), dict) else {}
        resolved_finance = (
            existing['includes_finance']
            if preserve_includes_finance and 'includes_finance' in existing
            else includes_finance
        )
        cf['construction'] = dict(
            includes_finance=resolved_finance,
            evidence_ref=ref,
            periods=periods,
            vat_basis=vat_basis,
        )
        return request
    if create_if_missing:
        request['semantic_scope'] = dict(
            version=VERSION,
            source_ref=ref,
            revenue_kinds={},
            cost_finance={
                'construction': dict(
                    includes_finance=includes_finance,
                    evidence_ref=ref,
                    periods=periods,
                    vat_basis=vat_basis,
                )
            },
        )
    return request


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
REVENUE_TOTALS=('revenue','scoped_margin_before_finance','scoped_margin_after_finance',
                'construction_cost_coverage_ratio','construction_and_financing_cost_coverage_ratio',
                'additional_funding_required','remaining_funds')
COST_TOTALS=('cost_before_finance','scoped_margin_before_finance','scoped_margin_after_finance',
             'construction_cost_coverage_ratio','construction_and_financing_cost_coverage_ratio',
             'additional_funding_required','remaining_funds')


def unsupported_totals(request):
    """Scoped totals invalidated by the semantic declaration; general-sale revenue is independent of construction semantics."""
    if _scope_reason(request):
        return set(COST_TOTALS)
    return ({*REVENUE_TOTALS} if _revenue_reason(request) else set()) | (
        {*COST_TOTALS} if _cost_reason(request) else set())


def _scope_reason(request):
    scope=request.get('semantic_scope')
    if scope is None and not (request.get('budget') or {}).get('revenues') and _has_established_construction_definition(request):
        return None
    if not isinstance(scope,dict) or set(scope)!={'version','revenue_kinds','cost_finance','source_ref'}:
        return 'semantic_classification_required'
    if scope['version']!=VERSION or not isinstance(scope['source_ref'],str) or not scope['source_ref'].strip():
        return 'semantic_scope_unverified'
    return None


def _revenue_reason(request):
    scope=request.get('semantic_scope')
    if scope is None:
        return None if not (request.get('budget') or {}).get('revenues') and _has_established_construction_definition(request) else 'refundability_unresolved'
    kinds=scope['revenue_kinds']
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
    scope=request.get('semantic_scope')
    if scope is None:
        return None if _has_established_construction_definition(request) else 'finance_cost_scope_unresolved'
    costs=scope['cost_finance']
    definitions=dict(construction=request['budget']['base_evidence']['construction'])
    if not isinstance(costs,dict) or set(costs)!=set(definitions):
        return 'finance_cost_scope_unresolved'
    expected_periods=request['scenario']['periods'] or []
    for key,original in definitions.items():
        entry=costs[key]
        if not isinstance(entry,dict) or set(entry)!={'includes_finance','evidence_ref','periods','vat_basis'}:
            return 'finance_cost_scope_unresolved'
        if (not isinstance(entry['evidence_ref'],str) or not entry['evidence_ref'].strip()
                or entry['periods']!=expected_periods or original is None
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
    construction=request['budget']['base_evidence']['construction']
    return dict(version=VERSION,source_ref='explicit-offline-nonrefundable-disjoint-assumptions',
                revenue_kinds={},
                cost_finance={'construction':dict(includes_finance=False,evidence_ref='explicit-offline-cost:construction',
                    periods=deepcopy(request['scenario']['periods']),vat_basis=construction['vat_basis'])})


def convert_legacy_request(request):
    """Convert a pre-#371 request into the simplified single calculation contract."""
    from domain.finance.dev1_model import CONTRACT, MODEL
    converted = deepcopy(request)
    converted['contract_version'] = CONTRACT
    converted['model_version'] = MODEL
    budget = converted.get('budget')
    if isinstance(budget, dict):
        budget['coverage'] = 'partial'
        base = budget.get('base_evidence')
        if isinstance(base, dict):
            budget['base_evidence'] = {k: v for k, v in base.items() if k in ('general_sale', 'construction')}
        budget['revenues'] = {}
        budget['costs'] = {}
    scenario = converted.get('scenario')
    if isinstance(scenario, dict):
        scenario['commercial_price_krw_m2'] = None
    finance = converted.get('finance')
    if isinstance(finance, dict) and isinstance(finance.get('schedule'), list):
        for row in finance['schedule']:
            if isinstance(row, dict):
                row.pop('equity_distribution', None)
    scope = converted.get('semantic_scope')
    if isinstance(scope, dict):
        scope['revenue_kinds'] = {}
        cost_finance = scope.get('cost_finance')
        if isinstance(cost_finance, dict) and 'construction' in cost_finance:
            scope['cost_finance'] = {'construction': cost_finance['construction']}
    return converted
