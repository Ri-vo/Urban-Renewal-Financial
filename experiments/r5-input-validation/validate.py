"""R5 evidence transformation/replay; unchanged C1 and DEV1 do all modeling.

No network calls. --pdf separately checks an authorized official download.
"""
import argparse
from collections import Counter
from copy import deepcopy
import csv
from decimal import Decimal, localcontext
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'urban-renewal-data/scripts'))
from dev1_model import binding, calculate, CONTRACT, MODEL, REVENUES, COSTS, FLOWS
from quantity_finance_adapter import allocate
from build_gocheok_scenarios import months
from jsonschema import Draft202012Validator, FormatChecker

C1_FILE = 'tools/c1_validation/fixtures/gocheok_notice.json'
C1_COMMIT = '0442c66851233c1e8ffe16c9a95d77825525616d'
C1_HISTORICAL_INPUTS = {
    'experiments/c1-quantity-validation/fixtures/gocheok_notice.json': C1_FILE,
    'experiments/c1-quantity-validation/quantity.py': 'domain/quantity/c1_engine.py',
}
DATA_FILE = 'urban-renewal-data/data/gocheok4_dataset.json'
R3_FILE = 'experiments/r3-public-data-validation/data/processed/r3_alpha_handoff.json'
ACTIVE_LOCK = 'experiments/r5-input-validation/active_runtime_lock.json'
# Original research evidence stays in reports/. A replay with the active runtime
# writes a separate edition so the original files are never overwritten (#354).
ACTIVE_EDITION = 'reports_active_runtime'
PDF_SHA = '69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6'


def read(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    # LF on every OS so a replay is byte-comparable with the committed edition (#354).
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf-8',
                    newline='\n')


def file_hash(path):
    # Git text snapshots are normalized to LF, preserving cross-platform replay.
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def active_lock():
    return read(ACTIVE_LOCK)


def check_sources():
    lock = read('experiments/r5-input-validation/source_lock.json')
    for path, expected in lock['normalized_text_sha256'].items():
        if path in C1_HISTORICAL_INPUTS:
            ref = f'{C1_COMMIT}:{path}'
            result = subprocess.run(['git', '-C', str(ROOT), 'show', ref],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if result.returncode:
                raise RuntimeError(f'Historical Git blob unavailable: {ref}; '
                                   f'{result.stderr.decode("utf-8", errors="replace").strip()}')
            historical_hash = hashlib.sha256(result.stdout.replace(b'\r\n', b'\n')).hexdigest()
            if historical_hash != expected:
                raise ValueError('source_snapshot_changed:' + path)
            active_path = C1_HISTORICAL_INPUTS[path]
            # A migrated runtime may differ from the historical blob only when it is
            # pinned in the active-runtime lock (#354); the original lock is unchanged.
            if file_hash(ROOT / active_path) != active_lock()['sha256'].get(active_path, expected):
                raise ValueError('source_snapshot_changed:' + active_path)
        elif file_hash(ROOT / path) != expected:
            raise ValueError('source_snapshot_changed:' + path)
    notice, data = read(C1_FILE), read(DATA_FILE)
    left = Counter((r['type_id'], r['units'], r['price_krw']) for r in notice['price_rows'])
    right = Counter((r['notice_type'], r['units'], r['unit_price_krw']) for r in data['prices'])
    if left != right or sum(r['units'] for r in notice['price_rows']) != 576:
        raise ValueError('price_rows_or_units_mismatch')
    if sum(r['units'] * r['price_krw'] for r in notice['price_rows']) != 584993500000:
        raise ValueError('notice_total_mismatch')
    return lock


def check_pdf(path):
    """Same p6 row/payment extraction rules as existing verify_source_documents.py.

    Kept bounded to S01: R5 does not recollect the three contractor filings.
    """
    from pypdf import PdfReader
    if hashlib.sha256(path.read_bytes()).hexdigest() != PDF_SHA:
        raise ValueError('official_pdf_version_changed')
    reader = PdfReader(path)
    text = reader.pages[5].extract_text(extraction_mode='layout')
    rows = []
    for line in text.splitlines():
        match = re.search(r'(\d+(?:-\d+)?층(?:\s*이상)?)\s+(\d+)\s+([\d,]+)\s+', line)
        if not match:
            continue
        amounts = [int(x.replace(',', '')) for x in re.findall(r'\d{1,3}(?:,\d{3})+', line[match.start(3):])]
        if len(amounts) != 12:
            raise ValueError('unexpected_price_columns')
        land, building, price, first, second, *rest = amounts
        assert land + building == price
        assert first == 10000000 and first + second == price // 10
        assert rest[:6] == [price // 10] * 6 and rest[6] == price * 3 // 10
        assert first + second + sum(rest) == price
        rows.append({'units': int(match.group(2)), 'unit_price_krw': price})
    assert len(rows) == 33
    assert rows == [{k: r[k] for k in ('units', 'unit_price_krw')} for r in read(DATA_FILE)['prices']]
    for item in read(DATA_FILE)['payment_rules']['installments']:
        assert item['scheduled_date'] in text
    assert '1개월내' in text and '입주지정일' in text
    return dict(sha256=PDF_SHA, pages=len(reader.pages), price_rows=33, units=576,
                total_krw=584993500000, all_payment_amount_columns_match=True,
                six_installment_dates_match=True, visual_review='p6 rendered and inspected 2026-11-05',
                source_url=read(C1_FILE)['provenance']['source_url'],
                reference_date='2025-05-08', retrieved_date='2026-11-05',
                area_table_verified=False, scope='Initial notice; not current contracts or receipts')


def weights(amounts):
    """Finite weights; validate exact integer allocations against intended amounts."""
    total = sum(amounts)
    with localcontext() as ctx:
        ctx.prec = 28
        result = [Decimal(x) / total for x in amounts]
        last = max(i for i, x in enumerate(amounts) if x)
        result[last] += 1 - sum(result)
        strings = [format(x, 'f') for x in result]
        if allocate(total, strings) != amounts:
            raise ValueError('weight_conversion_lost_won')
    return strings


def evidence(value, unit='KRW', status='assumed', note=None):
    return dict(value=value, unit=unit, status=status, as_of='2026-11-05',
                note=note or 'R5 counterfactual assumption/exclusion; actual amount unknown. See assumptions.json.')


def build(rate=None):
    a = read('experiments/r5-input-validation/assumptions.json')
    fixture, dataset = read(C1_FILE), read(DATA_FILE)
    plan = deepcopy(fixture['plan'])
    plan.update(plan_id='R5-notice-subset-assumed-cost', version=1,
                source_version=a['version'], evidence_status='assumed',
                evidence_ids=['S01-p6:' + PDF_SHA, 'R5-assumptions-v1'],
                construction_basis='explicit', construction_basis_area_m2=a['construction_area_m2'])
    # Unverified area transcription is not used; no legal GFA/FAR/BCR inference.
    for product in plan['products']:
        for key in ('private_m2', 'common_m2', 'supply_m2', 'other_common_m2', 'contract_m2'):
            product[key] = None
    plan['areas']['commercial_far_m2'] = '0'  # Excluded scenario component, not actual area.
    periods = months(a['start'], a['end'])
    total = sum(r['units'] * r['price_krw'] for r in fixture['price_rows'])
    receipts = dict.fromkeys(periods, 0)
    first = 576 * dataset['payment_rules']['deposit_first']['amount_per_unit_krw']
    receipts[a['contract_month']] = first
    receipts[a['second_deposit_month']] += total // 10 - first
    for row in dataset['payment_rules']['installments']:
        receipts[row['scheduled_date'][:7]] += total // 10
    receipts[a['balance_month']] += total * 3 // 10
    assert sum(receipts.values()) == total
    cost_total = int(Decimal(a['construction_area_m2']) * Decimal(a['construction_rate_krw_m2']))
    cost_months = months(a['start'], a['construction_last_month'])
    # Existing DEV1 cumulative allocation; independently verified in tests.
    cost_amounts = [cost_total // len(cost_months) if period in cost_months else 0 for period in periods]
    assert sum(cost_amounts) == cost_total
    schedule = []
    for i, period in enumerate(periods):
        row = {'month': period, **{key: evidence(0) for key in FLOWS}}
        row['interest_paid'] = None  # Contract's derived-interest sentinel, not Unknown.
        row['debt_draw'] = evidence(a['loan_draw_krw'] if i == 0 else 0)
        row['principal_repayment'] = evidence(a['loan_draw_krw'] if i == len(periods) - 1 else 0)
        schedule.append(row)
    def stream():
        return dict(economic_total=evidence(0), cash_total=evidence(0), weights=['1'] + ['0'] * (len(periods)-1),
                    basis_note='Explicit exclusion at assumed zero in this partial scenario; actual unknown, not zero.',
                    vat_basis='not_applicable')
    base = {key: dict(status='assumed', source_ref='', as_of='2026-11-05',
                     note=a['scope_note'], vat_basis='not_applicable')
            for key in ('general_sale', 'commercial', 'construction')}
    base['general_sale'].update(status='derived', source_ref='S01:p6:sha256:' + PDF_SHA,
                                as_of='2025-05-08', vat_basis='included')
    base['construction']['vat_basis'] = 'excluded'
    rate = a['annual_rate_bps'] if rate is None else rate
    return dict(contract_version=CONTRACT, model_version=MODEL, plan=plan,
                scenario=dict(site_id=plan['site_id'], plan_id=plan['plan_id'], plan_version=1,
                              scenario_id='R5-hybrid-' + str(rate), version=1, currency='KRW',
                              price_rows=deepcopy(fixture['price_rows']), commercial_price_krw_m2='0',
                              construction_rate_krw_m2=a['construction_rate_krw_m2'], periods=periods,
                              receipt_weights=weights(list(receipts.values())), payment_weights=weights(cost_amounts),
                              opening_cash_krw=0),
                budget=dict(scope_note=a['scope_note'], coverage='partial', base_evidence=base,
                            revenues={key: stream() for key in REVENUES}, costs={key: stream() for key in COSTS}),
                finance=dict(opening_cash=evidence(0), opening_debt=evidence(0), opening_balance_date=a['start']+'-01',
                             loan=dict(facility_id='R5-hypothetical-loan', borrower_id='R5-hypothetical-project-account',
                                       purpose='partial_scenario_only', limit=evidence(a['loan_limit_krw']),
                                       annual_rate_bps=evidence(rate, 'bps_per_year'), available_from=a['start'],
                                       maturity=a['end'], revolving=False, interest_mode='opening_balance_rate',
                                       terms_note='Hypothetical fixed first-month draw, terminal repayment; not tender or signed PF terms.'),
                             schedule=schedule))


def eligible(source, target):
    # Bounded research decision, not a new public consumer adapter.
    if (source, target) not in {('S01.initial_general_sale_price', 'scenario.price_rows'),
                               ('S01.initial_payment_calendar', 'scenario.receipt_weights')}:
        raise ValueError('invalid_source_to_model_join:' + source + '->' + target)
    return 'partial_derived_scenario_only'


def crosswalk():
    """Field paths and provenance, keeping actual unknowns separate from exclusions."""
    rows = []
    lock = check_sources()['normalized_text_sha256']
    r3 = read(R3_FILE)
    schema = read('services/data_adapter/schema.json')
    fields = Draft202012Validator({'$schema': schema['$schema'], '$defs': schema['$defs'], '$ref': '#/$defs/field'})
    for group, items in r3['field_examples'].items():
        for key, field in items.items():
            fields.validate(field)
            rows.append(dict(source_file=R3_FILE, source_path=f'$.field_examples.{group}.{key}',
                             snapshot_sha256=lock[R3_FILE], value=field['value'],
                             confidence_class=field['evidence']['status'], source_evidence=field['evidence'],
                             model_path=None, decision='unknown' if field['value'] is None else 'context_only',
                             reason='District/dong/sample or statistics scope; no verified project financial join. Null is not zero.'))
    for i, row in enumerate(read(DATA_FILE)['prices']):
        rows.append(dict(source_file=DATA_FILE, source_path=f'$.prices[{i}]', snapshot_sha256=lock[DATA_FILE],
                         source_id='S01', source_url=read(C1_FILE)['provenance']['source_url'],
                         raw_pdf_sha256=PDF_SHA, source_page=6, as_of='2025-05-08', collected_at='2026-11-05',
                         site_id='gocheok4', source_scope='Initial advertised general-sale subset, not 983-unit total',
                         value=row, unit='units; KRW/unit', confidence_class='observed',
                         model_path=f'$.scenario.price_rows[{i}]', decision='verified_observed',
                         derivation='unit_price_krw -> price_krw; notice_type -> type_id; units unchanged',
                         coverage='partial', reason='Original advertised consideration only; 100% collection is an assumption.'))
    rules = read(DATA_FILE)['payment_rules']
    rows.append(dict(source_file=DATA_FILE, source_path='$.payment_rules', snapshot_sha256=lock[DATA_FILE],
                     raw_pdf_sha256=PDF_SHA, source_id='S01', as_of='2025-05-08', collected_at='2026-11-05',
                     source_url=read(C1_FILE)['provenance']['source_url'], source_scope='Advertised payment schedule',
                     value=rules, unit='KRW/unit; fraction; ISO date', confidence_class='observed',
                     model_path='$.scenario.receipt_weights', decision='partial_derived', coverage='partial',
                     derivation='Aggregate both deposits in June 2025 by assumption; six 10% installment months unchanged; 30% August 2028 assumed.',
                     reason='June completion of second deposit within one month is assumed; no actual receipt or effective bank date.'))
    for source, paths in [('urban-renewal-data/data/financing_notice.json', ['$']),
                          ('urban-renewal-data/data/refinancing_guidelines_202509.json',
                           ['$.construction_cost', '$.reported_project_pf', '$.reported_relocation_loan', '$.tender_requirements'])]:
        for path in paths:
            data = read(source)
            value = data if path == '$' else data[path[2:]]
            rows.append(dict(source_file=source, source_path=path, snapshot_sha256=lock[source], value=value,
                             confidence_class='observed', decision='context_only', model_path=None,
                             as_of='2025-09', source_scope='Recorded tender statements; not signed terms/current balances',
                             unit='KRW; original million KRW converted by x1000000 where specified', coverage='partial',
                             reason='Original S16 HWP not reverified by R5; stale/accounting/contract scope prevents direct financial admission.'))
    a = read('experiments/r5-input-validation/assumptions.json')
    assumption_paths = {
        '$.plan.construction_basis_area_m2': a['construction_area_m2'],
        '$.plan.areas.commercial_far_m2': '0',
        '$.scenario.construction_rate_krw_m2': a['construction_rate_krw_m2'],
        '$.scenario.payment_weights': '40 monthly weights of 0.025; 7.5bn KRW/month',
        '$.budget.revenues.*': 'Explicit excluded zero; actual unknown',
        '$.budget.costs.*': 'Explicit excluded zero; actual unknown',
        '$.finance.opening_cash': 0, '$.finance.opening_debt': 0,
        '$.finance.opening_balance_date': '2025-05-01',
        '$.finance.loan.*': 'Hypothetical 30bn KRW limit, 500/700 annual bps; May 2025-August 2028; non-revolving',
        '$.finance.schedule[*].debt_draw': '30bn KRW first month; otherwise zero',
        '$.finance.schedule[*].principal_repayment': '30bn KRW final month; otherwise zero',
        '$.finance.schedule[*].fees_paid': 0,
        '$.finance.schedule[*].equity_injection': 0,
        '$.finance.schedule[*].equity_distribution': 0,
        '$.scenario.commercial_price_krw_m2': '0',
    }
    for path, value in assumption_paths.items():
        rows.append(dict(source_file='experiments/r5-input-validation/assumptions.json', source_path='$',
                         snapshot_sha256=file_hash(HERE/'assumptions.json'), value=value, confidence_class='assumed',
                         as_of=a['as_of'], model_path=path, decision='assumed_scenario_only', coverage='partial',
                         unit='KRW; m2; KRW/m2; annual bps; month as named',
                         reason='Counterfactual scenario choice/exclusion. Not a verified actual zero or actual cost/funding term.'))
    rows.append(dict(model_path='$.finance.schedule[*].interest_paid', value=None, confidence_class='derived',
                     decision='contract_sentinel', unit='KRW', derivation='opening debt x annual bps / 120000; half-up won',
                     reason='Null input required for opening_balance_rate; derived output is known only in hypothetical scenario.'))
    for path in ['$.plan.products[*].{private_m2,common_m2,supply_m2,other_common_m2,contract_m2}',
                 '$.plan.areas.{legal_site_area_m2,building_footprint_m2,other_residential_far_m2,above_grade_excluded_m2,below_grade_gfa_m2}',
                 '$.actual_project_profit', '$.actual_financing_terms', '$.actual_repayment_capacity', '$.actual_receipts']:
        rows.append(dict(model_path=path, value=None, confidence_class='unknown', decision='not_calculable',
                         reason='Not verified/required for this bounded scenario; never infer legal capacity, actual receipts or full project profit.'))
    return dict(coverage='partial', scenario_interpretation='scenario_only', actual_project='not_calculable',
                field_schema='services/data_adapter/schema.json#/$defs/field', rows=rows)


def validate_request(request):
    schema = read('urban-renewal-data/contracts/dev1-v1.schema.json')
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(request)
    result = calculate(request, binding(request))
    wire = json.loads(json.dumps(result, default=str))
    Draft202012Validator(dict(schema, **{'$ref': '#/$defs/result'}), format_checker=FormatChecker()).validate(wire)
    return wire


def conservation(result):
    cash_residuals, debt_residuals = [], []
    for row in result['periods']:
        cash_residuals.append(row['closing_cash'] - (row['opening_cash'] + row['receipts'] - row['payments']
            + row['equity_injection'] - row['equity_distribution'] + row['debt_draw']
            - row['principal_repayment'] - row['interest_paid'] - row['fees_paid']))
        debt_residuals.append(row['closing_debt'] - row['opening_debt'] - row['debt_draw'] + row['principal_repayment'])
    assert not any(cash_residuals + debt_residuals)
    assert result['economics']['project_profit'] is None
    assert result['quantity']['legal_status'] == 'needs_expert'
    return dict(months=len(cash_residuals), cash_residuals=cash_residuals, debt_residuals=debt_residuals,
                actual_project_profit=None, actual_financing_terms=None, actual_repayment_capacity=None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=HERE/ACTIVE_EDITION)
    parser.add_argument('--pdf', type=Path)
    args = parser.parse_args()
    lock = check_sources()
    write(args.output/'crosswalk.json', crosswalk())
    if args.pdf:
        write(args.output/'official_pdf_check.json', check_pdf(args.pdf))
    summaries = []
    for name, rate in [('baseline', 500), ('rate_700bps', 700)]:
        request = build(rate)
        result = validate_request(request)
        assert result['status'] == 'calculated'
        write(args.output/(name+'_input.json'), request)
        write(args.output/(name+'_binding.json'), binding(request))
        write(args.output/(name+'_result.json'), result)
        with (args.output/(name+'_monthly.csv')).open('w', newline='', encoding='utf-8') as handle:
            writer = csv.DictWriter(handle, fieldnames=result['periods'][0].keys(), lineterminator='\n')
            writer.writeheader()
            writer.writerows(result['periods'])
        summaries.append(dict(case=name, interest_krw=sum(p['interest_paid'] for p in result['periods']),
                              closing_cash_krw=result['closing_cash'], peak_debt_krw=max(p['closing_debt'] for p in result['periods']),
                              maximum_cash_deficit_krw=result['maximum_cash_deficit'], closing_debt_krw=result['closing_debt'],
                              conservation=conservation(result)))
    unknown = build()
    unknown['finance']['opening_debt'] = evidence(None, status='unknown', note='Actual opening debt not supplied.')
    blocked = validate_request(unknown)
    assert blocked['status'] == 'blocked_missing_inputs'
    write(args.output/'unknown_input.json', unknown)
    write(args.output/'unknown_result.json', blocked)
    request = build()
    token = binding(request)
    request['finance']['loan']['annual_rate_bps']['value'] = 700
    stale = calculate(request, token)
    assert stale['status'] == 'stale'
    write(args.output/'stale_result.json', stale)
    split_request = build()
    first_weight = Decimal(5760000000) / Decimal(584993500000)
    split_request['scenario']['receipt_weights'][1:3] = [format(first_weight, 'f'), format(Decimal('0.1')-first_weight, 'f')]
    try:
        binding(split_request)
    except ValueError as exc:
        precision_rejection = dict(status='rejected', error=str(exc),
                                   first_deposit_krw=5760000000, second_deposit_krw=52739350000,
                                   total_notice_krw=584993500000,
                                   rejected_weights=split_request['scenario']['receipt_weights'][1:3],
                                   reason='C1 number precision cannot represent this exact monthly split; no silently rounded observed cash.',
                                   chosen_assumption='Both deposits paid June 2025, within one month of June contract; combined weight 0.1.')
    else:
        raise AssertionError('expected_C1_precision_rejection')
    write(args.output/'deposit_split_rejection.json', precision_rejection)
    rejected = []
    for source, target in [('R3.market_median', 'scenario.price_rows'), ('S04.tender_limit', 'finance.loan.limit'),
                           ('R3.parcel_sample', 'plan.areas.legal_site_area_m2')]:
        try:
            eligible(source, target)
        except ValueError as exc:
            rejected.append(str(exc))
        else:
            raise AssertionError('unsafe_join_accepted')
    report = dict(compatibility='eligible_S01_partial_derived_hybrid', actual_project='not_calculable',
                  cases=summaries, sensitivity_interest_delta_krw=summaries[1]['interest_krw']-summaries[0]['interest_krw'],
                  blocked_missing_inputs=blocked['missing_inputs'], stale=stale['status'], rejected_joins=rejected,
                  sources=lock, public_data_api_calls=0, engine_files_changed=False,
                  active_runtime=active_lock())
    write(args.output/'validation.json', report)
    print(json.dumps({k: report[k] for k in ('compatibility', 'sensitivity_interest_delta_krw', 'blocked_missing_inputs')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
