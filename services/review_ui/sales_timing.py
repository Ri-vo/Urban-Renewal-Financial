"""Opt-in Gocheok 4 notice replay. General Finance uses the X1 project schedule."""
from collections import defaultdict
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path

from domain.finance.dev1_model import binding, calculate, month
from services.x1_consumer.comparison import metric_delta, summary_values
from services.x1_consumer.finance_input import convert_legacy_request
from services.x1_consumer.risk import first_shortfall

ROOT = Path(__file__).resolve().parents[2]
SITE = 'seoul:OA-22856:1081'
NOTICE_HASH = '69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6'
UNITS = 576
NOMINAL = 584_993_500_000
MAX_WON = 10**14
MONTHS = tuple(f'{year:04d}-{m:02d}' for year in range(2025, 2029)
               for m in range(1, 13) if '2025-05' <= f'{year:04d}-{m:02d}' <= '2028-08')
# Source p. 7 and Korean calendar tables. Applies only to these six published dates.
BANKING_DATES = {
    '2025-11-30': '2025-12-01', '2026-05-31': '2026-06-01',
    '2026-10-31': '2026-11-02', '2027-03-31': '2027-03-31',
    '2027-08-31': '2027-08-31', '2028-01-31': '2028-01-31',
}
DILIGENCE = ('월별 신규 계약 세대수', '월별 계약 취소 세대수', '월말 잔여 세대수',
             '월별 일반분양 원금 청구액', '월별 일반분양 원금 수납액', '월말 일반분양 미수 원금')


def load(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def notice():
    data = load('services/review_ui/data/gocheok4_initial_sale_dataset.json')
    source = load('services/review_ui/data/r5/official_pdf_check.json')
    if (source['sha256'] != NOTICE_HASH
            or sum(row['units'] for row in data['prices']) != UNITS
            or sum(row['units'] * row['unit_price_krw'] for row in data['prices']) != NOMINAL):
        raise RuntimeError('sales_notice_source_mismatch')
    terms = data['payment_rules']
    dates = []
    for sequence, (row, published) in enumerate(zip(terms['installments'], BANKING_DATES, strict=True), 1):
        if row['sequence'] != sequence or row['rate_of_unit_price'] != '0.10' or row['scheduled_date'] != published:
            raise RuntimeError('sales_notice_installment_mismatch')
        dates.append(dict(installment=sequence, published_date=published, banking_date=BANKING_DATES[published]))
    return dict(source_url=source['source_url'], notice_date='2025-05-08', sha256=NOTICE_HASH,
                pages=[6, 7], eligible_units=UNITS, nominal_krw=NOMINAL, installments=dates,
                deposit_first=terms['deposit_first']['due_rule'],
                deposit_second=terms['deposit_second']['due_rule'],
                balance=terms['balance']['due_rule'],
                temporary_use_rule='temporary_use_defers_10_percent_of_supply_price_until_final_inspection',
                banking_rule='next_banking_day_if_weekend_or_public_holiday',
                calendar_source='https://astro.kasi.re.kr/kor/life/post/calendarData')


def integer(value, low, high, code):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(code)
    return value


def fields(value, expected, code):
    if not isinstance(value, dict) or set(value) != set(expected):
        raise ValueError(code)


def in_horizon(value):
    if value not in MONTHS:
        raise ValueError('sales_timing_month_out_of_range')
    return value


def month_label(ordinal):
    year, index = divmod(ordinal - 1, 12)
    return f'{year:04d}-{index + 1:02d}'


def round_share(amount, numerator, denominator):
    return (2 * amount * numerator + denominator) // (2 * denominator)


def schedule(inputs, source, *, side):
    fields(inputs, ('contracts', 'catch_up', 'deposit_second_month_offset', 'balance_month', 'delay'),
           'sales_timing_invalid_scenario')
    contracts = inputs['contracts']
    if not isinstance(contracts, dict) or not 1 <= len(contracts) <= len(MONTHS):
        raise ValueError('sales_timing_invalid_contracts')
    for period, count in contracts.items():
        in_horizon(period)
        integer(count, 0, UNITS, 'sales_timing_invalid_contracts')
    if sum(contracts.values()) > UNITS:
        raise ValueError('sales_timing_supply_exceeded')
    deposit_offset = integer(inputs['deposit_second_month_offset'], 0, 1, 'sales_timing_deposit_assumption_required')
    balance = month(in_horizon(inputs['balance_month']))
    if inputs['catch_up'] not in (None, 'contract_month'):
        raise ValueError('sales_timing_invalid_catch_up')

    delay = inputs['delay']
    if delay is not None:
        fields(delay, ('installment', 'share_bps', 'months'), 'sales_timing_invalid_delay')
        integer(delay['installment'], 1, 6, 'sales_timing_invalid_delay')
        integer(delay['share_bps'], 0, 10_000, 'sales_timing_invalid_delay')
        integer(delay['months'], 0, 120, 'sales_timing_invalid_delay')

    date_months = [month(item['banking_date'][:7]) for item in source['installments']]
    first_total = UNITS * 10_000_000
    second_total = NOMINAL // 10 - first_total
    single_total = NOMINAL // 10
    streams = [defaultdict(int) for _ in range(9)]
    previous = 0
    for period, count in sorted(contracts.items()):
        if not count:
            continue
        current = previous + count
        contract_month = month(period)
        if min(date_months) < contract_month and inputs['catch_up'] is None:
            raise ValueError('sales_timing_catch_up_required')
        normal_due = [contract_month, contract_month + deposit_offset,
                      *(max(contract_month, due_month) for due_month in date_months)]
        if balance < max(normal_due):
            raise ValueError('sales_timing_balance_before_normal_payments_' + side)
        # Weighted average of the verified inventory. Round the cumulative cohorts
        # and assign the whole-won residual to balance so principal always reconciles.
        amounts = [round_share(total, current, UNITS) - round_share(total, previous, UNITS)
                   for total in (NOMINAL, first_total, second_total, *([single_total] * 6))]
        principal, *payments = amounts
        payments.append(principal - sum(payments))
        for stream, due_month, amount in zip(streams, [*normal_due, balance], payments, strict=True):
            stream[due_month] += amount
        previous = current

    horizon_end = month(MONTHS[-1])
    horizon = {month(period): 0 for period in MONTHS}
    delayed_beyond = 0
    if delay and delay['months'] and delay['share_bps']:
        selected = streams[delay['installment'] + 1]
        accumulated = 0
        moved_before = 0
        for due_month, amount in sorted(selected.items()):
            accumulated += amount
            moved_total = round_share(accumulated, delay['share_bps'], 10_000)
            moved = moved_total - moved_before
            moved_before = moved_total
            target = due_month + delay['months']
            selected[due_month] -= moved
            selected[target] += moved
            if due_month <= horizon_end < target:
                delayed_beyond += moved
    deferred = defaultdict(int)
    for stream in streams:
        for due_month, amount in stream.items():
            if not amount:
                continue
            if due_month in horizon:
                horizon[due_month] += amount
            else:
                deferred[month_label(due_month)] += amount
    allocations = list(horizon.values())
    contracted_krw = round_share(NOMINAL, previous, UNITS)
    if sum(allocations) + sum(deferred.values()) != contracted_krw:
        raise RuntimeError('sales_timing_principal_not_conserved')
    return dict(contracted_units=previous, remaining_units=UNITS-previous,
                contracted_krw=contracted_krw, in_horizon_krw=sum(allocations),
                deferred_krw=sum(deferred.values()), delay_beyond_horizon_krw=delayed_beyond,
                deferred_by_month=dict(sorted(deferred.items())), allocations=allocations,
                installment_months=[{month_label(period): amount for period, amount in sorted(stream.items()) if amount}
                                    for stream in streams[2:8]])


def funding_request(site, funding):
    fields(funding, ('opening_cash', 'construction_payments', 'annual_rate_bps', 'loan'),
           'sales_timing_invalid_funding')
    cash = integer(funding['opening_cash'], 0, MAX_WON, 'sales_timing_invalid_opening_cash')
    rate = integer(funding['annual_rate_bps'], 0, 10_000, 'sales_timing_invalid_rate')
    construction = funding['construction_payments']
    if not isinstance(construction, dict) or len(construction) > len(MONTHS):
        raise ValueError('sales_timing_invalid_costs')
    for period, amount in construction.items():
        in_horizon(period)
        integer(amount, 0, MAX_WON, 'sales_timing_invalid_costs')
    total_cost = integer(sum(construction.values()), 0, MAX_WON, 'sales_timing_invalid_costs')
    loan = funding['loan']
    draw, start, end = 0, MONTHS[0], MONTHS[-1]
    if loan is not None:
        fields(loan, ('amount', 'draw_month', 'repay_month'), 'sales_timing_invalid_loan')
        draw = integer(loan['amount'], 1, MAX_WON, 'sales_timing_invalid_loan')
        start, end = in_horizon(loan['draw_month']), in_horizon(loan['repay_month'])
        if start > end:
            raise ValueError('sales_timing_invalid_loan')

    # Reuse the existing source-linked C1 plan and partial budget shape. Every
    # nonzero financing/cost input is replaced by the reviewer's explicit values.
    request = convert_legacy_request(load('services/review_ui/data/r5/baseline_input.json'))
    plan, scenario, finance = (request[key] for key in ('plan', 'scenario', 'finance'))
    plan['site_id'] = scenario['site_id'] = site
    plan['evidence_ids'] = ['S01-p6:' + NOTICE_HASH, 'explicit-sales-timing-funding']
    scenario['periods'] = list(MONTHS)
    scenario['opening_cash_krw'] = cash
    scenario['construction_rate_krw_m2'] = format(Decimal(total_cost) / Decimal(plan['construction_basis_area_m2']), 'f')
    request['budget']['scope_note'] = 'Initial notice general-sale principal and reviewer-entered construction and loan cash flows only.'
    request['budget']['base_evidence']['construction'].update(
        note='Explicit reviewer-entered monthly construction payments')
    finance['opening_cash']['value'] = cash
    finance['loan']['limit']['value'] = draw
    finance['loan']['annual_rate_bps']['value'] = rate
    finance['loan'].update(available_from=start, maturity=end,
                           terms_note='Explicit one-draw, full repayment schedule; interest on opening debt')
    for row in finance['schedule']:
        row['debt_draw']['value'] = draw if row['month'] == start else 0
        row['principal_repayment']['value'] = draw if row['month'] == end else 0
    return request


def run_pair(view, inputs):
    if view['mode'] != 'recorded' or view['mapping']['site_id'] != SITE or view['source_state'] not in (
            'ready', 'partial', 'missing_fields'):
        raise ValueError('sales_timing_source_unavailable')
    fields(inputs, ('funding', 'baseline', 'alternative'), 'sales_timing_invalid_input')
    source = notice()
    request = funding_request(SITE, inputs['funding'])
    construction = [inputs['funding']['construction_payments'].get(period, 0) for period in MONTHS]
    values = {}
    details = {}
    for key in ('baseline', 'alternative'):
        terms = schedule(inputs[key], source, side=key)
        allocations = terms.pop('allocations')
        exact = dict(general_sale_schedule=(terms['contracted_krw'], allocations),
                     construction_schedule=construction)
        result = calculate(request, binding(request, **exact), **exact)
        if result['status'] != 'calculated':
            raise RuntimeError('sales_timing_finance_unavailable')
        wrapped = dict(result=result, request=request)
        summary = summary_values(wrapped)
        summary['interest_paid'] = sum(row['interest_paid'] for row in result['periods'])
        summary['debt_draw'] = sum(row['debt_draw'] for row in result['periods'])
        values[key] = summary
        details[key] = dict(**terms, first_shortfall_month=first_shortfall(wrapped),
                            periods=[{field: row[field] for field in (
                                'month', 'receipts', 'payments', 'debt_draw', 'interest_paid',
                                'closing_debt', 'closing_cash', 'cash_deficit')} for row in result['periods']])
    metrics = {key: metric_delta(values['baseline'][key], values['alternative'][key])
               for key in ('maximum_cash_deficit', 'peak_debt_before_repayment', 'debt_draw', 'interest_paid')}
    return dict(scope='scenario_only', source=source, inputs=deepcopy(inputs),
                metrics=metrics, scenarios=details, diligence=list(DILIGENCE))
