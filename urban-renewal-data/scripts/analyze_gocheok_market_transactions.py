"""수집된 실거래에서 고척동을 분리하고 면적구간별 참고통계를 생성합니다."""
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

def analyze_gocheok_market_transactions():
    ap = argparse.ArgumentParser()
    ap.add_argument('--month', default='202610')
    month = ap.parse_args().month
    month_label = datetime.strptime(month, '%Y%m').strftime('%Y-%m')
    base = ROOT / f'data/market/rtms_11530_{month}'
    rows = json.loads(base.with_suffix('.json').read_text(encoding='utf-8'))
    manifest = json.loads(base.with_suffix('.manifest.json').read_text(encoding='utf-8'))
    if not (manifest['complete'] is True and isinstance(rows, list) and len(rows) == manifest['total_count']):
        raise ValueError('market_manifest_incomplete_or_count_mismatch')
    if not (manifest['district'] == '11530' and manifest['contract_month'] == month):
        raise ValueError('market_manifest_identity_mismatch')
    if not all(r['sggCd'] == '11530' and r['contract_date'].startswith(month_label+'-') for r in rows):
        raise ValueError('market_record_identity_mismatch')
    gocheok = [r for r in rows if r.get('umdNm', '').strip() == '고척동']
    valid = [r for r in gocheok if not r.get('cdealType', '').strip() and not r.get('cdealDay', '').strip()]
    unknown_flags = [r for r in gocheok if r.get('cdealType', '').strip() not in ('', 'O')]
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
    result = dict(contract_month=month, district_count=len(rows), gocheok_count=len(gocheok),
        no_cancellation_recorded_count=len(valid), cancellation_or_flag_count=len(gocheok)-len(valid),
        unknown_cancellation_flag_count=len(unknown_flags), retrieved_at_utc=manifest['retrieved_at_utc'],
        comparison=comparison,
        limitations=['신고·정정·해제 지연 가능. 월 최종확정 통계 아님',
            '동일 법정동 비교이며 실제 거리·역세권·학군 매칭 미실행',
            '연식·층·상품·시점 차이를 보정하지 않음',
            '중복처럼 보이는 거래도 고유 식별자 없이는 삭제하지 않음',
            '신축 일반분양 최초가격과 기존주택 매매가격을 동일 가치로 해석하지 않음'])
    out = ROOT / f'validation/market_review_{month}.json'
    lines = ['# 고척동 실거래 1차 검토', '',
        f"조회시점(UTC): {manifest['retrieved_at_utc']}", '',
        f'구로구 {month_label} 신고 거래 {len(rows)}건 중 고척동 {len(gocheok)}건.',
        f'해제 여부·해제일이 모두 빈 거래 {len(valid)}건. 이는 이후 해제 가능성이 없다는 뜻이 아닙니다.', '',
        '| 전용면적 구간 | 거래 수 | 기존주택 중앙값(억원) | 최초 분양가 세대수 가중평균(억원) |',
        '| --- | --- | --- | --- |']
    for r in comparison:
        lines.append(f"| {r['min_inclusive_m2']} 이상 {r['max_exclusive_m2']} 미만 ㎡ | {r['resale_count']} | {r['resale_median_krw']/1e8:.3f} | {r['notice_weighted_mean_krw']/1e8:.3f} |")
    lines += ['', f'위 값은 참고 통계입니다. 기존주택은 {month_label} 거래, 분양가는 2025년 5월 최초 공고로 시점과 상품이 다릅니다. 적정 분양가·저평가·투자수익으로 해석하지 않습니다.', '',
        '## 다음 검토', '',
        '- 수집된 시점별 표본은 분리 보관하고 당시 시장 참고값으로 사용합니다.',
        '- 필요시 여러 달을 추가해 소표본을 보완합니다. 기간을 합치기 전에 시점 차이를 유지합니다.',
        '- 신축 유사단지·실제 거리·면적·층·준공연도를 반영한 비교군을 별도로 정의합니다.',
        '- 2026년 10월 거래는 신고·정정이 진행될 수 있어 나중에 다시 조회해야 합니다.', '',
        '원천: https://www.data.go.kr/data/15126469/openapi.do',
        '최초 분양공고: data/sources.csv의 S01.']
    csv_out(ROOT / f'derived/market/gocheok_{month}_all.csv', gocheok)
    csv_out(ROOT / f'derived/market/area_comparison_{month}.csv', comparison)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    (ROOT / 'notes').mkdir(parents=True, exist_ok=True)
    (ROOT / f'notes/market_review_{month}.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=True))

if __name__ == '__main__':
    analyze_gocheok_market_transactions()
