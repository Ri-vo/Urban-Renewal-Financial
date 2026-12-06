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


def _periods_match(view):
    if view['result']['periods'] is None:
        return True
    return [p['month'] for p in view['result']['periods']] == view['request']['scenario']['periods']


def _summary_deltas(keys, baseline_values, alternative_values):
    return {key: metric_delta(baseline_values[key], alternative_values[key])
            for key in keys}


def compare(baseline,alternative):
    """Pure calculation; no ranking, legal activation, UI/storage or source promotion."""
    try:
        a,b=baseline,alternative
        if reason := _view_blocker(a) or _view_blocker(b):
            return _blocked(reason)
        if reason := _pair_blocker(a, b):
            return _blocked(reason)
        if not _periods_match(a) or not _periods_match(b):
            return _blocked('incompatible_periods')
        av,bv=summary_values(a),summary_values(b)
        metrics=_summary_deltas(SUMMARY,av,bv)
        if not any(metric['reason'] is None for metric in metrics.values()):
            return _blocked('missing_financial_inputs')
        periods=[dict(month=pa['month'],metrics={k:metric_delta(pa[k],pb[k]) for k in MONTHLY})
                 for pa,pb in zip(a['result']['periods'] or [],b['result']['periods'] or [])]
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
