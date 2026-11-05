"""������ �ǰŷ����� ��ô���� �и��ϰ� ���������� ������踦 �����մϴ�."""
import argparse
import csv
import json
from decimal import Decimal
from datetime import datetime
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]

def csv_out(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        fields = list(dict.fromkeys(k for row in rows for k in row))
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--month', default='202610')
    month = ap.parse_args().month
    month_label = datetime.strptime(month, '%Y%m').strftime('%Y-%m')
    base = ROOT / f'data/market/rtms_11530_{month}'
    rows = json.loads(base.with_suffix('.json').read_text(encoding='utf-8'))
    manifest = json.loads(base.with_suffix('.manifest.json').read_text(encoding='utf-8'))
    assert manifest['complete'] and len(rows) == manifest['total_count']
    assert manifest['district'] == '11530' and manifest['contract_month'] == month
    assert all(r['sggCd'] == '11530' and r['contract_date'].startswith(month_label+'-') for r in rows)
    gocheok = [r for r in rows if r.get('umdNm', '').strip() == '��ô��']
    valid = [r for r in gocheok if not r.get('cdealType', '').strip() and not r.get('cdealDay', '').strip()]
    unknown_flags = [r for r in gocheok if r.get('cdealType', '').strip() not in ('', 'O')]
    csv_out(ROOT / f'derived/market/gocheok_{month}_all.csv', gocheok)
    d = json.loads((ROOT / 'data/gocheok4_dataset.json').read_text(encoding='utf-8'))
    comparison = []
    for label, lo, hi, prefix in [('59m2', 59, 60, '59'), ('84m2', 84, 85, '84')]:
        rs = [r for r in valid if Decimal(lo) <= Decimal(r['excluUseAr']) < Decimal(hi)]
        if not rs:
            continue
        prices = [r['deal_amount_krw'] for r in rs]
        ns = [r for r in d['prices'] if r['notice_type'].startswith(prefix)]
        count = sum(r['units'] for r in ns)
        total = sum(r['units'] * r['unit_price_krw'] for r in ns)
        comparison.append(dict(area_band=label, min_inclusive_m2=lo, max_exclusive_m2=hi,
            resale_count=len(rs), resale_min_krw=min(prices), resale_median_krw=int(median(prices)),
            resale_max_krw=max(prices), resale_build_year_min=min(int(r['buildYear']) for r in rs),
            resale_build_year_max=max(int(r['buildYear']) for r in rs),
            notice_units=count, notice_weighted_mean_krw=round(Decimal(total)/count),
            notice_min_krw=min(r['unit_price_krw'] for r in ns), notice_max_krw=max(r['unit_price_krw'] for r in ns),
            resale_reference_month=month_label, notice_reference_date='2025-05-08',
            comparison_scope='descriptive_only_no_location_age_time_adjustment'))
    csv_out(ROOT / f'derived/market/area_comparison_{month}.csv', comparison)
    result = dict(contract_month=month, district_count=len(rows), gocheok_count=len(gocheok),
        no_cancellation_recorded_count=len(valid), cancellation_or_flag_count=len(gocheok)-len(valid),
        unknown_cancellation_flag_count=len(unknown_flags), retrieved_at_utc=manifest['retrieved_at_utc'],
        comparison=comparison,
        limitations=['�Ű������������� ���� ����. �� ����Ȯ�� ��� �ƴ�',
            '���� ������ ���̸� ���� �Ÿ��������ǡ��б� ��Ī �̽���',
            '���ġ�������ǰ������ ���̸� �������� ����',
            '�ߺ�ó�� ���̴� �ŷ��� ���� �ĺ��� ���̴� �������� ����',
            '���� �Ϲݺо� ���ʰ��ݰ� �������� �ŸŰ����� ���� ��ġ�� �ؼ����� ����'])
    out = ROOT / f'validation/market_review_{month}.json'
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    lines = ['# ��ô�� �ǰŷ� 1�� ����', '',
        f"��ȸ����(UTC): {manifest['retrieved_at_utc']}", '',
        f'���α� {month_label} �Ű� �ŷ� {len(rows)}�� �� ��ô�� {len(gocheok)}��.',
        f'���� ���Ρ��������� ��� �� �ŷ� {len(valid)}��. �̴� ���� ���� ���ɼ��� ���ٴ� ���� �ƴմϴ�.', '',
        '| ������� ���� | �ŷ� �� | �������� �߾Ӱ�(���) | ���� �о簡 ����� �������(���) |',
        '| --- | --- | --- | --- |']
    for r in comparison:
        lines.append(f"| {r['min_inclusive_m2']} �̻� {r['max_exclusive_m2']} �̸� �� | {r['resale_count']} | {r['resale_median_krw']/1e8:.3f} | {r['notice_weighted_mean_krw']/1e8:.3f} |")
    lines += ['', f'�� ���� ���� ����Դϴ�. ���������� {month_label} �ŷ�, �о簡�� 2025�� 5�� ���� ������ ������ ��ǰ�� �ٸ��ϴ�. ���� �о簡�����򰡡����ڼ������� �ؼ����� �ʽ��ϴ�.', '',
        '## ���� ����', '',
        '- ������ ������ ǥ���� �и� �����ϰ� ��� ���� ���������� ����մϴ�.',
        '- �ʿ�� ���� ���� �߰��� ��ǥ���� �����մϴ�. �Ⱓ�� ��ġ�� ���� ���� ���̸� �����մϴ�.',
        '- ���� ������������� �Ÿ��������������ذ������� �ݿ��� �񱳱��� ������ �����մϴ�.',
        '- 2026�� 10�� �ŷ��� �Ű��������� ����� �� �־� ���߿� �ٽ� ��ȸ�ؾ� �մϴ�.', '',
        '��õ: https://www.data.go.kr/data/15126469/openapi.do',
        '���� �о����: data/sources.csv�� S01.']
    (ROOT / f'notes/market_review_{month}.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=True))

if __name__ == '__main__':
    main()
