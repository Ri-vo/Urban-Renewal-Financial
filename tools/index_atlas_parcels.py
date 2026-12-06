"""Build a read-only Atlas parcel index for one complete regional AL_D002 ZIP."""
import argparse
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile

from shapely import to_wkb

from services.review_ui.atlas_parcels import display_address
from tools.import_atlas_parcels import Inventory, add_region_arguments, iter_parcels, resolve_region, sha256

SCHEMA = """
CREATE TABLE edition (region TEXT PRIMARY KEY, edition TEXT NOT NULL, digest TEXT NOT NULL,
                      report TEXT NOT NULL);
CREATE TABLE parcel (
    id INTEGER PRIMARY KEY, pnu TEXT NOT NULL, address TEXT, reverse_address TEXT,
    area REAL NOT NULL, geometry BLOB NOT NULL, shard TEXT NOT NULL,
    source_row INTEGER NOT NULL, attributes TEXT NOT NULL
);
CREATE VIRTUAL TABLE parcel_bounds USING rtree(id,minx,maxx,miny,maxy);
CREATE TABLE exclusions (shard TEXT NOT NULL, source_row INTEGER NOT NULL, pnu TEXT, reason TEXT NOT NULL);
PRAGMA user_version = 1;
"""


def build(source, destination, region):
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, suffix='.building', delete=False) as file:
        stage = Path(file.name)
    stats, excluded = Inventory(), Counter()
    try:
        with closing(sqlite3.connect(stage)) as db:
            db.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; ' + SCHEMA)

            def exclude(shard, row, pnu, reason):
                excluded[reason] += 1
                db.execute('INSERT INTO exclusions VALUES (?,?,?,?)', (shard, row, pnu, reason))

            count = 0
            batch, boxes = [], []
            geometry_types = Counter()

            def flush():
                db.executemany('INSERT INTO parcel VALUES (?,?,?,?,?,?,?,?,?)', batch)
                db.executemany('INSERT INTO parcel_bounds VALUES (?,?,?,?,?)', boxes)
                batch.clear()
                boxes.clear()

            for pnu, address, geom, _, shard, index, attributes in iter_parcels(
                source, region, stats, native=True, on_exclusion=exclude,
            ):
                if geom.is_empty or geom.area <= 0:
                    exclude(shard, index, pnu, 'zero_area')
                    continue
                count += 1
                geometry_types[geom.geom_type] += 1
                address = display_address(pnu, address)
                batch.append((count, pnu, address, address[::-1] if address else None, geom.area, to_wkb(geom),
                              shard, index, json.dumps(attributes, ensure_ascii=False, default=str,
                                                       separators=(',', ':'))))
                west, south, east, north = geom.bounds
                boxes.append((count, west, east, south, north))
                if len(batch) >= 4096:
                    flush()
                    if count % 409600 == 0:
                        print(source.stem, count, flush=True)
            flush()
            db.executescript('CREATE UNIQUE INDEX parcel_pnu ON parcel(pnu);'
                             'CREATE INDEX parcel_address ON parcel(address);'
                             'CREATE INDEX parcel_reverse_address ON parcel(reverse_address COLLATE NOCASE);')
            report = dict(source_rows=stats.source_rows + excluded['deleted'] + excluded['invalid_pnu'],
                          parcels=count, repaired=stats.repaired, exclusions=dict(excluded),
                          geometry_types=dict(geometry_types), source_crs='EPSG:5186',
                          api_crs='EPSG:4326', source_file=source.name, reference_date=None)
            if not count or report['source_rows'] != count + sum(excluded.values()):
                raise ValueError('parcel_count_mismatch')
            db.execute('INSERT INTO edition VALUES (?,?,?,?)',
                       (region.code, source.stem, sha256(source), json.dumps(report)))
            db.commit()
        if os.name == 'nt':
            stage.rename(destination)
        else:
            os.link(stage, destination)
        return report
    finally:
        stage.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    add_region_arguments(parser)
    args = parser.parse_args()
    print(json.dumps(build(args.source, args.output, resolve_region(parser, args))), flush=True)


if __name__ == '__main__':
    main()
