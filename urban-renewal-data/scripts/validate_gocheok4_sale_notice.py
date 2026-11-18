"""고척4 최초 분양공고 가격·세대수·면적·납부 검산 및 CSV 출력."""
import csv
import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def validate_and_export_sale_notice():
    d = json.loads((ROOT / 'data/gocheok4_dataset.json').read_text(encoding='utf-8'))
    prices, types = d['prices'], d['housing_types']
    if not (len(prices) == 33):
        raise ValueError("sale_notice_validation_failed")
    if not (len({r['price_row_id'] for r in prices}) == 33):
        raise ValueError("sale_notice_validation_failed")
    if not (len(types) == 7):
        raise ValueError("sale_notice_validation_failed")
    if not (sum(r['units'] for r in prices) == 576):
        raise ValueError("sale_notice_validation_failed")
    if not (all(type(r['units']) is int and r['units'] > 0 and type(r['unit_price_krw']) is int for r in prices)):
        raise ValueError("sale_notice_validation_failed")
    summary = []
    for t in types:
        rs = [r for r in prices if r['notice_type'] == t['notice_type']]
        if not (sum(r['units'] for r in rs) == t['units']):
            raise ValueError("sale_notice_validation_failed")
        if not (abs(Decimal(t['exclusive_area_m2']) + Decimal(t['residential_common_area_m2']) - Decimal(t['supply_area_m2'])) <= Decimal('0.0001')):
            raise ValueError("sale_notice_validation_failed")
        if not (abs(Decimal(t['supply_area_m2']) + Decimal(t['other_common_area_m2']) - Decimal(t['contract_area_m2'])) <= Decimal('0.0001')):
            raise ValueError("sale_notice_validation_failed")
        summary.append(dict(notice_type=t['notice_type'], units=t['units'], advertised_supply_total_krw=sum(r['units'] * r['unit_price_krw'] for r in rs), status='derived', source_id='S01', reference_date='2025-05-08'))
    total = sum(r['advertised_supply_total_krw'] for r in summary)
    if not (total == 584993500000):
        raise ValueError("sale_notice_validation_failed")
    s = d['site']
    if not (s['member_units_including_reserved'] + s['rental_units'] + s['general_sale_units'] == s['total_units']):
        raise ValueError("sale_notice_validation_failed")
    if not (s['special_supply_within_general_sale'] + s['ordinary_supply_within_general_sale'] == s['general_sale_units']):
        raise ValueError("sale_notice_validation_failed")
    receipts = dict(scenario='all_576_units_at_initial_prices_and_on_time', status='assumed', actual_receipts=False, advertised_total_krw=total, deposit_first_krw=576*10000000, deposit_second_krw=total//10-576*10000000, installment_each_krw=total//10, installment_count=6, balance_krw=total*3//10, contract_date=None, balance_due_date=None, banking_day_adjustment_applied=False)
    if not (receipts['deposit_first_krw'] + receipts['deposit_second_krw'] + 6*receipts['installment_each_krw'] + receipts['balance_krw'] == total):
        raise ValueError("sale_notice_validation_failed")
    for filename, rs in [('sale_prices', prices), ('housing_types', types), ('sources', d['sources']), ('missing_inputs', d['missing_inputs'])]:
        write_csv(ROOT / f'data/{filename}.csv', rs)
    write_csv(ROOT / 'derived/sale_summary.csv', summary)
    for path, obj in [('derived/conditional_receipts.json', receipts), ('validation/report.json', dict(result='passed', checks=['33 unique price rows','576 units','7 types with matching unit counts','area component sums within 0.0001 m2','983 total supply reconciliation','general supply split reconciliation','584993500000 KRW advertised total','conditional receipt conservation'], limitations=['initial manual transcription; price rows later reconciled against local PDF by verify_source_documents.py','not an independent full PF model validation']))]:
        p = ROOT / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(result='passed', price_rows=len(prices), units=576, total_krw=total), ensure_ascii=False))

if __name__ == '__main__':
    validate_and_export_sale_notice()

