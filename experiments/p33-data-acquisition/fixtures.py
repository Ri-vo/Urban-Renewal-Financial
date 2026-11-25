"""Assemble versioned research fixtures and a field-level mapping without imputing evidence."""
from copy import deepcopy
import csv
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATE = '2026-11-25'


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def dump(path, value):
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode())


def unknown(field):
    field.update(value=None, status='unknown', note='No scope-compatible actual source acquired.')


def clear_money(node):
    if isinstance(node, dict):
        if {'value', 'status', 'unit'}.issubset(node):
            unknown(node)
        else:
            for value in node.values():
                clear_money(value)
    elif isinstance(node, list):
        for value in node:
            clear_money(value)


def scale_sindang(node):
    """Scale the benchmark's KRW amounts by 1M; rates in bps do not scale."""
    if isinstance(node, dict):
        if node.get('unit') == 'KRW' and type(node.get('value')) is int:
            node['value'] *= 1_000_000
        for value in node.values():
            scale_sindang(value)
    elif isinstance(node, list):
        for value in node:
            scale_sindang(value)


def scenarios():
    g = read(ROOT / 'experiments/r5-input-validation/reports/baseline_input.json')
    s = read(ROOT / 'urban-renewal-data/fixtures/dev1/synthetic_financed.json')
    scale_sindang(s)
    s['scenario'].update(opening_cash_krw=10_000_000, commercial_price_krw_m2='50000',
                         construction_rate_krw_m2='20000')
    s['scenario']['price_rows'][0]['price_krw'] = 10_000_000
    s['budget']['scope_note'] = ('Synthetic DEV1 benchmark with KRW amounts scaled by 1,000,000. '
                                  'All financial and quantity values assumed; no Sindang 10 forecasts.')
    s['plan']['evidence_ids'] = ['synthetic_financed:scaled:P33-DATA']
    for site, req in [('gocheok4', g), ('sindang10', s)]:
        req['plan'].update(site_id=site, plan_id=f'p33-data-{site}-scenario-v1',
                           source_version=f'p33-data-{site}-v1')
        req['scenario'].update(site_id=site, plan_id=req['plan']['plan_id'],
                               scenario_id=f'p33-data-{site}-scenario-v1')
        yield site, req


def partial(site, scenario):
    request = deepcopy(scenario)
    plan, s, b, f = (request[k] for k in ('plan', 'scenario', 'budget', 'finance'))
    plan['plan_id'] = s['plan_id'] = f'p33-data-{site}-partial-v1'
    s['scenario_id'] = f'p33-data-{site}-partial-v1'
    plan['construction_basis_area_m2'] = None
    plan['areas'] = dict.fromkeys(plan['areas'])
    plan['area_partition'] = 'unknown'
    s.update(opening_cash_krw=None, commercial_price_krw_m2=None, construction_rate_krw_m2=None,
             receipt_weights=None, payment_weights=None, periods=None)
    b['scope_note'] = 'Evidence-only initial offering or site identity. Actual cash and financing remain unknown.'
    b['coverage'] = 'partial'
    clear_money(b)
    for key, metadata in b['base_evidence'].items():
        if site != 'gocheok4' or key != 'general_sale':
            metadata.update(status='unknown', source_ref='p33-data:field_evidence_matrix', note='Unavailable',
                            vat_basis='not_applicable')
    for side in ('costs', 'revenues'):
        for line in b[side].values():
            line.update(weights=None, basis_note='Scope-compatible actual value unavailable', vat_basis='not_applicable')
    clear_money(f)
    # The schema requires a date even when the opening balances are unknown.
    f.update(schedule=[])
    f['loan'].update(facility_id='unknown-research-placeholder', borrower_id='unknown-research-placeholder',
                     purpose='Unavailable', terms_note='Structural placeholders only; money is unknown.')
    if site == 'sindang10':
        plan.update(reference_date='2026-06-30', evidence_ids=['OA-22856:2065:2026-06-30'],
                    products=[], total_units=None, allocations=None, evidence_status='observed')
        s['price_rows'] = None
    return request


def make_matrix(data):
    fields = {
        'plan.products': 'Housing type/supply/area; planning household counts do not identify private products.',
        'plan.total_units': 'Project total housing, separate from original offering.',
        'plan.allocations': 'Member, general and rental classifications require same approval edition.',
        'plan.areas.legal_site_area_m2': 'Planning zone/lot/register measures are not interchangeable.',
        'plan.construction_basis_area_m2': 'No compatible direct construction cost denominator.',
        'scenario.price_rows': 'Exact floor rows are distinct from ApplyHome housing-type maxima.',
        'scenario.commercial_price_krw_m2': 'No comparable project commercial price.',
        'scenario.construction_rate_krw_m2': 'No comparable direct cost and denominator pair.',
        'scenario.periods': 'Actual horizon opening and final dates unresolved.',
        'scenario.receipt_weights': 'No actual sales/member collection ledger.',
        'scenario.payment_weights': 'No actual disbursement schedule.',
        'scenario.opening_cash_krw': 'No opening project bank balance.',
        'finance.opening_balance_date': 'No confirmed balance date.',
        'finance.opening_debt': 'No opening debt statement.',
        'finance.loan.facility_id': 'No signed site-linked facility.',
        'finance.loan.borrower_id': 'No signed borrower/lender terms.',
        'finance.loan.limit': 'No project-specific signed financing principal/limit.',
        'finance.loan.annual_rate_bps': 'No verified project rate.',
        'finance.loan.available_from': 'No draw schedule or availability.',
        'finance.loan.maturity': 'No maturity or repayment schedule.',
        'finance.loan.revolving': 'No recycling conditions.',
        'finance.loan.interest_mode': 'No agreed accrual/day-count or capitalization structure.',
    }
    samples = dict(scenarios())
    for key in ('debt_draw', 'principal_repayment', 'interest_paid', 'fees_paid', 'equity_injection', 'equity_distribution'):
        fields['finance.schedule[].' + key] = 'No project-level dated transaction series.'
    for side in ('costs', 'revenues'):
        for key, line in samples['gocheok4']['budget'][side].items():
            for field in ('economic_total', 'cash_total', 'weights'):
                fields[f'budget.{side}.{key}.{field}'] = 'No compatible project budget or cash ledger for this category.'
    headers = ['site_id', 'dev1_path', 'original_label', 'source_value', 'normalized_value', 'unit',
               'source_url', 'document_id', 'publication_date', 'acquired_utc', 'source_sha256', 'locator',
               'coverage_scope', 'classification', 'missing_or_conflict', 'transform', 'independent_validation']
    records = []
    for site, cross in data['sites'].items():
        oa = cross['oa'][-1]
        for path, reason in fields.items():
            r = dict(site_id=site, dev1_path=path, classification='unavailable',
                     coverage_scope='project actual unknown', missing_or_conflict=reason)
            if path == 'plan.total_units':
                r.update(original_label='공급 세대수 합계', source_value=oa['housing_total'],
                         normalized_value=oa['housing_total'], unit='units', classification='observed',
                         source_url='https://data.seoul.go.kr/dataList/OA-22856/S/1/datasetView.do',
                         document_id='OA-22856:seq2', publication_date='2026-09-10',
                         acquired_utc=oa['acquired_utc'], source_sha256=oa['sha256'],
                         locator=f"{oa['sheet']} row {oa['source_row']}, column X",
                         coverage_scope='published project count; no inferred priceable allocation',
                         missing_or_conflict='', transform='Integer household count',
                         independent_validation='Same total in March and June published tables')
            if site == 'gocheok4' and path == 'scenario.price_rows':
                pdf = data['original_notice']
                r.update(original_label='공급금액', source_value='33 floor price rows',
                         normalized_value=pdf['total_krw'], unit='KRW',
                         source_url=pdf['source_url'], document_id='2025000164',
                         publication_date='2025-05-08', acquired_utc=pdf['retrieved_date'],
                         source_sha256=pdf['sha256'], locator='PDF p6', classification='derived',
                         coverage_scope='576 initial advertised units; not realized collections',
                         missing_or_conflict='', transform='Sum price times units',
                         independent_validation='R5 version lock and all 12 amount columns')
            if site == 'sindang10' and path == 'scenario.construction_rate_krw_m2':
                doc = data['sindang_disclosure']
                r.update(original_label='계약금액(원)', source_value=doc['disclosed_amount_krw'],
                         unit='KRW (source total)', source_url=doc['public_disclosure_url'],
                         document_id=doc['receipt_no'], publication_date='2025-12-23',
                         acquired_utc=doc['retrieved_at'], source_sha256=doc['source_sha256'],
                         locator='XML 2. 계약내역 and 9. 기타 투자판단 관련 중요사항',
                         coverage_scope='GS E&C 51% attributable disclosure, VAT excluded',
                         missing_or_conflict='No total direct construction scope or denominator',
                         transform='Rejected join; no gross-up or inferred unit rate',
                         independent_validation='D11 parser plus original label/share note')
            records.append(r)
    for doc in data.get('periodic_source_rows', []):
        if doc['receipt_no'] == '20261113001461':
            amount = int(doc['original_cells'][3].replace(',', ''))
            records.append(dict(site_id='gocheok4', dev1_path='scenario.construction_rate_krw_m2',
                original_label='기본도급액 (백만원)', source_value=amount, normalized_value=amount * 1_000_000,
                unit='KRW (source amount)', source_url='https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261113001461',
                document_id=doc['receipt_no'], publication_date='2026-11-13', acquired_utc=doc['acquired_utc'],
                source_sha256=doc['sha256'], locator=doc['locator'], coverage_scope='Daewoo order-book line',
                classification='observed', missing_or_conflict='Share, VAT, signed terms and project total unresolved',
                transform='Multiply by 1,000,000; evidence-only, rejected model join',
                independent_validation='174899 = 37599 + 137300 in million KRW'))
        if doc['receipt_no'] == '20260316001192' and '분양수입금 내 기성불' in ' '.join(doc['original_cells']):
            records.append(dict(site_id='sindang10', dev1_path='scenario.payment_weights',
                original_label='주요계약조건', source_value='분양수입금 내 기성불',
                source_url='https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260316001192',
                document_id=doc['receipt_no'], publication_date='2026-03-16', acquired_utc=doc['acquired_utc'],
                source_sha256=doc['sha256'], locator=doc['locator'], coverage_scope='GS progress billing terms',
                classification='observed', missing_or_conflict='No payment amounts or dates per month',
                transform='Preserve qualitative terms only',
                independent_validation='Same counterpart and contract date as receipt 20251223800423'))
    with (HERE / 'field_evidence_matrix.csv').open('w', encoding='utf8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=headers, lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)


if __name__ == '__main__':
    data = read(HERE / 'site_crosswalk.json')
    directory = HERE / 'fixtures'
    directory.mkdir(exist_ok=True)
    for site, request in scenarios():
        dump(directory / f'{site}.scenario.v1.json', request)
        dump(directory / f'{site}.partial.v1.json', partial(site, request))
    make_matrix(data)
    fixtures = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(directory.glob('*.json'))}
    dump(HERE / 'source_manifest.json', {'version': 1, 'base_main': '61431791672ce84fc13115e93c06ccb6d3d9da4b',
         'fixtures_lf_sha256': fixtures, 'live_probes': 'acquisition_log.json', 'site_and_file_evidence': 'site_crosswalk.json'})
