"""One-time AL_D010 SHP/DBF to local SQLite index; never commit generated data.

The optional sample file restricts record numbers and always marks coverage partial.
Geometry and attributes are read from the same source record number.
"""
import argparse
import json
import sqlite3
import struct
import zipfile
from contextlib import closing
from pathlib import Path

import shapefile
from pyproj import CRS, Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform

from services.review_ui.atlas_buildings import category


def header(dbf):
    data = dbf.read(32)
    count, size, record_size = struct.unpack_from('<IHH', data, 4)
    fields, offset = {}, 1
    for _ in range((size - 33) // 32):
        field = dbf.read(32)
        name = field[:11].split(b'\0', 1)[0].decode('ascii')
        fields[name] = (offset, field[16])
        offset += field[16]
    if dbf.read(1) != b'\r' or offset != record_size:
        raise ValueError('invalid_dbf_header')
    return count, record_size, fields


def field(row, fields, name):
    start, length = fields[name]
    return row[start:start + length].decode('euc-kr').strip(' \x00') or None


def build(archives, destination, sample=None):
    if destination.exists():
        raise FileExistsError('destination already exists')
    selected = None
    if sample:
        selected = {}
        for feature in json.loads(sample.read_text(encoding='utf8'))['features']:
            stem, index = feature['properties']['sample_id'].rsplit(':', 1)
            selected.setdefault(stem, set()).add(int(index))
    editions, invalid, inserted = [], 0, 0
    with closing(sqlite3.connect(destination)) as db:
        db.executescript('CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT);'
                         'CREATE TABLE buildings (id INTEGER PRIMARY KEY, feature TEXT NOT NULL);'
                         'CREATE VIRTUAL TABLE building_bounds USING rtree(id,minx,maxx,miny,maxy);')
        for archive in archives:
            with zipfile.ZipFile(archive) as z:
                for dbfname in sorted(n for n in z.namelist() if n.lower().endswith('.dbf')):
                    stem = dbfname[:-4]
                    if selected is not None and stem not in selected:
                        continue
                    editions.append(stem)
                    crs = CRS.from_wkt(z.read(stem + '.prj').decode('utf8'))
                    project = Transformer.from_crs(crs, 4326, always_xy=True)
                    with z.open(dbfname) as dbf, z.open(stem + '.shp') as shp, z.open(stem + '.shx') as shx:
                        count, record_size, fields = header(dbf)
                        reader = shapefile.Reader(shp=shp, shx=shx)
                        if len(reader.shx_reader.offsets) != count:
                            raise ValueError('shp_dbf_record_count_mismatch')
                        if not {'A1', 'A2', 'A8', 'A9'} <= fields.keys():
                            raise ValueError('missing_building_fields')
                        indices = sorted(selected[stem]) if selected is not None else range(count)
                        for i in indices:
                            if selected is not None:
                                dbf.seek((sum(length for _, length in fields.values()) + 1) * i + 33 + 32 * len(fields))
                            row = dbf.read(record_size)
                            if len(row) != record_size:
                                raise ValueError('truncated_dbf')
                            if row[:1] != b' ':
                                continue
                            try:
                                raw = shape(reader.shape(i).__geo_interface__)
                                if raw.geom_type not in ('Polygon', 'MultiPolygon') or raw.is_empty or not raw.is_valid:
                                    invalid += 1
                                    continue
                                geom = transform(project.transform, raw)
                                if not geom.is_valid or geom.is_empty:
                                    invalid += 1
                                    continue
                                code, name = field(row, fields, 'A8'), field(row, fields, 'A9')
                                feature = {'type': 'Feature', 'geometry': mapping(geom), 'properties': {
                                    'building_id': f'{stem}:{i}', 'source_id': field(row, fields, 'A1'),
                                    'pnu': field(row, fields, 'A2'), 'a8': code, 'a9': name,
                                    'category': category(code, name), 'source_edition': stem}}
                                inserted += 1
                                db.execute('INSERT INTO buildings VALUES (?,?)', (inserted, json.dumps(feature, ensure_ascii=False)))
                                west, south, east, north = geom.bounds
                                db.execute('INSERT INTO building_bounds VALUES (?,?,?,?,?)', (inserted, west, east, south, north))
                            except (ValueError, TypeError, UnicodeError, shapefile.ShapefileException):
                                invalid += 1
                    db.commit()
        if not editions or (selected is not None and set(editions) != set(selected)):
            raise ValueError('missing_sample_source')
        db.executemany('INSERT INTO metadata VALUES (?,?)', [('schema', 'al_d010_v1'),
            ('source_editions', json.dumps(editions)), ('complete', 'false' if sample else 'true'),
            ('invalid_count', str(invalid))])
        db.commit()
    return inserted, invalid


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--sample', type=Path)
    parser.add_argument('archives', nargs='+', type=Path)
    args = parser.parse_args()
    print('indexed / invalid:', *build(args.archives, args.output, args.sample))
