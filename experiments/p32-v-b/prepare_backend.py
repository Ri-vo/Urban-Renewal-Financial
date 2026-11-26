"""Prepare reviewed P32 reference bindings and pinned regional stock evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from services.market_intelligence.snapshot import write_snapshot

EXPERIMENT = ROOT / 'experiments/p32-v-b'


def busan_stock(path, manifest):
    from openpyxl import load_workbook

    if hashlib.sha256(path.read_bytes()).hexdigest() != manifest['sha256']:
        raise ValueError('unsold workbook does not match reviewed edition')
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        sheet = book['시군구별★']
        if str(sheet.cell(3, sheet.max_column).value).strip() != "'26.9":
            raise ValueError('unexpected unsold reference month')
        return [
            {'row': number, 'province': row[0], 'district': row[1], 'last_values': row[-1:]}
            for number, row in enumerate(sheet.iter_rows(min_row=4, values_only=True), 4)
            if row[:2] in (('부산', '동구'), ('부산', '남구'))
        ]
    finally:
        book.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--unsold-workbook', type=Path)
    args = parser.parse_args()
    reference = json.loads((EXPERIMENT / 'reference_cases.json').read_text(encoding='utf8'))
    manifest = json.loads((EXPERIMENT / 'manifest.json').read_text(encoding='utf8'))
    stock = json.loads((EXPERIMENT / 'results.json').read_text(encoding='utf8'))
    sites = reference['sites']
    occupancy = next(entry for entry in manifest if entry['source'] == 'occupancy')
    unsold_manifest = next(entry for entry in manifest if entry['source'] == 'unsold')
    sites['cheolsan10_11'].update(notice_keys=[['2023000540', '2023000540'], ['2026930031', '2026930031']],
                                 event_kinds={'2026930031': 'resupply'})
    sites['gwacheon4'].update(notice_keys=[['2024000502', '2024000502']], occupancy_reviewed=True)
    for label, prefix in [('sindang10', 'sindang'), ('yeouido_sibeom', 'yeouido')]:
        sites[label]['search_captures'] = [prefix + '_apt_search', prefix + '_remaining_search']
    for label, region in [('gocheok4', '서울/구로구'), ('sindang10', '서울/중구'),
                          ('yeouido_sibeom', '서울/영등포구'), ('cheolsan10_11', '경기/광명시'),
                          ('choryang3', '부산/동구'), ('daeyeon3', '부산/남구')]:
        sites[label]['unsold_region'] = region
    lh = reference['lh_daejeon_daedong_2_1bl']
    sites['lh_daejeon_daedong_2_1bl'] = {
        'site_ref': ['lh', 'daedong_2_1bl'], 'names': ['LH 대전대동2 1BL'],
        'addresses': [], 'urls': [entry['url'] for entry in lh['editions']],
        'document_provider': 'lh', 'document_lineage': lh['editions'],
    }
    spatial_validation = EXPERIMENT.parent / 'p32-v-a-market/site_validation.json'
    validation = json.loads(spatial_validation.read_text(encoding='utf8'))
    issuer_notices = json.loads(spatial_validation.with_name('official_sale_notices.json').read_text(encoding='utf8'))
    for label, site in sites.items():
        if label in issuer_notices:
            site['issuer_sale_notice'] = issuer_notices[label]
        site['target_area_evidence'] = validation[label]['target_areas']
    write_snapshot(args.directory / 'reference-bindings.json', {
        'sites': sites,
        'occupancy_source': {'source': '15111714', 'reference_date': '2026-06-30',
                             'publication_date': '2026-08-31', 'coverage': ['2026-07', '2028-06'],
                             'retrieved_at': occupancy['retrieved_utc'], 'sha256': occupancy['sha256']},
    })
    stock_rows = stock['unsold_selected_rows']
    if args.unsold_workbook:
        stock_rows += busan_stock(args.unsold_workbook, unsold_manifest)
    write_snapshot(args.directory / 'unsold.json', {
        f"{row['province']}/{row['district']}": {
            'state': 'observed', 'reference_month': '2026-09', 'unsold_units': row['last_values'][-1],
            'province': row['province'], 'district': row['district'],
            'provenance': {'url': unsold_manifest['metadata'], 'sha256': unsold_manifest['sha256'],
                           'retrieved_at': unsold_manifest['retrieved_utc'], 'source_row': row['row']},
        }
        for row in stock_rows if row['district'] != '계'
    })


if __name__ == '__main__':
    main()
