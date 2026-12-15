"""Detached expected schedule and financing assumptions shared by AX and Finance."""
from copy import deepcopy
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from domain.finance.dev1_model import month
from services.x1_consumer import session
from services.x1_consumer.finance_input import sync_construction_semantic_scope

from .economics import decimal

POLICY = 'ax_expected_report_v1'
STANDARD_DURATION = 36
STANDARD_RATE_BPS = 650
CD_SPREAD_BPS = 350


def _shift(value, offset):
    year, zero_month = divmod(month(value) - 1 + offset, 12)
    return f'{year:04d}-{zero_month + 1:02d}'


def _assumed(value, day, note, unit='KRW'):
    return dict(value=value, unit=unit, status='assumed', as_of=day, source_ref=POLICY, note=note)


def _known(weights):
    return isinstance(weights, list) and any(value is not None for value in weights)


def fill_schedule(request, project):
    scenario, finance = request['scenario'], request['finance']
    schedule = dict(request.get('project_schedule') or
                    dict(construction_start=None, construction_end=None, sale_start=None, payments=None))
    duration = (request.get('construction_benchmark') or {}).get('duration') or {}
    months = duration.get('adopted_months') or STANDARD_DURATION
    day = request['plan']['reference_date']
    stage = ((project.get('basic_information') or {}).get('fields') or {}).get('현 사업추진단계') or ''
    lead = 0 if any(token in stage for token in ('착공', '공사', '준공')) else 6 if '관리처분' in stage else 12
    periods = scenario.get('periods')
    if not periods and (any((row.get(key) or {}).get('value') is not None
                            for row in finance.get('schedule') or []
                            for key in ('interest_paid', 'fees_paid', 'debt_draw', 'principal_repayment',
                                        'equity_injection', 'equity_distribution'))
                        or _known(scenario.get('receipt_weights'))
                        or _known(scenario.get('payment_weights'))):
        return None
    first = (periods or [None])[0] or (finance.get('opening_balance_date') or day)[:7]
    start, end = schedule['construction_start'], schedule['construction_end']
    if start is None:
        start = _shift(end, 1 - months) if end else _shift(first, 0 if periods else lead)
    if end is None:
        end = _shift(start, months - 1)
    # A user-provided horizon is a constraint, including when it is too short for a median.
    if periods and (start not in periods or end not in periods):
        start = schedule['construction_start'] or first
        end = schedule['construction_end'] or periods[-1]
    span = month(end) - month(start) + 1
    if span <= 0 or not 0 <= month(end) - month(first) < 120:
        return None
    explicit_receipt_start = next((period for period, weight in zip(periods or [], scenario.get('receipt_weights') or [])
                                   if decimal(weight) and decimal(weight) > 0), None)
    sale_start = schedule['sale_start'] or explicit_receipt_start or _shift(start, (span - 1) // 3)
    if not periods:
        last = max(end, sale_start, *(row['month'] for row in (schedule['payments'] or []) if row.get('month')))
        horizon = month(last) - month(first) + 1
        if not 1 <= horizon <= 120:
            return None
        scenario['periods'] = periods = [_shift(first, i) for i in range(horizon)]
        sync_construction_semantic_scope(request, create_if_missing=False)
    if start not in periods or end not in periods or sale_start not in periods:
        return None
    schedule.update(construction_start=start, construction_end=end, sale_start=sale_start)
    std_receipts = schedule['payments'] is None and not _known(scenario.get('receipt_weights'))
    if std_receipts:
        balance = max(sale_start, end)
        installment = _shift(sale_start, (month(balance) - month(sale_start)) // 2)
        schedule['payments'] = [dict(kind=kind, month=due, bps=bps) for kind, due, bps in (
            ('deposit', sale_start, 1000), ('installment', installment, 6000), ('balance', balance, 3000))]
    std_cost = not _known(scenario.get('payment_weights'))
    if std_cost:
        weights = session._expected_payment_pattern_bps(periods, start, end, 'mid_concentrated')
        if weights is not None:
            scenario['payment_weights'] = [f'{Decimal(value) / 10_000:.4f}' for value in weights]
    request['project_schedule'] = schedule
    return dict(status='assumed', policy=POLICY, reference_date=day, stage=stage, preconstruction_months=lead,
                construction_months=span, construction_start=start, construction_end=end, sale_start=sale_start,
                duration_basis=(duration if span == duration.get('adopted_months') else
                                'existing_milestones_or_horizon' if span != STANDARD_DURATION else
                                'standard_scenario'),
                receipt_pattern='10/60/30' if std_receipts else None,
                construction_payment_pattern='mid_concentrated' if std_cost else None)


def financing_rate(request, macro, project_pf=None):
    day = request['plan']['reference_date']
    bound = (request['finance']['loan'].get('annual_rate_bps') or {})
    if type(bound.get('value')) is int and bound['value'] >= 0:
        return bound['value'], dict(basis='existing_rate', source=bound)
    if project_pf:
        return project_pf['value'], dict(basis='eligible_project_pf_rate', source=project_pf['provenance'])
    history = next((value.get('observations') or [] for value in (macro or {}).get('series', [])
                    if value.get('indicator_id') == 'cd_91_day'), [])
    latest = [row for row in (macro or {}).get('observations', [])
              if row.get('indicator_id') == 'cd_91_day' and row.get('unit') == 'annual_percent']
    cd = max((row for row in history or latest if row.get('observation_date') and
              row['observation_date'] <= day and
              (date.fromisoformat(day) - date.fromisoformat(row['observation_date'])).days <= 90),
             key=lambda row: row['observation_date'], default=None)
    rate = decimal(cd.get('rate_percent')) if cd else None
    if rate is not None and rate >= 0:
        bps = int((rate * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        return bps + CD_SPREAD_BPS, dict(basis='ecos_cd91_plus_standard_spread', source=cd, spread_bps=CD_SPREAD_BPS)
    return STANDARD_RATE_BPS, dict(basis='standard_scenario', reference_date=day)


def fill_financing(request, base, macro, project_pf=None):
    """Translate estimated funding exposure into DEV1 interest-only flows."""
    scenario, finance = request['scenario'], request['finance']
    periods = scenario.get('periods') or []
    if not periods:
        return None
    mode = (finance.get('cost_assumption') or {}).get('mode') or 'monthly'
    if mode == 'total':
        terms = finance['cost_assumption']
        if terms.get('total') and terms['total'].get('value') is not None and not terms.get('allocation_method'):
            terms['allocation_method'] = 'uniform'
        return None
    if mode not in ('monthly', 'unknown') or base.get('semantic_reason'):
        return None
    existing = finance.get('schedule') or []
    if existing and any((row.get('interest_paid') or {}).get('value') is not None for row in existing):
        return None
    loan = finance['loan']
    # P33 research imports use a structural sentinel, not an actual facility.
    # Do not replace an identified loan or a placeholder with known debt/limit.
    research_placeholder = (
        loan.get('facility_id') == loan.get('borrower_id') == 'unknown-research-placeholder'
        and (loan.get('limit') or {}).get('value') is None
        and (finance.get('opening_debt') or {}).get('value') in (None, 0))
    if (loan.get('interest_mode') != 'explicit_schedule'
            and (loan.get('facility_id') or 'unknown') != 'unknown'
            and not research_placeholder):
        return None
    if finance['opening_balance_date'] not in (None, periods[0] + '-01'):
        return None
    flow = base.get('project_cash_flow')
    cost = (base.get('scoped_metrics') or {}).get('cost_before_finance')
    if not flow and cost is None:
        return None
    cash = scenario['opening_cash_krw']
    day = request['plan']['reference_date']
    rate, evidence = financing_rate(request, macro, project_pf)
    if (finance['loan'].get('annual_rate_bps') or {}).get('value') is None:
        finance['loan']['annual_rate_bps'] = _assumed(rate, day, evidence['basis'], 'bps_per_year')
    finance['loan']['interest_mode'] = 'explicit_schedule'
    if flow:
        closing = [max(0, -cash - row['cumulative_project_cf']) for row in flow]
        basis = 'pre_financing_cash_shortfall'
    else:
        schedule = request['project_schedule']
        months = sum(schedule['construction_start'] <= period <= schedule['construction_end'] for period in periods)
        # Only a cost total is available. Standard facility reaches 50% of cost by construction completion.
        closing = []
        elapsed = 0
        for period in periods:
            elapsed += schedule['construction_start'] <= period <= schedule['construction_end']
            closing.append(max(0, cost * elapsed // (2 * months) - cash))
        basis = 'standard_draw_to_half_construction_cost'
    opening = [0, *closing[:-1]]
    interest = [int((Decimal((before + after) * rate) / 240_000).quantize(Decimal(1), rounding=ROUND_HALF_UP))
                for before, after in zip(opening, closing)]
    known_fees = {row['month']: row['fees_paid'] for row in existing
                  if (row.get('fees_paid') or {}).get('value') is not None}
    finance['schedule'] = [dict(month=period, interest_paid=_assumed(amount, day, basis),
                                fees_paid=known_fees.get(period) or _assumed(0, day, 'No separate fees in this standard scenario'))
                           for period, amount in zip(periods, interest)]
    if mode == 'unknown':
        finance['cost_assumption'] = dict(mode='monthly')
    return dict(status='assumed', policy=POLICY, rate_bps=rate, rate_evidence=evidence,
                exposure_basis=basis, peak_exposure_krw=max(closing), opening_cash_krw=cash,
                supplied_fees_krw=sum(item['value'] for item in known_fees.values()),
                default_monthly_fees_krw=0, interest_basis='average_monthly_balance_simple_interest',
                exposures=[dict(month=period, draw_krw=max(0, after-before),
                                repayment_krw=max(0, before-after), closing_krw=after)
                           for period, before, after in zip(periods, opening, closing)])


def expected_finance(request, project, macro, project_pf):
    trial = deepcopy(request)
    schedule = fill_schedule(trial, project)
    if not schedule:
        return request, {}, None
    finance = trial['finance']
    if ((finance.get('cost_assumption') or {}).get('mode') == 'unknown'
            and any((row.get('interest_paid') or {}).get('value') is not None
                    for row in finance.get('schedule') or [])):
        finance['cost_assumption'] = dict(mode='monthly')
    # An opening-cash assumption is also useful with a user-provided total or range.
    scenario = trial['scenario']
    opening_cash = (finance.get('opening_cash') or {}).get('value')
    if opening_cash is None:
        opening_cash = scenario.get('opening_cash_krw') or 0
        finance['opening_cash'] = _assumed(opening_cash, trial['plan']['reference_date'], 'AX scenario opening cash')
    if scenario.get('opening_cash_krw') is None:
        scenario['opening_cash_krw'] = opening_cash
    if finance.get('opening_balance_date') is None:
        finance['opening_balance_date'] = scenario['periods'][0] + '-01'
    base = session.calculate(trial, session.binding(trial))
    result = fill_financing(trial, base, macro, project_pf)
    final = session.calculate(trial, session.binding(trial))
    metadata = {'project_schedule': schedule}
    if result:
        metadata['financing'] = result
    return trial, metadata, final

AUTO_TOTAL_NOTE = '자동 예상 금융비용'


def _automatic_total(assumption):
    total = assumption.get('total') or {}
    return (assumption.get('mode') == 'total'
            and type(total.get('value')) is int
            and str(total.get('note', '')).startswith(f"{AUTO_TOTAL_NOTE} {total['value']}원 · "))


def expected_total_assumption(envelope, *, macro=None, project_pf=None):
    """Normal Finance default: reuse AX's estimate, return only a total assumption."""
    view = envelope['view']
    request = view['request']
    project = (view.get('source') or {}).get('project_review') or {}
    if not project.get('catalog_id') or project.get('identity_conflict'):
        return None
    finance = request['finance']
    existing = finance.get('cost_assumption') or {}
    auto = _automatic_total(existing)
    if existing and existing.get('mode') != 'unknown' and not (
            existing.get('mode') == 'total' and (auto or existing.get('total') is None)):
        return None
    if any((row.get(key) or {}).get('value') is not None
           for row in finance.get('schedule') or [] for key in ('interest_paid', 'fees_paid')):
        return None

    # Business totals must not require the user to complete the downstream cash-flow editor.
    # The standard timetable lives only in this detached copy.
    trial = deepcopy(request)
    trial['finance'].pop('cost_assumption', None)
    # Preserve applied periods, milestones, payment/receipt weights and opening cash.
    # expected_finance fills only missing inputs on its own copy.
    if not trial['scenario'].get('periods'):
        # Empty schedule placeholders must not prevent the existing AX horizon fallback.
        trial['finance']['schedule'] = []
    sync_construction_semantic_scope(trial, create_if_missing=False)
    # Do not fetch market evidence when the direct cost is still unavailable.
    base = session.calculate(trial, session.binding(trial))
    cost = (base.get('scoped_metrics') or base.get('economics') or {}).get('cost_before_finance')
    if cost is None or base.get('semantic_reason'):
        return dict(mode='unknown') if auto else None

    from .review import attempt
    from .economics import macro_reference, pf_reference
    from .expected_development import eligible_project_rate
    if macro is None:
        macro = attempt(macro_reference)
    if project_pf is None:
        project_pf = {}
        if (finance['loan'].get('annual_rate_bps') or {}).get('value') is None:
            pf = attempt(lambda: pf_reference(project['catalog_id']))
            project_pf = attempt(lambda: eligible_project_rate(envelope, pf))
    _, metadata, result = expected_finance(
        trial, project, macro, project_pf if project_pf.get('value') is not None else None)
    info = metadata.get('financing')
    metrics = (result or {}).get('economics') or (result or {}).get('scoped_metrics') or {}
    value = metrics.get('finance_cost')
    if not info or type(value) is not int or value < 0 or (result or {}).get('semantic_reason'):
        return dict(mode='unknown') if auto else None
    evidence = info['rate_evidence']
    source = evidence.get('source') or {}
    note = (f"{AUTO_TOTAL_NOTE} {value}원 · 연 {info['rate_bps'] / 100:g}% · "
            f"{metadata['project_schedule']['construction_months']}개월 · "
            f"{evidence['basis']} · {info['exposure_basis']}")
    if source.get('observation_date') or source.get('as_of'):
        note += ' · ' + (source.get('observation_date') or source['as_of'])
    total = dict(value=value, status='assumed', unit='KRW',
                 note=note, as_of=request['plan']['reference_date'])
    assumption = dict(mode='total', total=total,
                      allocation_method=existing.get('allocation_method') or 'cumulative_deficit')
    if assumption['allocation_method'] == 'manual':
        assumption['allocation_weights'] = deepcopy(existing['allocation_weights'])
    return assumption
