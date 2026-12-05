"""Validate and activate a regional cadastral snapshot."""
import argparse
from dataclasses import dataclass, field
from datetime import date
from math import isfinite
from pathlib import Path, PurePosixPath
import re
from zipfile import ZipFile

from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError
import shapefile
import shapely
from shapely.errors import ShapelyError
from shapely.geometry import box

from services.review_ui.atlas_parcels import connect, parse_bounds
from tools.parse_gocheok_cadastral import (
    extract_shape_set, file_set, parcel_geometry, read_pnu_rows, sha256, verify_shape_headers,
)

DDL = Path(__file__).resolve().parents[1] / 'services' / 'review_ui' / 'atlas_parcels.sql'
SEOUL_DISTRICTS = frozenset("""
11110 11140 11170 11200 11215 11230 11260 11290 11305 11320 11350 11380 11410
11440 11470 11500 11530 11545 11560 11590 11620 11650 11680 11710 11740
""".split())
GYEONGGI_DISTRICTS = frozenset("""
41111 41113 41115 41117 41131 41133 41135 41150 41171 41173 41190 41192 41194
41196 41210 41220 41250 41271 41273 41281 41285 41287 41290 41310 41360 41370
41390 41410 41430 41450 41461 41463 41465 41480 41500 41550 41570 41591 41593
41595 41597 41610 41630 41650 41670 41800 41820 41830
""".split())


@dataclass(frozen=True)
class Region:
    code: str
    districts: frozenset[str]
    shard_count: int


REGIONS = {
    'seoul': Region('11', SEOUL_DISTRICTS, 1),
    'gyeonggi': Region('41', GYEONGGI_DISTRICTS, 6),
}

def add_region_arguments(parser):
    parser.add_argument('--region', required=True, help='Legacy region name or two-digit source code')
    parser.add_argument('--district', action='append', help='Expected five-digit district code (repeatable)')
    parser.add_argument('--shard-count', type=int, help='Expected complete archive shard count')


def resolve_region(parser, args):
    if args.region in REGIONS and args.district is None and args.shard_count is None:
        return REGIONS[args.region]
    if (not re.fullmatch('[0-9]{2}', args.region) or not args.district
            or not args.shard_count or args.shard_count < 1
            or any(not re.fullmatch(args.region + '[0-9]{3}', code) for code in args.district)):
        parser.error('new regions require a two-digit code, expected district codes and a positive shard count')
    return Region(args.region, frozenset(args.district), args.shard_count)


@dataclass
class Inventory:
    source_rows: int = 0
    parcels: int = 0
    repaired: int = 0
    extents: list = field(default_factory=list)

    @property
    def bounds(self):
        return (
            min(bounds[0] for bounds in self.extents), min(bounds[1] for bounds in self.extents),
            max(bounds[2] for bounds in self.extents), max(bounds[3] for bounds in self.extents),
        )


def verified_shards(archive, source, region):
    if not re.fullmatch(rf'AL_D002_{region.code}_[0-9]{{8}}', source.stem):
        raise ValueError(f'expected an AL_D002 regional ZIP for {region.code}')
    files = [PurePosixPath(name) for name in archive.namelist() if not name.endswith('/')]
    shapes = sorted(path for path in files if path.suffix.lower() == '.shp')
    expected = {source.stem, *(f'{source.stem}({i})' for i in range(2, region.shard_count + 1))}
    if len(shapes) != region.shard_count or {path.stem for path in shapes} != expected:
        raise ValueError(f'expected the complete {region.shard_count}-shard regional archive')
    components = []
    for shape in shapes:
        parts = file_set(files, shape)
        if archive.read(shape.with_suffix('.cpg').as_posix()).strip() != b'EUC-KR':
            raise ValueError(f'{shape}: expected EUC-KR CPG')
        crs = CRS.from_wkt(archive.read(parts['.prj'].as_posix()).decode('utf-8-sig').strip())
        # The provider WKT uses ESRI datum labels but declares EPSG:5186 explicitly.
        if crs.to_json_dict().get('id') != {'authority': 'EPSG', 'code': 5186}:
            raise ValueError(f'{shape}: expected EPSG:5186 PRJ')
        components.append(parts)
    return components


def repair_polygon(geom):
    """Keep the polygonal portion of GEOS's repair and reject collapsed parcels."""
    repaired = shapely.make_valid(geom)
    if repaired.geom_type == 'GeometryCollection':
        repaired = shapely.union_all([
            part for part in repaired.geoms if part.geom_type in ('Polygon', 'MultiPolygon')
        ])
    if repaired.geom_type not in ('Polygon', 'MultiPolygon') or repaired.is_empty or not repaired.is_valid:
        raise ValueError('source geometry has no usable polygon after repair')
    return repaired


def iter_parcels(source, region, inventory, *, bounds=None, pnu_field='A1',
                 address_fields=('A3', 'A4'), encoding='euc-kr', fixture=False,
                 native=False, on_exclusion=None):
    if native and bounds:
        raise ValueError('native mode requires a full shard scan')
    viewport = box(*bounds) if bounds else None
    seen, districts = set(), set()
    with ZipFile(source) as archive:
        if fixture:
            files = [PurePosixPath(name) for name in archive.namelist()]
            shards = [file_set(files, next(path for path in files if path.suffix == '.shp'))]
        else:
            shards = verified_shards(archive, source, region)
        for shard in shards:
            with extract_shape_set(archive, shard) as paths, paths['.dbf'].open('rb') as dbf, shapefile.Reader(
                shp=str(paths['.shp']), shx=str(paths['.shx']), dbf=str(paths['.dbf']), encoding=encoding,
            ) as reader:
                crs = CRS.from_wkt(paths['.prj'].read_text(encoding='utf-8-sig').strip())
                forward = Transformer.from_crs(crs, 4326, always_xy=True)
                inventory.extents.append(forward.transform_bounds(*reader.bbox, densify_pts=101, errcheck=True))
                shard_name = shard['.shp'].name
                def exclude(index, pnu, reason):
                    on_exclusion(shard_name, index, pnu, reason)

                fields, pnu_column, count, rows = read_pnu_rows(
                    dbf, pnu_field, on_exclusion=exclude if on_exclusion is not None else None,
                )
                verify_shape_headers(paths, count)
                if pnu_column['type'] != 'C' or pnu_column['width'] != 19:
                    raise ValueError('regional PNU must be a 19-byte DBF text field')
                if set(address_fields) - {item['name'] for item in fields if item['type'] == 'C'}:
                    raise ValueError('address text field missing from DBF')
                indices = None
                if bounds:
                    reverse = Transformer.from_crs(4326, crs, always_xy=True)
                    native_bounds = reverse.transform_bounds(*bounds, densify_pts=101, errcheck=True)
                    indices = {shape.oid for shape in reader.iterShapes(bbox=native_bounds) if shape is not None}
                # Read in SHX/DBF order and keep PNUs as the parser's exact ASCII strings.
                for index, pnu in rows:
                    district = pnu[:5]
                    if district not in region.districts or pnu in seen:
                        if on_exclusion is not None:
                            exclude(index, pnu, 'unexpected_district' if district not in region.districts else 'duplicate_pnu')
                            inventory.source_rows += 1
                            continue
                        raise ValueError(f'{pnu}: unexpected district or duplicate PNU')
                    districts.add(district)
                    seen.add(pnu)
                    inventory.source_rows += 1
                    if indices is not None and index not in indices:
                        continue
                    try:
                        geom = parcel_geometry(reader.shape(index), allow_invalid_rings=True)
                        repaired = not geom.is_valid
                        if repaired:
                            geom = repair_polygon(geom)
                        projected = geom if native else shapely.transform(geom, forward.transform, interleaved=False)
                        if not native and any(not isfinite(v) for xy in shapely.get_coordinates(projected) for v in xy):
                            raise ValueError('non-finite transformed coordinates')
                        if not native and not projected.is_valid:
                            projected = repair_polygon(projected)
                            repaired = True
                        if viewport is not None and not projected.intersects(viewport):
                            continue
                        record = reader.record(index) if native else (reader.record(index, fields=address_fields) if address_fields else {})
                        address = ' '.join(str(record[key]).strip() for key in address_fields if record[key]) or None
                        geom = projected if native else shapely.orient_polygons(projected)
                        inventory.parcels += 1
                        inventory.repaired += repaired
                        if native:
                            yield pnu, address, geom, repaired, shard_name, index, record.as_dict()
                        else:
                            yield pnu, address, geom, repaired
                    except (ValueError, ProjError, ShapelyError, shapefile.ShapefileException) as error:
                        if on_exclusion is not None:
                            exclude(index, pnu, 'invalid_geometry_or_attributes')
                            continue
                        raise ValueError(f'{pnu}: {error}') from error
    if districts != region.districts:
        raise ValueError(f'regional district set incomplete: {sorted(region.districts - districts)}')
    if bounds is None and not inventory.parcels:
        raise ValueError('no validated polygons in the regional archive')


def extract(source, bounds, pnu_field, address_fields, encoding):
    """Bounded extraction used by the existing synthetic pilot regression."""
    return [
        (pnu, address, shapely.to_wkb(geom, byte_order=1, flavor='iso'))
        for pnu, address, geom, _ in iter_parcels(
            source, REGIONS['seoul'], Inventory(), bounds=bounds, pnu_field=pnu_field,
            address_fields=address_fields, encoding=encoding, fixture=True,
        )
    ]


def prepare_schema(db):
    # Release migration locks before streaming a regional edition.
    with db.transaction():
        db.execute('SELECT pg_advisory_xact_lock(11530106)')
        db.execute(DDL.read_text(encoding='utf8'))


def activate(db, source, region, edition, reference_date, digest):
    db.execute('SELECT pg_advisory_xact_lock(11530106)')
    stored = db.execute(
        """SELECT region, source_sha256, source_name, reference_date, coverage_is_extent, parcel_count
           FROM atlas.edition WHERE edition = %s""", (edition,),
    ).fetchone()
    identity = region.code, digest, source.name, reference_date, True
    if stored is None:
        # Coverage and count are updated before activation, in this same transaction.
        db.execute(
            """INSERT INTO atlas.edition
               (edition, region, reference_date, source_sha256, source_name, coverage, coverage_is_extent)
               VALUES (%s, %s, %s, %s, %s, ST_MakeEnvelope(0, 0, 1, 1, 4326), true)""",
            (edition, region.code, reference_date, digest, source.name),
        )
        inventory = Inventory()
        with db.cursor() as cursor, cursor.copy(
            'COPY atlas.parcel (edition, pnu, address, geom, geometry_repaired) FROM STDIN'
        ) as copy:
            for pnu, address, geom, repaired in iter_parcels(source, region, inventory):
                ewkb = shapely.to_wkb(shapely.set_srid(geom, 4326), hex=True, include_srid=True)
                copy.write_row((edition, pnu, address, ewkb, repaired))
        if inventory.parcels != inventory.source_rows:
            raise ValueError('regional import did not include every live DBF record')
        db.execute(
            """UPDATE atlas.edition SET coverage = ST_MakeEnvelope(%s, %s, %s, %s, 4326),
               parcel_count = %s WHERE edition = %s""",
            (*inventory.bounds, inventory.parcels, edition),
        )
        db.execute('ANALYZE atlas.parcel')
        expected_count = inventory.parcels
    elif stored[:5] == identity and stored[5] is not None:
        expected_count = stored[5]
    else:
        raise ValueError('edition already exists with a different region, source, reference date, or import scope')
    count, repaired = db.execute(
        'SELECT count(*), count(*) FILTER (WHERE geometry_repaired) FROM atlas.parcel WHERE edition = %s',
        (edition,),
    ).fetchone()
    if count != expected_count:
        raise ValueError(f'edition inventory mismatch: expected {expected_count}, found {count}')
    db.execute(
        """INSERT INTO atlas.active_edition (region, edition) VALUES (%s, %s)
           ON CONFLICT (region) DO UPDATE SET edition = EXCLUDED.edition""", (region.code, edition),
    )
    return count, repaired


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    add_region_arguments(parser)
    parser.add_argument('--edition', help='Defaults to the source ZIP stem')
    parser.add_argument('--sha256', required=True, help='Expected SHA-256 of the source ZIP')
    validation = parser.add_mutually_exclusive_group()
    validation.add_argument('--verify-bbox', type=parse_bounds, help='Verify a viewport from ZIP without writing to DB')
    validation.add_argument('--validate-only', action='store_true', help='Normalize all source rows without writing to DB')
    args = parser.parse_args()
    if args.source.suffix.lower() != '.zip' or not re.fullmatch(r'[0-9a-fA-F]{64}', args.sha256):
        parser.error('supply a regional ZIP and an exact SHA-256')
    if args.edition is not None and not args.edition.strip():
        parser.error('--edition cannot be blank')
    digest = sha256(args.source)
    if digest != args.sha256.lower():
        parser.error('source SHA-256 does not match')
    region = resolve_region(parser, args)
    date_suffix = args.source.stem.rsplit('_', 1)[-1]
    reference_date = date.fromisoformat(f'{date_suffix[:4]}-{date_suffix[4:6]}-{date_suffix[6:]}')
    edition = args.edition or args.source.stem
    if args.verify_bbox or args.validate_only:
        inventory = Inventory()
        for _ in iter_parcels(args.source, region, inventory, bounds=args.verify_bbox):
            pass
        scope = f'intersect {args.verify_bbox}' if args.verify_bbox else 'validated'
        print(f'{edition} ({reference_date}) · {inventory.source_rows} source rows · '
              f'{inventory.parcels} {scope} · {inventory.repaired} repaired · extent {inventory.bounds}')
    else:
        with connect() as db:
            prepare_schema(db)
            count, repaired = activate(db, args.source, region, edition, reference_date, digest)
        print(f'Active edition {edition} ({reference_date}) · region {region.code} · {count} parcels · {repaired} repaired')


if __name__ == '__main__':
    main()
