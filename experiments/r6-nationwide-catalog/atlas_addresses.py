"""Project the retained OA-22856 workbook into address-only Atlas observations.

Run from the repository root with the R6 research dependencies available.
Writes deterministic JSON to stdout and performs no data acquisition.
"""
from collections import defaultdict
from hashlib import sha256
import json
import re

from domain.korean_identifiers import canonical_text, legacy_lot_address, project_name_keys
from services.data_adapter._r3.processing.normalize import parse_workbook
from services.review_ui.atlas_catalog import ROOT, _source_catalog


def name_key(value):
    return next((signal.key for signal in project_name_keys(value) if signal.rule == 'name'), None)


def address(district, value):
    raw = canonical_text(value)
    if raw is None:
        return None
    match = re.fullmatch(r'([가-힣0-9]+[동읍면리가])\s*((?:산\s*)?[0-9]+(?:\s*-\s*[0-9]+)?)(?:\s*번지)?(?:\s*일[대원])?', raw)
    return legacy_lot_address(f'서울특별시 {district} {match[1]} {match[2]}') if match else None


def generate():
    manifest, catalog, records = _source_catalog()
    source = next(item for item in manifest if item['file'] == 'seoul.xlsx')
    workbook = ROOT / 'raw' / source['file']
    if sha256(workbook.read_bytes()).hexdigest() != source['sha256']:
        raise ValueError('atlas_address_source_mismatch')
    rows, _ = parse_workbook(workbook, source['reference_date'])
    by_name = defaultdict(list)
    for row in rows:
        by_name[canonical_text(row['district']), name_key(row['site_name'])].append(row)
    candidates = defaultdict(list)
    for record in records:
        raw = record['raw']
        if canonical_text(raw['시도']) == '서울특별시':
            candidates[canonical_text(raw['시군구']), name_key(raw['구역명칭'])].append(record['source_row'])
    locations = {}
    for (district, key), ordinals in candidates.items():
        matches = by_name.get((district, key), ())
        if not district or not key or len(ordinals) != 1 or len(matches) != 1:
            continue
        row, = matches
        lot = address(district, row['lot_address'])
        if lot:
            locations[str(ordinals[0])] = [lot, row['source_code'], row['sheet'], row['source_row']]
    return {'catalog_sha256': catalog['sha256'], 'source_sha256': source['sha256'], 'locations': locations}


if __name__ == '__main__':
    projection = generate()
    locations = projection.pop('locations')
    print(json.dumps(projection, ensure_ascii=False)[:-1] + ', "locations": {')
    print(',\n'.join(f'  "{key}": {json.dumps(locations[key], ensure_ascii=False)}'
                    for key in sorted(locations, key=int)))
    print('}}')
