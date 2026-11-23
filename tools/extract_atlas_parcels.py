"""Prepare an opt-in Atlas GeoJSON sample from the local AL_D002 snapshots."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from zipfile import ZipFile

from pyproj import CRS, Transformer
import shapefile
import shapely
from shapely.geometry import mapping

from services.review_ui.atlas_parcels import display_address
from tools.parse_gocheok_cadastral import parcel_geometry, read_pnu_rows, sha256

SAMPLES = (
    '1153010600100630006', '1153010600101480001', '1153010600101810008',
    '1111011300100820001', '4121010200102220001', '4121010200104180000',
)


def extract(source, region, wanted):
    matches = {}
    with ZipFile(source) as archive:
        for name in archive.namelist():
            if not name.lower().endswith('.dbf'):
                continue
            with archive.open(name) as dbf:
                _, field, count, rows = read_pnu_rows(dbf, 'A1')
                if (field['type'], field['width']) != ('C', 19):
                    raise ValueError('AL_D002 A1 must be DBF text C(19)')
                hits = [(index, pnu) for index, pnu in rows if pnu in wanted]
            if not hits:
                continue
            stem = name[:-4]
            crs = CRS.from_wkt(archive.read(stem + '.prj').decode('utf-8-sig').strip())
            if crs.to_json_dict().get('id') != {'authority': 'EPSG', 'code': 5186}:
                raise ValueError('AL_D002 snapshot must declare EPSG:5186')
            forward = Transformer.from_crs(crs, 4326, always_xy=True)
            with (archive.open(stem + '.shp') as shp, archive.open(stem + '.shx') as shx,
                  archive.open(name) as dbf, shapefile.Reader(shp=shp, shx=shx, dbf=dbf, encoding='euc-kr') as reader):
                if len(reader.shx_reader.offsets) != count:
                    raise ValueError('AL_D002 DBF and SHX counts differ')
                for index, pnu in hits:
                    row = reader.record(index, fields=['A1', 'A3', 'A4'])
                    if pnu in matches or row['A1'] != pnu:
                        raise ValueError(f'Duplicate or mismatched PNU: {pnu}')
                    geometry = parcel_geometry(reader.shape(index))
                    projected = shapely.orient_polygons(shapely.transform(geometry, forward.transform, interleaved=False))
                    if projected.is_empty or not projected.is_valid:
                        raise ValueError(f'Invalid projected parcel: {pnu}')
                    address = display_address(pnu, f"{row['A3']} {row['A4']}")
                    matches[pnu] = {
                        'type': 'Feature', 'geometry': mapping(projected), 'properties': {
                            'pnu': pnu, 'region': region, 'address': address, 'source_edition': source.stem,
                            'source_shard': stem + '.shp', 'reference_date': None, 'map_area_m2': geometry.area,
                        },
                    }
    if set(matches) != wanted:
        raise ValueError(f'Missing PNUs: {sorted(wanted - matches.keys())}')
    return list(matches.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources', type=Path, default=Path('geometric_diagram'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    features, sources = [], []
    grouped = defaultdict(set)
    for pnu in SAMPLES:
        grouped[pnu[:2]].add(pnu)
    for region, wanted in grouped.items():
        source = args.sources / f'AL_D002_{region}_20261108.zip'
        features.extend(extract(source, region, wanted))
        sources.append(dict(archive=str(source.resolve()), sha256=sha256(source), source_crs='EPSG:5186'))
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(dict(type='FeatureCollection', features=features, sources=sources), stream, ensure_ascii=False, indent=2)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
