"""Reconcile captured detail pages with separately published Seoul XLS records."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal, ROUND_DOWN
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import xlrd

from spatial_replay import digest, ingest


def registration(value):
    if value in ('', '-'):
        return None
    fmt = '%y.%m.%d' if '.' in value else '%Y%m%d'
    return datetime.strptime(value, fmt).date().isoformat()


def signature(locality, lot, name, date, price, area, floor, year):
    return (locality, lot, ''.join(name.split()).casefold(), date,
            int(price.replace(',', '')), Decimal(area), int(floor), int(year))


def workbook(path):
    meta = json.loads(path.with_suffix('.json').read_text(encoding='utf8'))
    if digest(path) != meta['sha256']:
        raise ValueError('Seoul workbook digest mismatch')
    url = urlsplit(meta['source'])
    if url.hostname != 'land.seoul.go.kr' or url.path != '/land/rtms/getRtmsTransactionList.do':
        raise ValueError('unexpected Seoul workbook provider')
    query = {key: values[0] for key, values in parse_qs(url.query).items()}
    if query['bldgGbn'] != 'AP' or query['selectGubun'] != '1' or query['rightGbnGrp'] != 'RTMS':
        raise ValueError('unexpected Seoul workbook request scope')
    district, start, end = (query[key] for key in ('sggCd', 'startDate', 'endDate'))
    sheet = xlrd.open_workbook(str(path)).sheet_by_index(0)
    columns = {name: index for index, name in enumerate(sheet.row_values(0))}
    rows = defaultdict(list)
    invalid = 0
    for index in range(1, sheet.nrows):
        cells = sheet.row_values(index)

        def value(column):
            return str(cells[columns[column]]).strip()

        try:
            date = value('계약일')
            if not start <= date <= end:
                raise ValueError('date outside requested interval')
            key = signature(value('시군구').split()[-1], value('번지'), value('건물명'), date,
                            value('거래금액(만원)'), value('건물전용면적(㎡)'), value('층'), value('건축년도'))
            rows[key].append((value('계약해제일') not in ('', '-'), registration(value('등기일자'))))
        except (ValueError, IndexError, ArithmeticError):
            invalid += 1
    return district, start, end, rows, invalid, meta


def reconcile(folder, workbooks):
    _, received, _, _ = ingest(folder, {})
    output = {}
    intervals = defaultdict(list)
    for path in sorted(workbooks):
        district, start, end, city, invalid, meta = workbook(path)
        if any(start <= prior_end and end >= prior_start for prior_start, prior_end in intervals[district]):
            raise ValueError('overlapping Seoul reconciliation intervals')
        intervals[district].append((start, end))
        detail = defaultdict(list)
        for (code, month), items in received.items():
            if code != district or not start[:6] <= month <= end[:6]:
                continue
            for row in items:
                date = f"{row['dealYear']}{int(row['dealMonth']):02}{int(row['dealDay']):02}"
                if not start <= date <= end:
                    continue
                key = signature(row['umdNm'], row['jibun'], row['aptNm'], date, row['dealAmount'],
                                row['excluUseAr'], row['floor'], row['buildYear'])
                detail[key].append((row.get('cdealType') not in ('', '-') or
                                    row.get('cdealDay') not in ('', '-'), registration(row['rgstDate'])))
        counts = Counter(seoul_unparseable=invalid)
        detail_area, city_area = defaultdict(list), defaultdict(list)
        for source, projected in ((detail, detail_area), (city, city_area)):
            for key in source:
                projected[key[:5] + (key[5].quantize(Decimal('0.001'), rounding=ROUND_DOWN),)
                          + key[6:]].append(key)
        resolved = {}
        for short_key, keys in detail_area.items():
            city_keys = city_area.get(short_key, ())
            if len(keys) == len(city_keys) == 1:
                left_key, right_key = keys[0], city_keys[0]
                if (left_key not in city and right_key not in detail
                        and right_key[5] == short_key[5]
                        and len(detail[left_key]) == len(city[right_key]) == 1):
                    resolved[left_key] = right_key
        resolved_city = set(resolved.values())
        for key in detail.keys() | city.keys():
            left, right = detail.get(key, []), city.get(key, [])
            counts['molit_rows'] += len(left)
            counts['seoul_rows'] += len(right)
            if key in resolved_city:
                continue
            if key in resolved:
                right = city[resolved[key]]
                counts['unique_match_after_seoul_area_truncation'] += 1
            elif not right:
                counts['molit_only'] += len(left)
                continue
            elif not left:
                counts['seoul_only'] += len(right)
                continue
            elif len(left) != 1 or len(right) != 1:
                counts['ambiguous_shared_molit_rows'] += len(left)
                counts['ambiguous_shared_seoul_rows'] += len(right)
                continue
            else:
                counts['unique_public_signature_match'] += 1
            (m_cancelled, m_registration), (s_cancelled, s_registration) = left[0], right[0]
            if m_cancelled != s_cancelled:
                counts['cancellation_status_difference'] += 1
            if m_registration and s_registration:
                counts['registration_both_present'] += 1
                if m_registration != s_registration:
                    counts['registration_date_difference'] += 1
            elif m_registration or s_registration:
                counts['registration_one_missing'] += 1
        output[path.name] = {'district': district, 'start': start, 'end': end,
                             'source': meta, 'counts': dict(sorted(counts.items()))}
    totals = Counter()
    for result in output.values():
        totals.update(result['counts'])
    return {'scope': 'separate official publication of the same reporting system',
            'molit_capture_manifest_sha256': digest(folder / 'manifest.json'),
            'source_catalog': 'https://land.seoul.go.kr/land/rtms/transactionInfo.do',
            'area_precision': 'exact, then unique Seoul truncation to 0.001 m2',
            'totals': dict(sorted(totals.items())), 'workbooks': output}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--detail', type=Path, required=True)
    parser.add_argument('--workbooks', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = reconcile(args.detail, args.workbooks.glob('seoul-trades-*.bin'))
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n',
                           encoding='utf8', newline='\n')
    print(result['totals'])


if __name__ == '__main__':
    main()
