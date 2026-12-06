"""Normalize the official SGIS 2025 Q2 boundary archive into a validated GeoJSON edition."""
import argparse
import hashlib
import io
import json
import zipfile
from collections import Counter
from pathlib import Path

import shapefile
from pyproj import CRS
from shapely.geometry import shape

LAYERS = {
    'sido': ('bnd_sido_00_2025_2Q', 'SIDO_CD', 'SIDO_NM'),
    'sigungu': ('bnd_sigungu_00_2025_2Q', 'SIGUNGU_CD', 'SIGUNGU_NM'),
    'emd': ('bnd_dong_00_2025_2Q', 'ADM_CD', 'ADM_NM'),
}


def normalize(archive, output, regions=()):
    archive = Path(archive)
    digest = hashlib.sha256()
    with archive.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    features, invalid, duplicates = [], [], []
    counts = Counter()
    seen = set()
    with zipfile.ZipFile(archive) as source:
        for level, (basename, code_field, name_field) in LAYERS.items():
            matches = [item[:-4] for item in source.namelist() if item.endswith('/' + basename + '.shp')]
            if len(matches) != 1:
                raise ValueError('sgis_layer_missing_or_ambiguous:' + level)
            prefix = matches[0]
            crs = CRS.from_wkt(source.read(prefix + '.prj').decode('utf-8'))
            if crs.to_epsg() != 5179:
                raise ValueError('sgis_unexpected_crs')
            encoding = source.read(prefix + '.cpg').decode('ascii').strip()
            if encoding.upper() not in ('UTF-8', 'UTF8'):
                raise ValueError('sgis_unexpected_encoding')
            reader = shapefile.Reader(
                shp=io.BytesIO(source.read(prefix + '.shp')),
                shx=io.BytesIO(source.read(prefix + '.shx')),
                dbf=io.BytesIO(source.read(prefix + '.dbf')), encoding='utf8')
            for item in reader.iterShapeRecords():
                row = item.record.as_dict()
                code = str(row[code_field]).strip()
                if regions and code[:2] not in regions:
                    continue
                if row['BASE_DATE'] != '20250630':
                    raise ValueError('sgis_reference_date_mismatch')
                name = str(row[name_field]).strip()
                key = (level, code)
                if key in seen:
                    duplicates.append(key)
                    continue
                seen.add(key)
                geometry = item.shape.__geo_interface__
                parsed = shape(geometry)
                if parsed.is_empty or not parsed.is_valid or parsed.geom_type not in ('Polygon', 'MultiPolygon'):
                    invalid.append(key)
                    continue
                features.append({'type': 'Feature', 'geometry': geometry,
                                 'properties': {'level': level, 'code': code, 'name': name}})
                counts[level] += 1
    if invalid or duplicates:
        raise ValueError(f'sgis_invalid_or_duplicate: invalid={invalid}, duplicates={duplicates}')
    if not features:
        raise ValueError('sgis_no_matching_regions')
    payload = {'type': 'FeatureCollection', 'synthetic': False, 'crs': 'EPSG:5179',
               'provenance': {'dataset_id': '15129688', 'reference_date': '2025-06-30',
                              'archive_sha256': digest.hexdigest(),
                              'regions': list(regions) or sorted(code for level, code in seen if level == 'sido'),
                              'classification': 'administrative', 'counts': dict(counts),
                              'invalid': 0, 'duplicates': 0},
               'features': features}
    Path(output).write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')), encoding='utf8')
    return payload['provenance']


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive')
    parser.add_argument('output')
    parser.add_argument('--regions', nargs='+', default=[])
    args = parser.parse_args()
    print(json.dumps(normalize(args.archive, args.output, tuple(args.regions)), ensure_ascii=False))
