"""Offline diagnostics over explicitly acquired snapshots; no live calls."""
import argparse
import collections
import csv
import hashlib
import json
from pathlib import Path

import openpyxl
from pypdf import PdfReader


def read_csv(path, encoding):
    with path.open(encoding=encoding, newline='') as f:
        return list(csv.DictReader(f, restkey='_extra'))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('capture', type=Path)
    args = p.parse_args()
    root = args.capture
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf8'))
    for entry in manifest:
        if entry.get('status') != 'downloaded':
            raise ValueError('incomplete capture: ' + entry['source'])
        if hashlib.sha256((root / entry['file']).read_bytes()).hexdigest() != entry['sha256']:
            raise ValueError('snapshot hash mismatch: ' + entry['source'])
    notices = read_csv(root / 'notices.csv', 'cp949')
    types = read_csv(root / 'types.csv', 'cp949')
    occupancy = read_csv(root / 'occupancy.csv', 'utf-8-sig')
    key = lambda r: (r['주택관리번호'], r['공고번호'])
    notice_keys = collections.Counter(map(key, notices))
    type_keys = collections.Counter(map(key, types))
    out = {'rows': {'notices': len(notices), 'types': len(types), 'occupancy': len(occupancy)},
           'malformed_rows': {name: sum('_extra' in r or None in r.values() for r in rows)
                              for name, rows in [('notices', notices), ('types', types), ('occupancy', occupancy)]},
           'notice_duplicate_key_groups': sum(n > 1 for n in notice_keys.values()),
           'type_duplicate_model_groups': sum(n > 1 for n in collections.Counter((key(r), r['모델번호']) for r in types).values()),
           'type_rows_without_notice_key': sum(key(r) not in notice_keys for r in types),
           'notices_without_types': sum(key(r) not in type_keys for r in notices),
           'missing_notice_fields': {k: sum(not r[k].strip() for r in notices) for k in ['주택관리번호', '공고번호', '공급위치', '공급규모', '모집공고일', '청약접수시작일', '입주예정월']},
           'missing_occupancy_fields': {k: sum(not r[k].strip() for r in occupancy) for k in occupancy[0]},
           'cases': {}}
    for ident in ['2025000164', '2025000429', '2025000486', '2025000399']:
        found = [r for r in notices if r['주택관리번호'] == ident]
        matching = [r for r in types if r['주택관리번호'] == ident and any(key(r) == key(n) for n in found)]
        out['cases'][ident] = {'notices': [{k: r[k] for k in ['주택관리번호', '공고번호', '주택명', '공급위치', '공급규모', '모집공고일', '청약접수시작일', '입주예정월', '사업주체명_시행사']} for r in found],
                               'type_rows': len(matching),
                               'general_supply': sum(int(r['일반공급세대수']) for r in matching),
                               'special_supply': sum(int(r['특별공급세대수']) for r in matching)}
    workbook = openpyxl.load_workbook(root / 'unsold.xlsx', read_only=True, data_only=True)
    sheet = workbook['시군구별★']
    dates = list(next(sheet.iter_rows(min_row=3, max_row=3, values_only=True)))
    out['unsold_last_columns'] = [str(v) for v in dates[-5:]]
    out['unsold_selected_rows'] = []
    for i, row in enumerate(sheet.iter_rows(min_row=4, values_only=True), 4):
        if (row[0], row[1]) in [('서울', '계'), ('서울', '구로구'), ('서울', '중구'), ('서울', '영등포구'), ('경기', '계'), ('경기', '광명시'), ('경북', '계'), ('경북', '김천시')]:
            out['unsold_selected_rows'].append({'row': i, 'province': row[0], 'district': row[1], 'last_values': list(row[-5:])})
    revision = PdfReader(root / 'gocheok_revision.pdf')
    out['revision_text_checks'] = {
        'page_1_before_900_after_500': all(x in revision.pages[0].extract_text() for x in ('900%', '500%')),
        'page_2_both_house_ids': all(x in revision.pages[1].extract_text() for x in ('2025910101', '2025000164')),
        'page_3_983_576_39': all(x in revision.pages[2].extract_text() for x in ('983세대', '576세대', '39세대')),
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
