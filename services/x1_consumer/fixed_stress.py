"""Conditional fixed stress on an immutable, current X1 finance view."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext
from datetime import datetime, timezone

from domain.quantity.c1_engine import number, ContractError
from services.data_adapter.service import digest
from .session import binding, calculate

VERSION = 'fixed-stress-1'
MODES = ('cost_only', 'delay_only', 'combined')
COST_SEMANTIC_BLOCKS = (
    'semantic_classification_required',
    'semantic_scope_unverified',
    'finance_cost_scope_unresolved',
    'finance_inclusive_cost_unsupported',
)
REV_SEMANTIC_BLOCKS = (
    'refundability_unresolved',
    'refundable_amount_unsupported',
)


def _is_semantic_blocked(semantic_code, pct, delay_months):
    if not semantic_code:
        return False
    cost_blocked = semantic_code in COST_SEMANTIC_BLOCKS
    rev_blocked = semantic_code in REV_SEMANTIC_BLOCKS
    return (
        (pct > 0 and cost_blocked)
        or (delay_months > 0 and rev_blocked)
        or (not cost_blocked and not rev_blocked)
    )


def _has_financing_baseline(base):
    if base.get('status') == 'calculated':
        return True
    scoped = base.get('scoped_metrics') or {}
    return scoped.get('finance_cost') is not None


def _parse_terms(terms, *, cost_default=True, delay_default=True, require_financing_confirmation=True):
    base_keys = {'version', 'sales_start', 'streams', 'financing_fixed'}
    optional_keys = {'other_revenues_unaffected'}
    ext_keys = {'mode', 'construction_increase_percent', 'receipt_delay_months'}
    if not isinstance(terms, dict) or terms.get('version') != VERSION:
        raise ValueError('stress_confirmation_required')
    if 'other_revenues_unaffected' in terms and terms['other_revenues_unaffected'] is not True:
        raise ValueError('stress_confirmation_required')
    keys = set(terms) - optional_keys
    if keys == base_keys:
        mode = 'combined' if (cost_default and delay_default) else ('cost_only' if cost_default else 'delay_only')
        pct = Decimal('10') if cost_default else Decimal('0')
        delay_months = 3 if delay_default else 0
    elif keys == base_keys | ext_keys:
        mode = terms['mode']
        if mode not in MODES:
            raise ValueError('stress_confirmation_required')
        raw_pct = terms['construction_increase_percent']
        raw_delay = terms['receipt_delay_months']
        if isinstance(raw_pct, bool) or not isinstance(raw_pct, (int, float)):
            raise ValueError('stress_confirmation_required')
        if type(raw_delay) is not int or not 0 <= raw_delay <= 60:
            raise ValueError('stress_confirmation_required')
        try:
            pct = Decimal(str(raw_pct))
        except InvalidOperation:
            raise ValueError('stress_confirmation_required') from None
        if not pct.is_finite() or pct < 0 or pct > 200 or pct.as_tuple().exponent < -2:
            raise ValueError('stress_confirmation_required')
        delay_months = raw_delay
        if mode == 'cost_only' and (pct <= 0 or delay_months != 0):
            raise ValueError('stress_confirmation_required')
        if mode == 'delay_only' and (pct != 0 or delay_months < 1):
            raise ValueError('stress_confirmation_required')
        if mode == 'combined' and (pct <= 0 or delay_months < 1):
            raise ValueError('stress_confirmation_required')
    else:
        raise ValueError('stress_confirmation_required')

    if type(terms.get('financing_fixed')) is not bool:
        raise ValueError('stress_confirmation_required')
    if require_financing_confirmation and terms['financing_fixed'] is not True:
        raise ValueError('stress_dependencies_unconfirmed')
    starts, streams = terms['sales_start'], terms['streams']
    if (not isinstance(starts, dict) or not isinstance(streams, list)
            or any(not isinstance(item, str) for item in streams) or len(set(streams)) != len(streams)):
        raise ValueError('stress_confirmation_required')
    if any(k != 'general_sale' for k in streams) or set(starts) != set(streams):
        raise ValueError('stress_confirmation_required')
    if delay_months > 0 and not streams:
        raise ValueError('stress_confirmation_required')
    return mode, pct, delay_months


def add_months(value, count):
    year, month = map(int, value.split('-'))
    year, month = divmod(year * 12 + month - 1 + count, 12)
    if year > 9999:
        raise ValueError('calendar_overflow')
    return f'{year:04d}-{month + 1:02d}'


def metrics(result):
    pre = result.get('pre_financing_summary') or {}
    if result['status'] != 'calculated':
        scoped = result.get('scoped_metrics') or {}
        return dict(
            revenue=scoped.get('revenue'),
            cost_before_finance=scoped.get('cost_before_finance'),
            scoped_margin_before_finance=scoped.get('scoped_margin_before_finance'),
            scoped_margin_after_finance=scoped.get('scoped_margin_after_finance'),
            construction_cost_coverage_ratio=scoped.get('construction_cost_coverage_ratio'),
            construction_and_financing_cost_coverage_ratio=scoped.get('construction_and_financing_cost_coverage_ratio'),
            additional_funding_required=scoped.get('additional_funding_required'),
            remaining_funds=scoped.get('remaining_funds'),
            finance_cost=scoped.get('finance_cost'),
            interest_paid=None,
            first_shortfall_month=None,
            first_shortfall_amount=None,
            maximum_cash_deficit=None,
            pre_financing_max_cash_shortfall=pre.get('maximum_cash_shortfall', scoped.get('pre_financing_max_cash_shortfall')),
            pre_financing_first_shortfall_month=pre.get('first_shortfall_month'),
            pre_financing_max_shortfall_month=pre.get('max_shortfall_month'),
            direct_construction=scoped.get('cost_before_finance'),
            closing_cash=None,
        )
    rows = result['periods']
    first = next((r for r in rows if r['cash_deficit'] > 0), None)
    economics = result['economics']
    return dict(revenue=economics['revenue'], cost_before_finance=economics['cost_before_finance'],
                scoped_margin_before_finance=economics['scoped_margin_before_finance'],
                scoped_margin_after_finance=economics['scoped_margin_after_finance'],
                construction_cost_coverage_ratio=economics['construction_cost_coverage_ratio'],
                construction_and_financing_cost_coverage_ratio=economics['construction_and_financing_cost_coverage_ratio'],
                additional_funding_required=economics['additional_funding_required'],
                remaining_funds=economics['remaining_funds'],
                finance_cost=economics['finance_cost'],
                interest_paid=sum(r['interest_paid'] for r in rows) if all(r.get('interest_paid') is not None for r in rows) else None,
                first_shortfall_month=first['month'] if first else None,
                first_shortfall_amount=first['cash_deficit'] if first else 0,
                maximum_cash_deficit=result['maximum_cash_deficit'],
                pre_financing_max_cash_shortfall=pre.get('maximum_cash_shortfall'),
                pre_financing_first_shortfall_month=pre.get('first_shortfall_month'),
                pre_financing_max_shortfall_month=pre.get('max_shortfall_month'),
                direct_construction=next(line['economic_total'] for line in result['lines'] if line['id'] == 'construction'),
                closing_cash=result['closing_cash'])


def _metric_reasons(before, after, after_result=None):
    reasons = {}
    ok = {key: before[key] is not None and after[key] is not None
          for key in ('revenue', 'cost_before_finance', 'finance_cost')}
    fin_reason = ('financing_cost_requires_debt_schedule'
                  if (after_result or {}).get('reason') == 'financing_cost_requires_debt_schedule'
                  else 'missing_financing_terms_or_schedule')

    def missing_combo(need_rev, need_cost, need_fin=False):
        missing = [
            name for name, needed, present in (
                ('rev', need_rev, ok['revenue']),
                ('cost', need_cost, ok['cost_before_finance']),
                ('fin', need_fin, ok['finance_cost']),
            ) if needed and not present
        ]
        if not missing:
            return None
        if missing == ['rev']:
            return 'missing_general_sale_revenue'
        if missing == ['cost']:
            return 'missing_construction_cost'
        if missing == ['fin']:
            return fin_reason
        if missing == ['rev', 'cost']:
            return 'missing_revenue_and_construction_cost'
        return 'missing_revenue_cost_or_financing'

    if not ok['revenue']:
        reasons['revenue'] = 'missing_general_sale_revenue'
    if not ok['cost_before_finance']:
        reasons['direct_construction'] = 'missing_construction_cost'
        reasons['cost_before_finance'] = 'missing_construction_cost'

    if margin_reason := missing_combo(True, True):
        reasons['scoped_margin_before_finance'] = margin_reason
        reasons['construction_cost_coverage_ratio'] = margin_reason
    elif before['construction_cost_coverage_ratio'] is None or after['construction_cost_coverage_ratio'] is None:
        reasons['construction_cost_coverage_ratio'] = 'zero_construction_cost'

    if before['pre_financing_max_cash_shortfall'] is None or after['pre_financing_max_cash_shortfall'] is None:
        reasons['pre_financing_max_cash_shortfall'] = 'missing_cash_flow_ledger_inputs'
    if not ok['finance_cost']:
        reasons['finance_cost'] = fin_reason

    if before['interest_paid'] is None or after['interest_paid'] is None:
        reasons['interest_paid'] = fin_reason if not ok['finance_cost'] else 'missing_monthly_cash_flow_ledger'

    after_fin_reason = missing_combo(True, True, True)
    for key in ('scoped_margin_after_finance', 'additional_funding_required', 'remaining_funds'):
        if after_fin_reason:
            reasons[key] = after_fin_reason
    if after_fin_reason:
        reasons['construction_and_financing_cost_coverage_ratio'] = after_fin_reason
    elif (before['construction_and_financing_cost_coverage_ratio'] is None
          or after['construction_and_financing_cost_coverage_ratio'] is None):
        reasons['construction_and_financing_cost_coverage_ratio'] = 'nonpositive_cost_and_finance_denominator'

    for key in ('first_shortfall_month', 'first_shortfall_amount', 'maximum_cash_deficit',
                'closing_cash'):
        if before[key] is None or after[key] is None:
            reasons[key] = fin_reason if fin_reason == 'financing_cost_requires_debt_schedule' else 'missing_cash_flow_ledger_inputs'
    return reasons


def increase_construction(request, pct):
    """Apply the existing fixed-stress cost assumption to a private request."""
    scenario = request['scenario']
    factor = (Decimal('100') + pct) / Decimal('100')
    pct_text = format(pct.normalize(), 'f')
    total = request.get('p33_construction_total')
    if total is not None:
        total['value'] = int((Decimal(total['value']) * factor).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        total.update(status='assumed', note=(total.get('note') or '') +
                     f' Stress assumption: direct construction increased {pct_text}%; source is baseline.')
    else:
        with localcontext() as ctx:
            ctx.prec = 80
            rate = format((Decimal(scenario['construction_rate_krw_m2']) * factor).normalize(), 'f')
        try:
            number(rate, 'construction_rate_krw_m2')
        except ContractError:
            raise ValueError('rate_precision_unrepresentable') from None
        scenario['construction_rate_krw_m2'] = rate
    evidence = request['budget']['base_evidence']['construction']
    evidence.update(status='assumed', note=(evidence.get('note') or '') +
                    f' Stress assumption: direct construction increased {pct_text}%; source is baseline.')


def mark_automatic(result):
    if result['state'] == 'calculated':
        result['assumption_provenance'].update(
            source='ax_default_scenario', actor='ax_server', user_confirmed=False)
    return result


def run(view, terms, cost=True, delay=True):
    """Terms are explicit user assumptions bound externally to the baseline run."""
    base = view.get('result')
    if ('calculation_state' in view and view['calculation_state'] != 'current') or base is None:
        raise ValueError('risk_baseline_not_calculable')
    if base.get('status') not in ('calculated', 'blocked_missing_inputs'):
        raise ValueError('risk_baseline_not_calculable')
    if (base.get('financing_constraints') or {}).get('state') == 'violated' or base.get('reason') == 'unsupported_interest_mode':
        raise ValueError('risk_baseline_not_calculable')
    mode, pct, delay_months = _parse_terms(
        terms,
        cost_default=cost,
        delay_default=delay,
        require_financing_confirmation=_has_financing_baseline(base),
    )
    semantic_code = base.get('semantic_reason')
    cost_semantic_block = semantic_code in COST_SEMANTIC_BLOCKS
    rev_semantic_block = semantic_code in REV_SEMANTIC_BLOCKS
    if _is_semantic_blocked(semantic_code, pct, delay_months):
        raise ValueError('risk_baseline_not_calculable')
    starts, streams = terms['sales_start'], terms['streams']
    request = deepcopy(view['request'])
    scenario = request['scenario']
    periods = scenario.get('periods') or []
    lines = {line['id']: line for line in (base.get('lines') or [])}
    gs_line = lines.get('general_sale') or {}
    con_line = lines.get('construction') or {}
    scoped_metrics = base.get('scoped_metrics') or {}
    has_cost = (
        not cost_semantic_block
        and con_line.get('economic_total') is not None
        and (base['status'] == 'calculated' or scoped_metrics.get('cost_before_finance') is not None)
    )
    gs_cash = gs_line.get('cash_total')
    gs_alloc = gs_line.get('allocations')
    has_delay = (not rev_semantic_block and bool(periods) and gs_line.get('economic_total') is not None
                 and gs_cash is not None and gs_cash > 0 and gs_alloc is not None)
    if delay_months > 0:
        if gs_line.get('economic_total') is not None and gs_cash == 0:
            raise ValueError('no_eligible_sales_cash')
        if not has_delay:
            if pct > 0:
                reason = 'missing_combined_stress_inputs' if not has_cost else 'combined_delay_shock_unavailable'
            elif gs_line.get('economic_total') is None:
                reason = 'missing_sales_revenue'
            else:
                reason = 'missing_receipt_schedule'
            return dict(state='not_calculable', reason=reason, overflow=[])
    if pct > 0 and not has_cost:
        reason = 'combined_cost_shock_unavailable' if delay_months > 0 else 'missing_construction_cost'
        return dict(state='not_calculable', reason=reason, overflow=[])
    if pct == 0 and delay_months == 0 and base['status'] != 'calculated' and not has_cost and gs_line.get('economic_total') is None:
        raise ValueError('risk_baseline_not_calculable')
    active = {name for name in ('general_sale',) if (lines.get(name) or {}).get('cash_total') is not None and lines[name]['cash_total'] > 0}
    project_schedule = request.get('project_schedule') or {}
    installments = project_schedule.get('payments')
    if delay_months > 0:
        if not active:
            raise ValueError('no_eligible_sales_cash')
        if set(streams) != active:
            raise ValueError('shared_weights_cannot_isolate_stream')
        overflow = []
        start_overflow = False
        for name in streams:
            start = starts[name]
            if start not in periods:
                raise ValueError('sale_start_or_link_unverified')
            if name == 'general_sale' and project_schedule.get('sale_start') not in (None, start):
                raise ValueError('sale_start_or_link_unverified')
            if any(amount and month < start for month, amount in
                   zip(periods, lines[name]['allocations'], strict=True)):
                raise ValueError('receipts_before_sales_start')
            target = add_months(start, delay_months)
            if target > periods[-1]:
                start_overflow = True
            for month, amount in zip(periods, lines[name]['allocations'], strict=True):
                if amount and add_months(month, delay_months) > periods[-1]:
                    overflow.append(dict(stream=name, month=add_months(month, delay_months), amount=str(amount)))
        if overflow:
            return dict(state='not_calculable', reason='receipt_horizon_overflow', overflow=overflow)
        if start_overflow:
            raise ValueError('sale_start_horizon_overflow')
        if installments is None:
            weights = scenario['receipt_weights']
            if len(weights) <= delay_months or any(Decimal(x) != 0 for x in weights[-delay_months:]):
                raise ValueError('shared_weight_tail_not_zero')
            scenario['receipt_weights'] = ['0'] * delay_months + weights[:-delay_months]
        if 'general_sale' in streams and project_schedule.get('sale_start'):
            project_schedule['sale_start'] = add_months(starts['general_sale'], delay_months)
            for payment in installments or ():
                target = add_months(payment['month'], delay_months)
                if target > periods[-1]:
                    # A positive ratio can round to zero won in the baseline.
                    raise ValueError('shared_weight_tail_not_zero')
                payment['month'] = target
        for name in streams:
            evidence = request['budget']['base_evidence'][name]
            evidence.update(status='assumed', note=(evidence.get('note') or '') +
                            f' Stress assumption: linked receipts delayed {delay_months} months; source is baseline.')
    if pct > 0:
        increase_construction(request, pct)
    result = calculate(request, binding(request))
    if result.get('status') not in ('calculated', 'blocked_missing_inputs'):
        return dict(state='not_calculable', reason=result.get('reason') or result['status'], overflow=[])
    if _is_semantic_blocked(result.get('semantic_reason'), pct, delay_months):
        return dict(state='not_calculable', reason=result.get('reason') or result.get('semantic_reason') or 'invalid_stress_input', overflow=[])
    if base['status'] == 'calculated' and result['status'] != 'calculated':
        return dict(state='not_calculable', reason=result.get('reason') or result['status'], overflow=[])
    before, after = metrics(base), metrics(result)
    differences = {key: (after[key] - value if type(value) is int and type(after[key]) is int else None)
                   for key, value in before.items()}
    metric_reasons = {} if (base['status'] == 'calculated' and result['status'] == 'calculated') else _metric_reasons(before, after, result)
    ledger_fields = ('month', 'opening_cash', 'receipts', 'payments',
                     'project_cf', 'cumulative_project_cf', 'financing_cf', 'closing_cash',
                     'cash_deficit', 'interest_paid', 'fees_paid')
    def ledger(value):
        if value.get('periods') is not None:
            return [dict((field, row.get(field)) for field in ledger_fields) for row in value['periods']]
        if value.get('project_cash_flow') is not None:
            rows = []
            for pcf in value['project_cash_flow']:
                row = {field: None for field in ledger_fields}
                row.update(month=pcf['month'], receipts=pcf['receipts'], payments=pcf['payments'],
                           project_cf=pcf['project_cf'], cumulative_project_cf=pcf['cumulative_project_cf'])
                rows.append(row)
            return rows
        sem = value.get('semantic_reason')
        value_lines = {line['id']: line for line in (value.get('lines') or [])}
        gs = None if sem in REV_SEMANTIC_BLOCKS else (value_lines.get('general_sale') or {}).get('allocations')
        con = None if sem in COST_SEMANTIC_BLOCKS else (value_lines.get('construction') or {}).get('allocations')
        if not periods or (gs is None and con is None):
            return []
        rows = []
        for idx, period_month in enumerate(periods):
            receipts = gs[idx] if gs is not None else None
            payments = con[idx] if con is not None else None
            project_cf = (receipts - payments) if (receipts is not None and payments is not None) else None
            row = {field: None for field in ledger_fields}
            row.update(month=period_month, receipts=receipts, payments=payments, project_cf=project_cf)
            rows.append(row)
        return rows
    def lines(value):
        sem = value.get('semantic_reason')
        blocked_side = 'cost' if sem in COST_SEMANTIC_BLOCKS else ('revenue' if sem in REV_SEMANTIC_BLOCKS else None)
        return {line['id']: {key: line[key] for key in ('side', 'economic_total', 'cash_total', 'allocations')}
                for line in value['lines'] if line.get('side') != blocked_side}
    return dict(state='calculated', reason=None, overflow=[], baseline=before, stress=after,
                monthly=dict(baseline=ledger(base), stress=ledger(result)),
                streams=dict(baseline=lines(base), stress=lines(result)),
                metric_reasons=metric_reasons,
                assumption_provenance=dict(version=VERSION, status='assumed',
                    source='user_confirmation', actor='session_user', created_at=datetime.now(timezone.utc).isoformat(),
                    baseline_input_hash=base['binding']['input_hash'],
                    mode=mode,
                    construction_increase_percent=format(pct.normalize(), 'f'),
                    receipt_delay_months=delay_months,
                    shifted_sales_start={name: add_months(start, delay_months) if delay_months > 0 else start
                                         for name, start in starts.items()}),
                delta=differences, binding=result['binding'], terms=deepcopy(terms),
                run_id=digest(dict(version=VERSION, baseline=base['binding'], request=request, terms=terms)),
                limitations=result['limitations'],
                unsupported={key: dict(value=None, reason='unsupported') for key in
                             ('pf_eligibility', 'financing_capacity', 'tranches')})
