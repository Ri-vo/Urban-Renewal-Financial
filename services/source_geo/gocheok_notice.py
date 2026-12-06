"""Shared Gocheok 4 initial sale notice loading and source validation."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTICE_HASH = '69d97db6c404946891fceb54b2bcd5f1cc04bebcb2652ccce365bf3b974ff9a6'
UNITS = 576
NOMINAL = 584_993_500_000
# Source p. 7 and Korean calendar tables. Applies only to these six published dates.
BANKING_DATES = {
    '2025-11-30': '2025-12-01', '2026-05-31': '2026-06-01',
    '2026-10-31': '2026-11-02', '2027-03-31': '2027-03-31',
    '2027-08-31': '2027-08-31', '2028-01-31': '2028-01-31',
}


def _load(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def notice():
    data = _load('services/review_ui/data/gocheok4_initial_sale_dataset.json')
    source = _load('services/review_ui/data/r5/official_pdf_check.json')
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
    return dict(
        source_url=source['source_url'], notice_date='2025-05-08', sha256=NOTICE_HASH,
        pages=[6, 7], eligible_units=UNITS, nominal_krw=NOMINAL, installments=dates,
        deposit_first=terms['deposit_first']['due_rule'],
        deposit_second=terms['deposit_second']['due_rule'],
        balance=terms['balance']['due_rule'],
        temporary_use_rule='temporary_use_defers_10_percent_of_supply_price_until_final_inspection',
        banking_rule='next_banking_day_if_weekend_or_public_holiday',
        calendar_source='https://astro.kasi.re.kr/kor/life/post/calendarData',
    )
