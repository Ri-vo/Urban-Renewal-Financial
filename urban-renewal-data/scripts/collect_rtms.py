"""�������� ����Ʈ �ŷ� ����. ���� ����, ��ü ������ Ȯ��, �����ŷ� ����."""
import argparse
import csv
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = 'https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade'

def get_key():
    key = os.environ.get('DATA_GO_KR_SERVICE_KEY', '').strip()
    if not key and os.name == 'nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as reg:
                key = str(winreg.QueryValueEx(reg, 'DATA_GO_KR_SERVICE_KEY')[0]).strip()
        except OSError:
            pass
    if not key:
        raise ValueError('missing_service_key')
    return urllib.parse.unquote(key)

def parse_xml(payload):
    tree = ET.fromstring(payload)
    if tree.findtext('.//resultCode') not in ('000', '00', '0'):
        raise ValueError('api_result_not_success')
    total = tree.findtext('.//totalCount')
    if total is None:
        raise ValueError('missing_total_count')
    return int(total), [{c.tag: (c.text or '').strip() for c in item} for item in tree.findall('.//item')]

def normalize(row, month, retrieved_at):
    amount = Decimal(row['dealAmount'].replace(',', '')) * 10000
    if amount != amount.to_integral_value():
        raise ValueError('non_integer_krw_amount')
    date = f"{int(row['dealYear']):04d}-{int(row['dealMonth']):02d}-{int(row['dealDay']):02d}"
    datetime.strptime(date, '%Y-%m-%d')
    if date[:7].replace('-', '') != month:
        raise ValueError('unexpected_contract_month')
    # ��� �� �ʵ带 ����. ���� ����/�������� ���͸����� ����.
    return {**row, 'deal_amount_krw': int(amount), 'contract_date': date,
            'retrieved_at_utc': retrieved_at, 'source_id': 'RTMS_APT_TRADE',
            'record_scope': 'district_market_comparable_not_project_revenue'}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--district', default='11530')
    ap.add_argument('--month', default='202610')
    ap.add_argument('--offline-check', action='store_true', help='���� 1�� ������ �Ľ̸� ����. ��ü �������� ó������ ����')
    args = ap.parse_args()
    if not re.fullmatch(r'\d{5}', args.district) or not re.fullmatch(r'\d{6}', args.month):
        raise ValueError('invalid_region_or_month')
    datetime.strptime(args.month, '%Y%m')
    now = datetime.now(timezone.utc).isoformat()
    if args.offline_check:
        p = ROOT / f'raw/rtms_{args.district}_{args.month}_page1.xml'
        total, sample = parse_xml(p.read_bytes())
        normalized = [normalize(r, args.month, now) for r in sample]
        result = dict(mode='offline_sample_only', total_count=total, parsed_sample_count=len(normalized), complete=len(normalized)==total)
        print(json.dumps(result))
        return
    key = get_key()
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    raw_dir = ROOT / f'raw/market/{args.district}_{args.month}/{run_id}'
    raw_dir.mkdir(parents=True, exist_ok=False)
    rows, expected, page = [], None, 1
    while True:
        params = dict(serviceKey=key, LAWD_CD=args.district, DEAL_YMD=args.month,
                      pageNo=str(page), numOfRows='1000')
        with urllib.request.urlopen(ENDPOINT + '?' + urllib.parse.urlencode(params), timeout=30) as response:
            payload = response.read()
        (raw_dir / f'page_{page:03d}.xml').write_bytes(payload)
        total, batch = parse_xml(payload)
        if expected is None:
            expected = total
        if total != expected:
            raise ValueError('total_count_changed_during_paging_retry_required')
        rows.extend(batch)
        if len(rows) == expected:
            break
        if len(rows) > expected or not batch or page >= 1000:
            raise ValueError('pagination_incomplete_or_inconsistent')
        page += 1
    normalized = [normalize(r, args.month, now) for r in rows]
    if any(r.get('sggCd') != args.district for r in rows):
        raise ValueError('unexpected_district')
    out = ROOT / f'data/market/rtms_{args.district}_{args.month}'
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = sorted({k for row in normalized for k in row})
    if not fields:
        fields = ['contract_date', 'deal_amount_krw', 'cdealType', 'cdealDay', 'source_id']
    tmp = out.with_suffix('.csv.tmp')
    with tmp.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(normalized)
    tmp.replace(out.with_suffix('.csv'))
    out.with_suffix('.json').write_text(json.dumps(normalized, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    manifest = dict(success=True, complete=True, district=args.district, contract_month=args.month,
                    total_count=expected, returned_items=len(rows), pages=page,
                    retrieved_at_utc=now, endpoint=ENDPOINT,
                    raw_directory=str(raw_dir.relative_to(ROOT)),
                    cancellation_fields_preserved=True, amount_unit='KRW',
                    source_url='https://www.data.go.kr/data/15126469/openapi.do')
    out.with_suffix('.manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(manifest, ensure_ascii=False))

if __name__ == '__main__':
    try:
        main()
    except urllib.error.HTTPError as e:
        print(json.dumps(dict(success=False, error_type='http_error', http_status=e.code)))
        sys.exit(1)
    except urllib.error.URLError:
        print(json.dumps(dict(success=False, error_type='network_or_dns_error')))
        sys.exit(1)
    except Exception as e:
        # ���ܹ��� ��û URL/Ű�� ���Ե� �� �־� ���� ������ ���.
        print(json.dumps(dict(success=False, error_type=type(e).__name__)))
        sys.exit(1)
