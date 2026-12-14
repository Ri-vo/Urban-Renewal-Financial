"""P23 univariate and 2D sensitivity runs using the X1 session and comparison contracts."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
from domain.quantity.c1_engine import ContractError, number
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
}
GOALS = {'scoped_margin_after_finance', 'maximum_cash_deficit'}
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


def _extract_sensitivity_metrics(baseline, alternative, baseline_values, baseline_shortfall):
    """Extract common financial deltas and cash shortfall status from a validated view."""
    result = alternative['result']
    metrics = _summary_deltas(SENSITIVITY_METRICS, baseline_values, summary_values(alternative))
    scoped = baseline['result']['periods'] is None or result['periods'] is None
    if scoped:
        if not any(metrics[key]['reason'] is None for key in SCOPED_CANDIDATES):
            return None, 'missing_financial_inputs'
    elif (metrics['scoped_margin_after_finance']['reason'] is not None
          or metrics['maximum_cash_deficit']['reason'] is not None):
        return None, 'invalid_run_result'
    alternative_shortfall = first_shortfall(alternative)
    metrics['first_shortfall_month'] = dict(baseline=baseline_shortfall, alternative=alternative_shortfall)
    metrics['first_shortfall_status'] = dict(
        baseline=shortfall_status(baseline, baseline_shortfall),
        alternative=shortfall_status(alternative, alternative_shortfall),
    )
    return metrics, None


def _execute_sensitivity_run(entry, baseline, screening_service, request, *,
                             baseline_context, expected_changed, allowed_changed,
                             include_monthly_deficits=False):
    """Run one detached Pipeline alternative, validate binding/basis/changes, and extract metrics."""
    baseline_basis, baseline_values, baseline_shortfall = baseline_context
    try:
        fork = Pipeline(baseline['source'], request, baseline['mapping'], screening_service, trusted_pf=True)
        fork.attach_screening(fork.revision, baseline['screening_input'], baseline['rule_id'],
                              baseline['screening_mapping'])
        ticket = fork.begin()
        if not fork.accept(Pipeline.execute(ticket, screening_service)):
            return dict(entry, reason='invalid_run_binding')
        alternative = fork.view()
        if alternative['request'] != request or alternative['mapping'] != baseline['mapping']:
            return dict(entry, reason='invalid_run_binding')
        entry = dict(entry, run=run_context(alternative))
        if reason := _view_blocker(alternative) or _pair_blocker(baseline, alternative, baseline_basis=baseline_basis):
            return dict(entry, reason=reason)
        if not _periods_match(alternative):
            return dict(entry, reason='incompatible_periods')
        changed = set(_changed_paths(baseline['request'], alternative['request']))
        if not expected_changed.issubset(changed) or not changed.issubset(allowed_changed):
            return dict(entry, reason='unexpected_changed_inputs')
        metrics, err = _extract_sensitivity_metrics(baseline, alternative, baseline_values, baseline_shortfall)
        if err:
            return dict(entry, reason=err)
        out = dict(entry, state='calculated', metrics=metrics)
        if include_monthly_deficits:
            out['monthly_deficits'] = [
                {k: row[k] for k in ('month', 'cash_deficit')}
                for row in (alternative['result']['periods'] or [])
            ]
        return out
    except TimeoutError:
        return dict(entry, state='error', reason='calculation_timeout')
    except (KeyError, IndexError, TypeError, ValueError):
        return dict(entry, reason='invalid_or_incomplete_run')
    except Exception:
        return dict(entry, state='error', reason='calculation_failed')


def run_point(baseline, screening_service, variable, value, run_id, *, baseline_context, row_id=None):
    """Evaluate a point using a baseline validated by the session store."""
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
    if variable == 'interest_rate':
        mode = request['finance']['loan']['interest_mode']
        return dict(point, reason='financing_cost_requires_debt_schedule'
                    if mode == 'opening_balance_rate' else 'interest_rate_not_used_by_current_mode')
    from services.review_ui.pf_adoption import validate_calculation_bound
    try:
        validate_calculation_bound(baseline)
    except Exception:
        return dict(point, reason='pf_evidence_changed_or_unavailable')
    expected = set() if original == adjusted else {_dotted(path)}
    allowed = set(expected)
    # Preserve byte-level input identity for the zero-change control.
    if original != adjusted:
        request = _replace_path(request, path, value)
        if path == CONSTRUCTION_TOTAL[0]:
            evidence = dict(request['p33_construction_total'])
            evidence.pop('source_ref', None)
            evidence.update(status='assumed', note='Risk scenario value; baseline evidence remains unchanged.')
            request = _replace_path(request, ('p33_construction_total',), evidence)
            allowed |= {
                'p33_construction_total.status',
                'p33_construction_total.note',
                'p33_construction_total.source_ref',
            }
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
            allowed |= {
                'budget.base_evidence.general_sale.status',
                'budget.base_evidence.general_sale.note',
            }
    return _execute_sensitivity_run(
        point, baseline, screening_service, request,
        baseline_context=baseline_context, expected_changed=expected, allowed_changed=allowed,
        include_monthly_deficits=True,
    )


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
    met = [amount >= target if metric == 'scoped_margin_after_finance' else amount <= target for amount in amounts]
    for i, (left, right) in enumerate(zip(met, met[1:])):
        if left != right:
            return dict(left_run_id=ordered[i]['run_id'], right_run_id=ordered[i + 1]['run_id'])
    return None


def prepare_baseline(view):
    """Derive reusable values from the store's already validated detached view."""
    return _basis(view), summary_values(view), first_shortfall(view)


def prepare_expanded_reference_baseline(view, screening_service, *, bundle=None):
    """Build a detached Risk-only analytical baseline using eligible L2-L4 sale references.

    Preserves all existing valid prices and never mutates the authoritative Finance session.
    Returns ``(analytical_view, reference_assumptions)``. When no missing row can be resolved
    with an eligible expanded reference, returns ``(view, None)``.
    """
    from services.market_intelligence.sale_price_benchmark import (
        EXPANDED_BENCHMARK_LEVELS, resolve_project_sale_price_benchmarks,
    )

    request = deepcopy(view['request'])
    plan, scenario = request.get('plan') or {}, request.get('scenario') or {}
    if scenario.get('price_rows') is None:
        generated = [
            dict(row_id=f'studio-{i}', type_id=p['type_id'], units=p['units'], price_krw=None, floor='미지정')
            for i, p in enumerate(plan.get('products') or [])
            if isinstance(p, dict) and p.get('allocation') == 'general_sale'
            and isinstance(p.get('type_id'), str) and type(p.get('units')) is int and p['units'] > 0
        ]
        if generated:
            scenario['price_rows'] = generated
    rows = [r for r in (scenario.get('price_rows') or []) if isinstance(r, dict)]
    missing_ids = {r['row_id'] for r in rows if isinstance(r.get('row_id'), str) and r.get('price_krw') is None}
    if not missing_ids:
        return view, None

    stored_refs = ((request.get('sale_price_benchmarks') or {}).get('references') or {})
    candidates = {}
    unresolved = set()
    for rid in missing_ids:
        ref = stored_refs.get(rid)
        if (isinstance(ref, dict) and ref.get('eligibility_status') == 'reference_only'
                and ref.get('benchmark_level') in EXPANDED_BENCHMARK_LEVELS
                and type(ref.get('resolved_price_krw')) is int and ref['resolved_price_krw'] > 0):
            candidates[rid] = deepcopy(ref)
        else:
            unresolved.add(rid)
    if unresolved and bundle is not None:
        resolved = resolve_project_sale_price_benchmarks(
            view['source'], request, bundle=bundle, target_row_ids=unresolved,
        )
        for item in resolved.get('rows') or []:
            rid = item.get('row_id')
            if (rid in unresolved and item.get('eligibility_status') == 'reference_only'
                    and item.get('benchmark_level') in EXPANDED_BENCHMARK_LEVELS
                    and type(item.get('resolved_price_krw')) is int and item['resolved_price_krw'] > 0):
                candidates[rid] = {k: v for k, v in item.items() if k != 'reference_observations'}

    applied = []
    for row in rows:
        rid = row.get('row_id')
        if row.get('price_krw') is None and rid in candidates:
            ref = candidates[rid]
            row['price_krw'] = ref['resolved_price_krw']
            applied.append({
                'row_id': rid,
                'type_id': row.get('type_id'),
                'resolved_price_krw': ref['resolved_price_krw'],
                'benchmark_level': ref.get('benchmark_level'),
                'source_classification': ref.get('source_classification'),
                'source_date': ref.get('source_date'),
                'geographic_scope': ref.get('geographic_scope'),
                'temporal_scope': ref.get('temporal_scope'),
                'transaction_count': ref.get('transaction_count'),
                'complex_count': ref.get('complex_count'),
                'supporting_distribution_krw': ref.get('supporting_distribution_krw'),
            })
    if not applied:
        return view, None

    # Preserve as_of and vat_basis so comparison_basis stays identical to the authoritative baseline.
    gs = dict(request['budget']['base_evidence']['general_sale'])
    gs.update(
        status='assumed',
        note='Risk-only expanded market reference assumption; authoritative Finance scenario remains unchanged.',
    )
    request['budget']['base_evidence']['general_sale'] = gs
    fork = Pipeline(view['source'], request, view['mapping'], screening_service, trusted_pf=True)
    fork.attach_screening(fork.revision, view['screening_input'], view['rule_id'], view['screening_mapping'])
    ticket = fork.begin()
    if not fork.accept(Pipeline.execute(ticket, screening_service)):
        raise ValueError('invalid_run_binding')
    analytical = fork.view()
    if analytical['request'] != request or analytical['mapping'] != view['mapping']:
        raise ValueError('invalid_run_binding')
    validate_analysis_view(analytical)
    return analytical, {
        'mode': 'risk_expanded_sale_benchmark',
        'isolated_from_finance': True,
        'applied_rows': applied,
    }


def validate_analysis_view(view):
    """Check analysis eligibility without issuing a registered run reference."""
    from services.review_ui.pf_adoption import validate_calculation_bound
    try:
        validate_calculation_bound(view)
    except Exception:
        raise ValueError('pf_evidence_changed_or_unavailable') from None
    if reason := _view_blocker(view):
        raise ValueError(reason)
    first_shortfall(view)
    if view['result']['periods'] is not None:
        margin = summary_values(view)['scoped_margin_after_finance']
        if type(margin) is not int:
            raise ValueError('invalid_run_result')


def baseline_reference(envelope):
    """Use the live store envelope, never a caller-supplied calculation payload."""
    view = envelope['view']
    validate_analysis_view(view)
    identity = dict(session_id=envelope['session_id'], event_version=envelope['event_version'],
                    run=run_context(view))
    return dict(identity, run_id=digest(identity))


GRID_MAX_AXIS_POINTS = 9
GRID_MAX_CELLS = 49
GRID_MIN_PCT = Decimal('-90')
GRID_MAX_PCT = Decimal('200')
SCOPED_CANDIDATES = (
    'revenue',
    'cost_before_finance',
    'scoped_margin_before_finance',
    'pre_financing_max_cash_shortfall',
    'finance_cost',
)
SENSITIVITY_METRICS = tuple(sorted(GOALS)) + SCOPED_CANDIDATES


def parse_grid_pct(value):
    """Parse and canonicalize a percentage change for a 2D sensitivity axis."""
    if isinstance(value, bool) or type(value) not in (int, float, str, Decimal):
        raise ValueError('invalid_grid_pct')
    if isinstance(value, str) and (not value.strip() or len(value) > 16):
        raise ValueError('invalid_grid_pct')
    try:
        dec = Decimal(str(value).strip())
    except InvalidOperation:
        raise ValueError('invalid_grid_pct') from None
    if not dec.is_finite() or dec < GRID_MIN_PCT or dec > GRID_MAX_PCT or dec.as_tuple().exponent < -2:
        raise ValueError('invalid_grid_pct')
    if dec == 0:
        dec = Decimal('0')
    text = format(dec.normalize(), 'f')
    return dec, text


def inspect_grid_axes(request):
    """Inspect baseline eligibility for general sale price rows and direct construction cost."""
    scenario = request.get('scenario') or {}
    raw_rows = scenario.get('price_rows')
    rows = raw_rows if isinstance(raw_rows, list) else []
    eligible_indices = [
        idx for idx, row in enumerate(rows)
        if isinstance(row, dict)
        and type(row.get('price_krw')) is int and row['price_krw'] >= 0
        and type(row.get('units')) is int and row['units'] > 0
    ]
    eligible_units = sum(rows[idx]['units'] for idx in eligible_indices)
    sale_scope = dict(
        total_rows=len(rows),
        eligible_rows=len(eligible_indices),
        unavailable_rows=len(rows) - len(eligible_indices),
        eligible_units=eligible_units,
        available=len(eligible_indices) > 0,
    )

    total_entry = request.get('p33_construction_total')
    if total_entry is not None:
        raw_total = total_entry.get('value') if isinstance(total_entry, dict) else None
        valid_total = type(raw_total) is int and raw_total >= 0
        cost_scope = dict(
            mode='total',
            unit='KRW',
            baseline_value=raw_total if valid_total else None,
            available=valid_total,
        )
    else:
        raw_rate = scenario.get('construction_rate_krw_m2')
        valid_rate = False
        if type(raw_rate) in (int, str) and not (isinstance(raw_rate, str) and len(raw_rate) > 32):
            try:
                number(raw_rate, 'construction_rate_krw_m2')
                valid_rate = True
            except (ContractError, ValueError, TypeError):
                valid_rate = False
        cost_scope = dict(
            mode='rate',
            unit='KRW/m2',
            baseline_value=raw_rate if valid_rate else None,
            available=valid_rate,
        )
    return dict(sale_price=sale_scope, construction_cost=cost_scope, _eligible_indices=eligible_indices)


def run_grid_cell(baseline, screening_service, sale_pct, cost_pct, run_id, *,
                  baseline_context, axes_info):
    """Evaluate one 2D sensitivity cell with simultaneous sale-price and construction-cost changes."""
    _, baseline_values, baseline_shortfall = baseline_context
    sale_dec, sale_text = parse_grid_pct(sale_pct)
    cost_dec, cost_text = parse_grid_pct(cost_pct)
    cost_info = axes_info['construction_cost']
    sale_info = axes_info['sale_price']
    is_baseline = (sale_dec == 0 and cost_dec == 0)

    cell = dict(
        sale_price_pct=sale_text,
        construction_cost_pct=cost_text,
        applied_construction_value=cost_info['baseline_value'],
        applied_construction_unit=cost_info['unit'],
        is_baseline=is_baseline,
        reused_baseline=False,
        run_id=run_id,
        state='not_calculable',
        reason=None,
        run=None,
        metrics=None,
    )

    if is_baseline:
        try:
            metrics, err = _extract_sensitivity_metrics(baseline, baseline, baseline_values, baseline_shortfall)
            if err:
                return dict(cell, reason=err)
            return dict(cell, reused_baseline=True, state='calculated', run=run_context(baseline), metrics=metrics)
        except (KeyError, IndexError, TypeError, ValueError):
            return dict(cell, reason='invalid_or_incomplete_run')

    if sale_dec != 0 and not sale_info['available']:
        return dict(cell, reason='sale_price_baseline_unavailable')
    if cost_dec != 0 and not cost_info['available']:
        return dict(cell, reason='construction_cost_baseline_unavailable')

    request = deepcopy(baseline['request'])
    allowed, expected = set(), set()
    applied_cost_value = cost_info['baseline_value']

    if sale_dec != 0:
        sale_factor = (Decimal('100') + sale_dec) / Decimal('100')
        rows = request['scenario']['price_rows']
        for idx in axes_info['_eligible_indices']:
            old_price = rows[idx]['price_krw']
            new_price = int((Decimal(old_price) * sale_factor).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
            if new_price < 0:
                return dict(cell, reason='invalid_or_missing_point_input')
            rows[idx]['price_krw'] = new_price
            path_str = _dotted(('scenario', 'price_rows', idx, 'price_krw'))
            allowed.add(path_str)
            if new_price != old_price:
                expected.add(path_str)
        evidence = {**request['budget']['base_evidence']['general_sale'], 'status': 'assumed'}
        evidence['note'] = (
            f'scenario_only 2D sensitivity assumption: {sale_info["eligible_rows"]}/{sale_info["total_rows"]} '
            f'eligible general sale price rows scaled by {sale_text}%; '
            'the source_ref and as_of identify baseline evidence only.'
        )
        request['budget']['base_evidence']['general_sale'] = evidence
        allowed |= {'budget.base_evidence.general_sale.status', 'budget.base_evidence.general_sale.note'}

    if cost_dec != 0:
        cost_factor = (Decimal('100') + cost_dec) / Decimal('100')
        if cost_info['mode'] == 'total':
            total = dict(request['p33_construction_total'])
            old_total = total['value']
            new_total = int((Decimal(old_total) * cost_factor).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
            if new_total < 0:
                return dict(cell, reason='invalid_or_missing_point_input')
            total.pop('source_ref', None)
            total.update(
                value=new_total,
                status='assumed',
                note=f'2D sensitivity assumption: direct construction total scaled by {cost_text}%; baseline evidence remains unchanged.',
            )
            request['p33_construction_total'] = total
            applied_cost_value = new_total
            allowed |= {
                'p33_construction_total.value',
                'p33_construction_total.status',
                'p33_construction_total.note',
                'p33_construction_total.source_ref',
            }
            if new_total != old_total:
                expected.add('p33_construction_total.value')
        else:
            old_rate = request['scenario']['construction_rate_krw_m2']
            with localcontext() as ctx:
                ctx.prec = 80
                new_rate = format((Decimal(str(old_rate)) * cost_factor).normalize(), 'f')
            try:
                number(new_rate, 'construction_rate_krw_m2')
            except (ContractError, ValueError, TypeError):
                return dict(cell, reason='rate_precision_unrepresentable')
            request['scenario']['construction_rate_krw_m2'] = new_rate
            applied_cost_value = new_rate
            allowed.add('scenario.construction_rate_krw_m2')
            if new_rate != old_rate:
                expected.add('scenario.construction_rate_krw_m2')

    cell['applied_construction_value'] = applied_cost_value
    return _execute_sensitivity_run(
        cell, baseline, screening_service, request,
        baseline_context=baseline_context, expected_changed=expected, allowed_changed=allowed,
        include_monthly_deficits=False,
    )
