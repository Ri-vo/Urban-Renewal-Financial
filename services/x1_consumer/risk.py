"""P23 univariate runs using the X1 session and comparison contracts."""
from domain.quantity.c1_engine import number
from services.data_adapter.service import digest

from .comparison import (
    _basis, _changed_paths, _pair_blocker, _periods_match, _summary_deltas,
    _view_blocker, summary_values,
)
from .pipeline import Pipeline


# The input paths and representations match the current Composition editor.
AXES = {
    'sale_price': (('scenario', 'price_rows', 0, 'price_krw'), 'KRW/unit'),
    'construction_cost': (('scenario', 'construction_rate_krw_m2'), 'KRW/m2'),
    'interest_rate': (('finance', 'loan', 'annual_rate_bps', 'value'), 'bps_per_year'),
    'loan_limit': (('finance', 'loan', 'limit', 'value'), 'KRW'),
}
GOALS = {'project_profit', 'maximum_cash_deficit'}
# A baseline priced by an explicit document total varies that total, as P33 and Fixed Stress do.
CONSTRUCTION_TOTAL = (('p33_construction_total', 'value'), 'KRW')


def axis(variable, request):
    """Input path and unit of one axis in this baseline's own construction pricing basis."""
    if variable == 'construction_cost' and request.get('p33_construction_total') is not None:
        return CONSTRUCTION_TOTAL
    return AXES[variable]


def sale_target(request, row_id=None):
    """Index and row of the one price row a sale-price point varies (#299).

    Without an explicit ``row_id`` the first row stays the target, exactly as before.
    A named row must exist once and carry a positive integer unit count; otherwise
    the caller refuses the point instead of producing a number.
    """
    rows = request['scenario']['price_rows']
    if row_id is None:
        return 0, rows[0]
    matches = [index for index, row in enumerate(rows or []) if isinstance(row, dict) and row.get('row_id') == row_id]
    if len(matches) != 1:
        raise LookupError('risk_target_row_unavailable')
    row = rows[matches[0]]
    if type(row.get('units')) is not int or row['units'] <= 0:
        raise LookupError('risk_target_row_unavailable')
    return matches[0], row


def target_row(request, variable, row_id=None):
    """Echo the resolved sale-price target for display and reproduction; None when unresolved."""
    if variable != 'sale_price':
        return None
    try:
        _, row = sale_target(request, row_id)
        return {key: row.get(key) for key in ('row_id', 'type_id', 'floor', 'units')}
    except (KeyError, IndexError, TypeError, AttributeError, LookupError):
        return None


def _dotted(path):
    return ''.join(f'[{key}]' if type(key) is int else f'.{key}' for key in path).lstrip('.')


def point_value(variable, value, unit=None):
    """Canonicalize only for ordering and duplicate detection."""
    if variable != 'construction_cost' or unit == 'KRW':
        if type(value) is not int or value < 0:
            raise ValueError('invalid_point_value')
        return value
    if type(value) not in (str, int) or (isinstance(value, str) and len(value) > 32):
        raise ValueError('invalid_point_value')
    return number(value, 'construction_rate_krw_m2')


def run_context(view):
    return dict(binding=view['result']['binding'], mapping=view['mapping'],
                revision=view['revision'], request_sequence=view['request_sequence'],
                source_snapshot=view['snapshot_id'], source_mode=view['mode'],
                comparison_basis=_basis(view))


def first_shortfall(view):
    """Validate the deficit series before interpreting None as 'no shortage'."""
    result = view['result']
    if result['status'] == 'blocked_missing_inputs':
        return None
    rows = result['periods']
    if (result['currency'] != 'KRW' or result['period_unit'] != 'month'
            or result['input_snapshot'] != view['request'] or not rows
            or [row['month'] for row in rows] != view['request']['scenario']['periods']):
        raise ValueError('invalid_run_result')
    for row in rows:
        closing, deficit = row['closing_cash'], row['cash_deficit']
        if type(closing) is not int or type(deficit) is not int or deficit != max(0, -closing):
            raise ValueError('invalid_run_result')
    maximum = result['maximum_cash_deficit']
    if (type(maximum) is not int or maximum != max(row['cash_deficit'] for row in rows)
            or type(result['closing_cash']) is not int or result['closing_cash'] != rows[-1]['closing_cash']):
        raise ValueError('invalid_run_result')
    return next((row['month'] for row in rows if row['cash_deficit'] > 0), None)


def shortfall_status(view, month):
    """Tell a valid series without a shortage apart from an uncalculated one (#354).

    ``first_shortfall`` returns None in both cases, so the month alone cannot
    distinguish them; this sibling field carries that distinction. Call it only with
    the month ``first_shortfall(view)`` returned: that call rejects a non-blocked
    result without a valid series, which this function relies on.
    """
    if view['result']['status'] == 'blocked_missing_inputs':
        return 'not_calculated'
    return 'no_shortfall' if month is None else 'shortfall'


def _replace_path(container, path, value):
    """Copy just the containers on the modified path in the detached baseline view."""
    key, *rest = path
    updated = container.copy()
    updated[key] = _replace_path(container[key], rest, value) if rest else value
    return updated


def run_point(baseline, screening_service, variable, value, run_id, *, baseline_context, row_id=None):
    """Evaluate a point using a baseline validated by the session store."""
    baseline_basis, baseline_values, baseline_shortfall = baseline_context
    request = baseline['request']
    path, unit = axis(variable, request)
    point = dict(run_id=run_id, value=value, baseline_value=None, unit=unit,
                 state='not_calculable', reason=None, run=None, metrics=None, monthly_deficits=None)
    if variable == 'sale_price' and row_id is not None:
        try:
            index, _ = sale_target(request, row_id)
        except (KeyError, IndexError, TypeError, AttributeError, LookupError):
            return dict(point, reason='risk_target_row_unavailable')
        path = ('scenario', 'price_rows', index, 'price_krw')
    try:
        container = request
        for key in path[:-1]:
            container = container[key]
        original = point_value(variable, container[path[-1]], unit)
        point['baseline_value'] = container[path[-1]]
        adjusted = point_value(variable, value, unit)
    except (KeyError, IndexError, TypeError, ValueError):
        return dict(point, reason='invalid_or_missing_point_input')
    from services.review_ui.pf_adoption import validate_bound
    try:
        validate_bound(baseline)
    except Exception:
        return dict(point, reason='pf_evidence_changed_or_unavailable')
    if variable == 'interest_rate' and request['finance']['loan']['interest_mode'] != 'opening_balance_rate':
        return dict(point, reason='interest_rate_not_used_by_current_mode')
    if variable == 'loan_limit' and baseline_values['peak_debt_before_repayment'] is not None and adjusted < baseline_values['peak_debt_before_repayment']:
        return dict(point, reason='loan_limit_below_scheduled_borrowing')
    # Preserve byte-level input identity for the zero-change control.
    if original != adjusted:
        request = _replace_path(request, path, value)
        if variable in ('interest_rate', 'loan_limit'):
            key = 'annual_rate_bps' if variable == 'interest_rate' else 'limit'
            evidence = dict(request['finance']['loan'][key])
            evidence.pop('source_ref', None)
            evidence.update(status='assumed', note='Risk scenario value; baseline evidence remains unchanged.')
            request = _replace_path(request, ('finance', 'loan', key), evidence)
        if path == CONSTRUCTION_TOTAL[0]:
            evidence = dict(request['p33_construction_total'])
            evidence.pop('source_ref', None)
            evidence.update(status='assumed', note='Risk scenario value; baseline evidence remains unchanged.')
            request = _replace_path(request, ('p33_construction_total',), evidence)
        if variable == 'sale_price':
            # The baseline notice remains the evidence for the *original* unit price.
            # The changed price and resulting receipts are a scenario assumption,
            # not a second observation from that notice.
            row = request['scenario']['price_rows'][path[2]]
            evidence = {**request['budget']['base_evidence']['general_sale'], 'status': 'assumed'}
            # Without a named row the note stays byte-identical to the earlier first-row note.
            label, detail = ('first price row', '') if row_id is None else (
                'selected price row',
                f" (type {row.get('type_id') or 'unspecified'}, floor {row.get('floor') or 'unspecified'})")
            evidence['note'] = (
                f'scenario_only Risk assumption: {label} '
                f"{row.get('row_id') or '#1'} changed from {original} to {adjusted} KRW/unit{detail}; "
                'the source_ref and as_of identify baseline evidence only, '
                'not an observed price for this alternative; other rows are unchanged.'
            )
            request = _replace_path(request, ('budget', 'base_evidence', 'general_sale'), evidence)
    try:
        fork = Pipeline(baseline['source'], request, baseline['mapping'], screening_service, trusted_pf=True)
        fork.attach_screening(fork.revision, baseline['screening_input'], baseline['rule_id'],
                              baseline['screening_mapping'])
        ticket = fork.begin()
        if not fork.accept(Pipeline.execute(ticket, screening_service)):
            return dict(point, reason='invalid_run_binding')
        alternative = fork.view()
        if alternative['request'] != request or alternative['mapping'] != baseline['mapping']:
            return dict(point, reason='invalid_run_binding')
        point['run'] = run_context(alternative)
        result = alternative['result']
        if result.get('financing_constraints', {}).get('state') == 'violated':
            return dict(point, reason=result.get('reason', 'financing_constraint_violated'))
        if reason := _view_blocker(alternative) or _pair_blocker(baseline, alternative, baseline_basis=baseline_basis):
            return dict(point, reason=reason)
        if not _periods_match(alternative):
            return dict(point, reason='incompatible_periods')
        changed_path = _dotted(path)
        changed = set(_changed_paths(baseline['request'], alternative['request']))
        expected = set() if original == adjusted else {changed_path}
        if original != adjusted and variable == 'sale_price':
            # Only the evidence classification/note may accompany this one
            # financial input change. Keep every other field immutable.
            allowed = expected | {
                'budget.base_evidence.general_sale.status',
                'budget.base_evidence.general_sale.note',
            }
            if not expected.issubset(changed) or not changed.issubset(allowed):
                return dict(point, reason='unexpected_changed_inputs')
        elif original != adjusted and (variable in ('interest_rate', 'loan_limit') or path == CONSTRUCTION_TOTAL[0]):
            prefix = ('p33_construction_total' if path == CONSTRUCTION_TOTAL[0] else
                      'finance.loan.' + ('annual_rate_bps' if variable == 'interest_rate' else 'limit'))
            allowed = expected | {prefix + '.status', prefix + '.note', prefix + '.source_ref'}
            if not expected.issubset(changed) or not changed.issubset(allowed):
                return dict(point, reason='unexpected_changed_inputs')
        elif changed != expected:
            return dict(point, reason='unexpected_changed_inputs')
        metrics = _summary_deltas(sorted(GOALS), baseline_values, summary_values(alternative),
                                  baseline['request']['budget']['coverage'] == 'partial')
        scoped = baseline['result']['periods'] is None or result['periods'] is None
        if scoped:
            candidates = ('revenue', 'cost_before_finance', 'finance_cost', 'peak_debt_before_repayment')
            extra = _summary_deltas(candidates, baseline_values, summary_values(alternative), False)
            if not any(item['reason'] is None for item in extra.values()):
                return dict(point, reason='missing_financial_inputs')
            metrics.update(extra)
        if not scoped and (metrics['project_profit']['reason'] not in (None, 'partial_coverage')
                or metrics['maximum_cash_deficit']['reason'] is not None):
            return dict(point, reason='invalid_run_result')
        alternative_shortfall = first_shortfall(alternative)
        metrics['first_shortfall_month'] = dict(baseline=baseline_shortfall,
                                               alternative=alternative_shortfall)
        metrics['first_shortfall_status'] = dict(baseline=shortfall_status(baseline, baseline_shortfall),
                                                alternative=shortfall_status(alternative, alternative_shortfall))
        monthly_deficits = [{k: row[k] for k in ('month', 'cash_deficit')} for row in (result['periods'] or [])]
        return dict(point, state='calculated', metrics=metrics, monthly_deficits=monthly_deficits)
    except TimeoutError:
        return dict(point, state='error', reason='calculation_timeout')
    except (KeyError, IndexError, TypeError, ValueError):
        return dict(point, reason='invalid_or_incomplete_run')
    except Exception:
        return dict(point, state='error', reason='calculation_failed')


def boundary_candidate(variable, points, goal):
    if goal is None:
        return None
    metric, target = goal['metric'], goal['target']
    if any(point['state'] != 'calculated' or point['metrics'][metric]['alternative'] is None
           for point in points):
        return None
    ordered = sorted(points, key=lambda point: point_value(variable, point['value']))
    amounts = [point['metrics'][metric]['alternative'] for point in ordered]
    if amounts != sorted(amounts) and amounts != sorted(amounts, reverse=True):
        return None
    met = [amount >= target if metric == 'project_profit' else amount <= target for amount in amounts]
    for i, (left, right) in enumerate(zip(met, met[1:])):
        if left != right:
            return dict(left_run_id=ordered[i]['run_id'], right_run_id=ordered[i + 1]['run_id'])
    return None


def prepare_baseline(view):
    """Derive reusable values from the store's already validated detached view."""
    return _basis(view), summary_values(view), first_shortfall(view)


def baseline_reference(envelope):
    """Use the live store envelope, never a caller-supplied calculation payload."""
    view = envelope['view']
    from services.review_ui.pf_adoption import validate_bound
    try:
        validate_bound(view)
    except Exception:
        raise ValueError('pf_evidence_changed_or_unavailable') from None
    if reason := _view_blocker(view):
        raise ValueError(reason)
    first_shortfall(view)
    if view['result']['periods'] is not None:
        profit = summary_values(view)['project_profit']
        if view['request']['budget']['coverage'] != 'partial' and type(profit) is not int:
            raise ValueError('invalid_run_result')
    identity = dict(session_id=envelope['session_id'], event_version=envelope['event_version'],
                    run=run_context(view))
    return dict(identity, run_id=digest(identity))
