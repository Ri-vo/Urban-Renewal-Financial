"""P6 candidate: same-Site scenario deltas, with conservative numeric suppression."""
from copy import deepcopy
from .client import valid_view
from services.data_adapter.service import digest

MONTHLY=('receipts','payments','project_cf','financing_cf','closing_cash',
         'interest_paid','fees_paid')
SUMMARY=('revenue','cost_before_finance','finance_cost','scoped_margin_before_finance',
         'scoped_margin_after_finance','additional_funding_required','remaining_funds',
         'pre_financing_max_cash_shortfall','closing_cash','maximum_cash_deficit')


def _blocked(reason):
    return dict(contract_version='x1-comparison-candidate-1',state='not_comparable',reason=reason,
                pair_id=None,metrics=None,periods=None,scope='scenario_only',legal_status='needs_expert')


def _basis(view):
    request=view['request'];budget=request['budget']
    # Rates/amounts/weights can change; accounting meaning, unit and horizon cannot.
    return dict(currency=request['scenario']['currency'],periods=request['scenario']['periods'],
        plan_id=request['plan']['plan_id'],scenario_id=request['scenario']['scenario_id'],
        reference_date=request['plan']['reference_date'],model=request['model_version'],
        quantity_definition={k:request['plan'][k] for k in ('scope','area_unit','area_partition','construction_basis','source_version')},
        contract=request['contract_version'],scope_note=budget['scope_note'],coverage=budget['coverage'],
        semantic_scope=request.get('semantic_scope'),
        base_definitions={k:(v['as_of'],v['vat_basis']) for k,v in budget['base_evidence'].items()},
        stream_definitions={kind:{k:(v['basis_note'],v['vat_basis'],v['economic_total']['as_of'],v['cash_total']['as_of']) if v is not None else None for k,v in budget[kind].items()}
                            for kind in ('revenues','costs')},
        borrower=request['finance']['loan'].get('borrower_id'),
        purpose=request['finance']['loan'].get('purpose'),
        interest_mode=request['finance']['loan']['interest_mode'])


def summary_values(view):
    """Extract comparison metrics from a calculated view without validating it."""
    result=view['result']
    if result['status'] == 'blocked_missing_inputs':
        return {key: result.get('scoped_metrics', {}).get(key) for key in SUMMARY}
    values={k:result['economics'][k] for k in SUMMARY[:7]}
    pre = result.get('pre_financing_summary') or {}
    values.update(
        pre_financing_max_cash_shortfall=pre.get('maximum_cash_shortfall'),
        closing_cash=result['closing_cash'],
        maximum_cash_deficit=result['maximum_cash_deficit'],
    )
    return values


_values = summary_values  # Preserve the existing import path.


def _changed_paths(a,b,path=''):
    if isinstance(a,dict) and isinstance(b,dict):
        return [p for key in sorted(set(a)|set(b)) for p in _changed_paths(a.get(key),b.get(key),f'{path}.{key}'.lstrip('.'))]
    if isinstance(a,list) and isinstance(b,list) and len(a)==len(b):
        return [p for i,(x,y) in enumerate(zip(a,b)) for p in _changed_paths(x,y,f'{path}[{i}]')]
    return [] if type(a) is type(b) and a==b else [path]


def metric_delta(a,b,reason=None):
    """Return alternative minus baseline, suppressing non-integers or a stated reason."""
    if reason or type(a) is not int or type(b) is not int:
        return dict(baseline=None,alternative=None,delta=None,reason=reason or 'missing_or_invalid_numeric_value')
    return dict(baseline=a,alternative=b,delta=b-a,reason=None)


_delta = metric_delta  # Preserve the existing import path.


def _view_blocker(view):
    if view['calculation_state'] != 'current':
        return 'run_not_current'
    if view['source_state'] not in ('ready', 'partial', 'missing_fields'):
        return 'source_not_available'
    if not valid_view(view):
        return 'invalid_run_binding'
    if view['result']['status'] != 'calculated' and not view['result'].get('scoped_metrics'):
        return 'missing_financial_inputs'
    return None


def _comparable_basis(basis):
    """Strip provenance timestamps/refs so scenarios with identical accounting rules compare across edits."""
    normalized = deepcopy(basis)
    normalized['base_definitions'] = {
        k: vat for k, (_as_of, vat) in (normalized.get('base_definitions') or {}).items()
    }
    scope = normalized.get('semantic_scope')
    if isinstance(scope, dict):
        scope.pop('source_ref', None)
        cost_finance = scope.get('cost_finance')
        if isinstance(cost_finance, dict):
            for entry in cost_finance.values():
                if isinstance(entry, dict):
                    entry.pop('evidence_ref', None)
    return normalized


def _pair_blocker(a, b, *, baseline_basis=None):
    if (a['mapping']['site_id'], a['request']['plan']['site_id']) != (
            b['mapping']['site_id'], b['request']['plan']['site_id']):
        return 'different_site'
    if (a['snapshot_id'], a['mode'], a['source']['source_version'], a['mapping']['site_version']) != (
            b['snapshot_id'], b['mode'], b['source']['source_version'], b['mapping']['site_version']):
        return 'different_source_snapshot'
    if (a['request'].get('p33_construction_total') is None) != (b['request'].get('p33_construction_total') is None):
        return 'incompatible_definition_unit_or_horizon'
    if baseline_basis is None:
        if _comparable_basis(_basis(a)) != _comparable_basis(_basis(b)):
            return 'incompatible_definition_unit_or_horizon'
    elif baseline_basis != _basis(b):
        return 'incompatible_definition_unit_or_horizon'
    return None


def _mandatory_pair_blocker(a, b):
    """Pair-level identity, snapshot, contract, and core accounting safeguards."""
    if (a['mapping']['site_id'], a['request']['plan']['site_id']) != (
            b['mapping']['site_id'], b['request']['plan']['site_id']):
        return 'different_site'
    if (a['snapshot_id'], a['mode'], a['source']['source_version'], a['mapping']['site_version']) != (
            b['snapshot_id'], b['mode'], b['source']['source_version'], b['mapping']['site_version']):
        return 'different_source_snapshot'
    ra, rb = a['request'], b['request']
    core = lambda req: (
        req['contract_version'], req['model_version'],
        req['scenario']['currency'], req['plan']['plan_id'], req['scenario']['scenario_id'],
        req['plan']['reference_date'], req['plan']['scope'], req['plan']['area_unit'],
        req['plan']['source_version'], req['budget']['scope_note'],
    )
    if core(ra) != core(rb):
        return 'incompatible_definition_unit_or_horizon'
    return None


def _stream_sig(streams):
    return {
        k: (v['basis_note'], v['vat_basis'], v['economic_total']['as_of'], v['cash_total']['as_of']) if v is not None else None
        for k, v in (streams or {}).items()
    }


def _construction_sig(req):
    plan, budget = req['plan'], req['budget']
    total_mode = req.get('p33_construction_total') is not None
    plan_sig = ('total',) if total_mode else ('rate', plan.get('construction_basis'), plan.get('area_partition'))
    base_vat = (budget.get('base_evidence') or {}).get('construction', {}).get('vat_basis')
    scope = req.get('semantic_scope')
    cf_con = (scope.get('cost_finance') or {}).get('construction') if isinstance(scope, dict) else None
    sem_con = {k: v for k, v in cf_con.items() if k not in ('evidence_ref', 'periods')} if isinstance(cf_con, dict) else cf_con
    return (plan_sig, base_vat, _stream_sig(budget.get('costs')), sem_con)


def _revenue_sig(req):
    budget = req['budget']
    base_vat = (budget.get('base_evidence') or {}).get('general_sale', {}).get('vat_basis')
    scope = req.get('semantic_scope')
    rev_kinds = scope.get('revenue_kinds') if isinstance(scope, dict) else None
    return (base_vat, _stream_sig(budget.get('revenues')), rev_kinds)


def _financing_sig(req):
    loan = req['finance']['loan']
    mode = (req['finance'].get('cost_assumption') or {}).get('mode')
    return (loan.get('borrower_id'), loan.get('purpose'), loan.get('interest_mode'), mode)


def _finance_uses_periods(req):
    mode = (req['finance'].get('cost_assumption') or {}).get('mode')
    return mode not in ('total', 'excluded', 'unknown', 'range')


def _period_reason(ra, rb):
    pa, pb = ra['scenario'].get('periods') or [], rb['scenario'].get('periods') or []
    if pa and pa == pb:
        return None
    if not pa and not pb:
        return 'missing_or_invalid_numeric_value'
    if not pa:
        return 'baseline_period_unknown'
    if not pb:
        return 'alternative_period_unknown'
    return 'incompatible_periods'


def _metric_reasons(ra, rb, av, bv):
    cost_ok = _construction_sig(ra) == _construction_sig(rb)
    rev_ok = _revenue_sig(ra) == _revenue_sig(rb)
    cov_ok = ra['budget']['coverage'] == rb['budget']['coverage']
    fin_ok = _financing_sig(ra) == _financing_sig(rb)
    p_reason = _period_reason(ra, rb)
    fin_p_reason = p_reason if (p_reason and (_finance_uses_periods(ra) or _finance_uses_periods(rb))) else None

    def check(key, *, rev=False, cost=False, cov=False, fin=False, period=None):
        if period:
            return period
        if rev and not rev_ok:
            return 'incompatible_revenue_scope'
        if cost and not cost_ok:
            return 'incompatible_construction_cost_basis'
        if cov and not cov_ok:
            return 'incompatible_budget_scope'
        if type(av[key]) is not int or type(bv[key]) is not int:
            return None
        if fin and not fin_ok:
            return 'incompatible_financing_basis'
        return None

    reasons = {
        'revenue': check('revenue', rev=True),
        'cost_before_finance': check('cost_before_finance', cost=True),
        'scoped_margin_before_finance': check('scoped_margin_before_finance', rev=True, cost=True, cov=True),
        'finance_cost': check('finance_cost', fin=True, period=fin_p_reason),
        'scoped_margin_after_finance': check('scoped_margin_after_finance', rev=True, cost=True, cov=True, fin=True, period=fin_p_reason),
        'additional_funding_required': check('additional_funding_required', rev=True, cost=True, cov=True, fin=True, period=fin_p_reason),
        'remaining_funds': check('remaining_funds', rev=True, cost=True, cov=True, fin=True, period=fin_p_reason),
        'pre_financing_max_cash_shortfall': check('pre_financing_max_cash_shortfall', rev=True, cost=True, cov=True, period=p_reason),
        'closing_cash': check('closing_cash', rev=True, cost=True, cov=True, fin=True, period=p_reason),
        'maximum_cash_deficit': check('maximum_cash_deficit', rev=True, cost=True, cov=True, fin=True, period=p_reason),
    }
    monthly_ok = p_reason is None and cost_ok and rev_ok and cov_ok and fin_ok
    return reasons, monthly_ok


def _periods_match(view):
    if view['result']['periods'] is None:
        return True
    return [p['month'] for p in view['result']['periods']] == view['request']['scenario']['periods']


def _summary_deltas(keys, baseline_values, alternative_values, reasons=None):
    return {key: metric_delta(baseline_values[key], alternative_values[key], (reasons or {}).get(key))
            for key in keys}


def compare(baseline,alternative):
    """Pure calculation; no ranking, legal activation, UI/storage or source promotion."""
    try:
        a,b=baseline,alternative
        if reason := _view_blocker(a) or _view_blocker(b):
            return _blocked(reason)
        if reason := _mandatory_pair_blocker(a, b):
            return _blocked(reason)
        if not _periods_match(a) or not _periods_match(b):
            return _blocked('incompatible_periods')
        av,bv=summary_values(a),summary_values(b)
        reasons, monthly_ok = _metric_reasons(a['request'], b['request'], av, bv)
        metrics=_summary_deltas(SUMMARY,av,bv,reasons)
        if not any(metric['reason'] is None for metric in metrics.values()):
            incompat = any(
                type(av[k]) is int and type(bv[k]) is int and metrics[k]['reason'] != 'missing_or_invalid_numeric_value'
                for k in SUMMARY
            )
            return _blocked('incompatible_definition_unit_or_horizon' if incompat else 'missing_financial_inputs')
        periods=(
            [dict(month=pa['month'],metrics={k:metric_delta(pa[k],pb[k]) for k in MONTHLY})
             for pa,pb in zip(a['result']['periods'] or [],b['result']['periods'] or [])]
            if monthly_ok and a['result']['periods'] and b['result']['periods'] else []
        )
        identities=[dict(binding=deepcopy(v['result']['binding']),revision=v['revision'],request_sequence=v['request_sequence'],
            source_snapshot=v['snapshot_id']) for v in (a,b)]
        # Each run's own integer value, kept even when the paired delta is suppressed (#295).
        independent={side:{k:(v[k] if type(v[k]) is int else None)
                           for k in SUMMARY}
                     for side,v in (('baseline',av),('alternative',bv))}
        return dict(contract_version='x1-comparison-candidate-1',state='comparable',reason=None,
            pair_id=digest(dict(identities=identities,metrics=metrics,periods=periods)),
            identities=identities,metrics=metrics,independent_values=independent,periods=periods,currency='KRW',
            changed_input_paths=_changed_paths(a['request'],b['request']),
            delta_definition='alternative_minus_baseline',scope='scenario_only',legal_status='needs_expert')
    except (KeyError,TypeError,ValueError,AttributeError,IndexError):
        return _blocked('invalid_or_incomplete_comparison_input')


def comparison_current(result,baseline,alternative):
    current=compare(baseline,alternative)
    return current['state']=='comparable' and result==current
