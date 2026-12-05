"""Read-only regional AL_D002 SQLite RTree files for the Atlas inventory contract."""
from contextlib import closing, contextmanager
from functools import lru_cache
import json
from pathlib import Path
import re
import sqlite3

from pyproj import Transformer
import shapely
from shapely.geometry import box, mapping

from .atlas_parcels import InventoryUnavailable, has_province_prefix


@lru_cache(maxsize=1)
def projections():
    return (Transformer.from_crs(4326, 5186, always_xy=True),
            Transformer.from_crs(5186, 4326, always_xy=True))


def connect_file(path):
    return sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)


class IndexedParcelInventory:
    inventory_mode = 'file'

    def __init__(self, folder):
        folder = Path(folder)
        self.files = {}
        try:
            for path in sorted(folder.glob('parcels-*.sqlite')):
                match = re.fullmatch(r'parcels-([0-9]{2})\.sqlite', path.name)
                if not match or not path.is_file():
                    continue
                region = match[1]
                with closing(connect_file(path)) as db:
                    schema, = db.execute('PRAGMA user_version').fetchone()
                    actual_region, edition, digest, report = db.execute('SELECT * FROM edition').fetchone()
                if schema != 1 or actual_region != region:
                    raise ValueError('unexpected parcel index format or region')
                self.files[region] = path, edition, digest, json.loads(report)
        except (OSError, sqlite3.Error, ValueError, TypeError) as error:
            raise InventoryUnavailable('atlas_invalid_parcel_index') from error
        if not self.files:
            raise InventoryUnavailable('atlas_parcel_index_missing')

    @contextmanager
    def _open(self, path):
        try:
            with closing(connect_file(path)) as db:
                yield db
        except (OSError, sqlite3.Error) as error:
            raise InventoryUnavailable('atlas_parcel_index_unavailable') from error

    @staticmethod
    def _feature(row, region, edition, geom, attributes=False):
        pnu, address, area, _, *raw = row
        properties = {'pnu': pnu, 'address': address, 'region': region, 'source_edition': edition,
                      'reference_date': None, 'map_area_m2': area}
        if attributes:
            shard, source_row, source_attributes = raw
            properties.update(source_shard=shard, source_row=source_row,
                              source_attributes=json.loads(source_attributes)
                              if isinstance(source_attributes, str) else source_attributes)
        return {'type': 'Feature', 'geometry': mapping(shapely.orient_polygons(geom)), 'properties': properties}

    @staticmethod
    def _wgs(geometry):
        return shapely.transform(shapely.from_wkb(geometry), projections()[1].transform, interleaved=False)

    def viewport(self, bounds, limit):
        west, south, east, north = bounds
        if east < 124 or west > 132 or north < 32 or south > 40:
            return [], 'outside', []
        # Clip the query to the operating CRS' Korean envelope before transformation.
        native = projections()[0].transform_bounds(
            max(west, 124), max(south, 32), min(east, 132), min(north, 40), densify_pts=101, errcheck=True,
        )
        x1, y1, x2, y2 = native
        window = box(*bounds)
        result, sources = [], []
        for region, (path, edition, digest, _) in self.files.items():
            before = len(result)
            with self._open(path) as db:
                cursor = db.execute('''SELECT p.pnu,p.address,p.area,p.geometry
                    FROM parcel_bounds b CROSS JOIN parcel p ON b.id=p.id
                    WHERE b.maxx>=? AND b.minx<=? AND b.maxy>=? AND b.miny<=?
                    ORDER BY b.minx, b.miny, p.pnu''',
                    (x1 - 1, x2 + 1, y1 - 1, y2 + 1))
                for row in cursor:
                    geom = self._wgs(row[3])
                    if geom.intersects(window):
                        result.append(self._feature(row, region, edition, geom))
                        if len(result) == limit:
                            break
            if len(result) != before:
                sources.append(dict(region=region, source_edition=edition, reference_date=None, source_sha256=digest))
            if len(result) == limit:
                break
        return result, 'unknown', sources

    def candidates(self, pnus):
        return [(p['source_edition'], None, p['pnu'], f['geometry'])
                for f in self.find_parcels(pnus=pnus, limit=len(pnus), attributes=False)
                for p in [f['properties']]]

    def find_parcels(self, *, pnus=(), lot=None, related=(), limit, attributes=True):
        result = {}
        columns = 'pnu,address,area,geometry'
        if attributes:
            columns += ',shard,source_row,attributes'
        for region, (path, edition, _, _) in self.files.items():
            with self._open(path) as db:
                def add(rows):
                    for row in rows:
                        if row[0] not in result:
                            result[row[0]] = self._feature(row, region, edition, self._wgs(row[3]), attributes=attributes)
                        if len(result) >= limit:
                            return True
                    return False

                selected = sorted(pnu for pnu in pnus if pnu[:2] == region)[:limit]
                if selected and add(db.execute(
                    f'SELECT {columns} FROM parcel WHERE pnu IN ({",".join("?" for _ in selected)}) ORDER BY pnu',
                    selected,
                )):
                    break
                for address in ([lot] if lot else related):
                    if has_province_prefix(address):
                        rows = db.execute(f'SELECT {columns} FROM parcel WHERE address=? LIMIT ?', (address, limit))
                    else:
                        prefix = address[::-1].replace('!', '!!').replace('%', '!%').replace('_', '!_')
                        rows = db.execute(f"""SELECT {columns} FROM parcel WHERE reverse_address LIKE ? ESCAPE '!'
                                               OR reverse_address = ? LIMIT ?""", (prefix + ' %', address[::-1], limit))
                    if add(rows):
                        break
            if len(result) >= limit:
                break
        return list(result.values())
