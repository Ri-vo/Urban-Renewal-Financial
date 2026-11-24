"""Inspect cadastral parcels from a local ZIP or shapefile (Gocheok-dong by default)."""

import argparse
from contextlib import contextmanager
from datetime import date
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import shutil
from struct import unpack_from
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

import pyproj
import shapefile
import shapely
from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError
from shapely.errors import GEOSException
from shapely.geometry import MultiPolygon, Polygon, mapping
from shapely.ops import transform
from shapely.validation import explain_validity


PARCELS = {
    "1153010600101480000": "Gocheok-dong 148",
    "1153010600101480001": "Gocheok-dong 148-1",
}
# A coarse location sanity check (west, south, east, north), not a legal boundary.
GOCHEOK_BOUNDS = (126.84, 37.49, 126.88, 37.52)
SUFFIXES = (".shp", ".shx", ".dbf", ".prj")


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def file_set(files, shp):
    components = {}
    for suffix in SUFFIXES:
        matches = [item for item in files if item.parent == shp.parent
                   and item.stem == shp.stem and item.suffix.lower() == suffix]
        if len(matches) != 1:
            raise ValueError(f"{shp}: expected one matching {suffix}, found {len(matches)}")
        components[suffix] = matches[0]
    return components


@contextmanager
def source_files(source):
    if source.suffix.lower() == ".shp":
        yield file_set(list(source.parent.iterdir()), source)
        return
    if source.suffix.lower() != ".zip":
        raise ValueError("Source must be a .zip or .shp file")
    with ZipFile(source) as archive:
        members = [name for name in archive.namelist() if not name.endswith("/")]
        files = [PurePosixPath(name) for name in members]
        shapes = [path for path in files if path.suffix.lower() == ".shp"]
        if len(shapes) != 1:
            raise ValueError(f"ZIP must contain one .shp file, found {len(shapes)}")
        with extract_shape_set(archive, file_set(files, shapes[0])) as paths:
            yield paths


@contextmanager
def extract_shape_set(archive, components):
    with TemporaryDirectory() as temp:
        members = {PurePosixPath(item.filename): item for item in archive.infolist() if not item.is_dir()}
        paths = {}
        for suffix, member in components.items():
            target = Path(temp) / ("layer" + suffix)
            with archive.open(members[member]) as data, target.open("wb") as out:
                shutil.copyfileobj(data, out)
            paths[suffix] = target
        yield paths


def read_pnu_rows(dbf, pnu_field, *, on_exclusion=None):
    """Return the column metadata and an iterator over exact, live DBF row identifiers."""
    header = dbf.read(32)
    if len(header) != 32:
        raise ValueError("Truncated DBF header")
    count, header_size, record_size = unpack_from("<IHH", header, 4)
    if header_size < 33 or (header_size - 33) % 32:
        raise ValueError("Unexpected DBF header size")
    fields = []
    offset = 1  # One deletion marker precedes each row.
    pnu_columns = []
    for _ in range((header_size - 33) // 32):
        descriptor = dbf.read(32)
        if len(descriptor) != 32:
            raise ValueError("Truncated DBF field descriptor")
        name = descriptor[:11].split(b"\0", 1)[0].decode("ascii")
        kind, width, decimals = chr(descriptor[11]), descriptor[16], descriptor[17]
        field = {"name": name, "type": kind, "width": width, "decimals": decimals}
        fields.append(field)
        if name == pnu_field:
            pnu_columns.append((field, slice(offset, offset + width)))
        offset += width
    if dbf.read(1) != b"\r" or record_size != offset:
        raise ValueError("Inconsistent DBF field layout")
    if len(pnu_columns) != 1:
        raise ValueError(f"Expected one DBF field named {pnu_field}, found {len(pnu_columns)}")
    field, column = pnu_columns[0]
    if field["type"] not in {"C", "N", "F"} or field["width"] < 19 or field["decimals"]:
        raise ValueError(f"DBF field cannot store a plain 19-digit PNU without loss: {field}")

    def rows():
        for index in range(count):
            row = dbf.read(record_size)
            if len(row) != record_size or row[:1] not in {b" ", b"*"}:
                raise ValueError(f"Truncated DBF record or invalid deletion flag at row {index + 1}")
            if row[:1] == b"*":
                if on_exclusion is not None:
                    on_exclusion(index, None, "deleted")
                continue
            raw = row[column].strip(b" ")
            if len(raw) != 19 or not raw.isdigit():
                if on_exclusion is not None:
                    on_exclusion(index, None, "invalid_pnu")
                    continue
                raise ValueError(f"DBF row {index + 1} has no exact 19-digit {pnu_field}")
            yield index, raw.decode("ascii")

    return fields, field, count, rows()


def scan_dbf(path, pnu_field, pnus=PARCELS):
    with path.open("rb") as dbf:
        fields, field, count, rows = read_pnu_rows(dbf, pnu_field)
        matches = {pnu: [] for pnu in pnus}
        for index, pnu in rows:
            if pnu in matches:
                matches[pnu].append(index)
    return fields, field, count, matches

def verify_shape_headers(paths, count):
    headers = {}
    for suffix in (".shp", ".shx"):
        path = paths[suffix]
        with path.open("rb") as file:
            header = file.read(100)
        if (len(header) != 100 or unpack_from(">i", header)[0] != 9994
                or unpack_from(">i", header, 24)[0] * 2 != path.stat().st_size):
            raise ValueError(f"Invalid {suffix} file header or length")
        headers[suffix] = header
    if headers[".shp"][28:] != headers[".shx"][28:]:
        raise ValueError("SHP and SHX headers describe different layers")
    if paths[".shx"].stat().st_size != 100 + 8 * count:
        raise ValueError("SHX geometry count and DBF row count differ")


def parcel_geometry(raw, *, allow_invalid_rings=False):
    if raw.shapeType not in (shapefile.POLYGON, shapefile.POLYGONM, shapefile.POLYGONZ):
        raise ValueError(f"Expected a polygon shape, got {raw.shapeTypeName}")
    if not raw.points or not raw.parts:
        raise ValueError("Empty polygon")
    if any(not math.isfinite(value) for point in raw.points for value in point):
        raise ValueError("Non-finite source coordinates")
    if hasattr(raw, "z") and any(not math.isfinite(z) for z in raw.z):
        raise ValueError("Non-finite source elevation")
    rings = [raw.points[start:end] for start, end in zip(
        raw.parts, [*raw.parts[1:], len(raw.points)], strict=True
    )]
    if any(len(ring) < 4 or ring[0] != ring[-1] for ring in rings):
        raise ValueError("Open or undersized polygon ring")
    if not allow_invalid_rings:
        for ring in rings:
            polygon = Polygon(ring)
            if not polygon.is_valid:
                raise ValueError(explain_validity(polygon))
    ring_errors = {}
    grouped = shapefile.organize_polygon_rings(rings, return_errors=ring_errors)
    if ring_errors:
        raise ValueError(f"Invalid shapefile ring layout: {ring_errors}")
    polygons = [Polygon(rings[0], rings[1:]) for rings in grouped]
    return polygons[0] if len(polygons) == 1 else MultiPolygon(polygons)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                    encoding="utf-8")


def inspect(source, output, pnu_field, release_date, pnu=None):
    parcels = PARCELS if pnu is None else {pnu: PARCELS.get(pnu, f"Parcel {pnu}")}
    with source_files(source) as paths:
        fields, field, count, matches = scan_dbf(paths[".dbf"], pnu_field, parcels)
        verify_shape_headers(paths, count)
        wkt = paths[".prj"].read_text(encoding="utf-8-sig").strip()
        crs = CRS.from_wkt(wkt)
        transformer = Transformer.from_crs(crs, 4326, always_xy=True)
        crs_info = {
            "name": crs.name,
            "declared_authority": crs.to_json_dict().get("id"),
            "identified_epsg": crs.to_epsg(),
            "prj_wkt": wkt,
        }
        report = {
            "source": source.name,
            "source_sha256": sha256(source),
            "release_date": release_date.isoformat() if release_date else None,
            "component_sha256": {suffix: sha256(path) for suffix, path in paths.items()},
            "source_crs": crs_info,
            "output_crs": "EPSG:4326 (longitude, latitude; 2D)",
            "software": {"pyshp": shapefile.__version__, "shapely": shapely.__version__,
                         "pyproj": pyproj.__version__, "proj": pyproj.proj_version_str},
            "dbf_row_count": count,
            "dbf_fields": fields,
            "pnu_field": field,
            "parcels": {},
        }
        exports = {}
        with shapefile.Reader(shp=str(paths[".shp"]), shx=str(paths[".shx"])) as reader:
            for pnu, indices in matches.items():
                result = {
                    "parcel": parcels[pnu], "requested_pnu": pnu,
                    "source_pnu": pnu if indices else None, "match_count": len(indices),
                    "source_crs": crs_info["name"], "geometry_type": None,
                    "valid": None, "transformed_bounds": None, "preview": None,
                }
                report["parcels"][pnu] = result
                if len(indices) != 1:
                    result["reason"] = "ambiguous_match" if indices else "no_match"
                    continue
                try:
                    raw = reader.shape(indices[0])
                    result["geometry_type"] = raw.shapeTypeName
                    geometry = parcel_geometry(raw)
                    result["geometry_type"] = geometry.geom_type
                    result["valid"] = geometry.is_valid
                    if not geometry.is_valid:
                        raise ValueError(explain_validity(geometry))
                    projected = transform(  # Source Z/M semantics are unspecified.
                        lambda x, y: transformer.transform(x, y, errcheck=True), geometry
                    )
                    if not all(math.isfinite(v) for point in shapely.get_coordinates(projected)
                               for v in point):
                        raise ValueError("Non-finite transformed coordinates")
                    result["transformed_bounds"] = projected.bounds
                    if not projected.is_valid:
                        raise ValueError("Invalid transformed geometry: " + explain_validity(projected))
                    west, south, east, north = projected.bounds
                    if not (-180 <= west <= east <= 180 and -90 <= south <= north <= 90):
                        raise ValueError("Transformed bounds outside longitude/latitude limits")
                    if pnu in PARCELS:
                        x0, y0, x1, y1 = GOCHEOK_BOUNDS
                        if not (x0 <= west <= east <= x1 and y0 <= south <= north <= y1):
                            raise ValueError("Transformed bounds outside the Gocheok-dong sanity window")
                except (ValueError, GEOSException, ProjError, shapefile.ShapefileException) as exc:
                    if result["valid"] is None:
                        result["valid"] = False
                    result["reason"] = str(exc)
                    continue
                result["preview"] = f"{pnu}.geojson"
                exports[pnu] = {
                    "type": "Feature",
                    "properties": {"pnu": pnu, "parcel": parcels[pnu],
                                   "usage": "individual_reference_parcel"},
                    "geometry": mapping(shapely.orient_polygons(projected)),
                }
        output.mkdir(parents=True, exist_ok=False)
        for pnu, feature in exports.items():
            write_json(output / f"{pnu}.geojson", feature)
        write_json(output / "report.json", report)
    return 0 if len(exports) == len(parcels) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Local ZIP with one shapefile set, or .shp")
    parser.add_argument("--pnu", help="Inspect one 19-digit PNU instead of the two defaults")
    parser.add_argument("--pnu-field", required=True, help="PNU column verified for this DBF")
    parser.add_argument("--release-date", type=date.fromisoformat,
                        help="Source release date when independently known (YYYY-MM-DD)")
    parser.add_argument("--output", type=Path, required=True, help="New output folder outside Git")
    args = parser.parse_args()
    if args.pnu is not None and (len(args.pnu) != 19 or not args.pnu.isascii() or not args.pnu.isdigit()):
        parser.error("--pnu must be exactly 19 ASCII digits")
    try:
        return inspect(args.source, args.output, args.pnu_field, args.release_date, args.pnu)
    except (OSError, ValueError, ProjError, BadZipFile, shapefile.ShapefileException) as exc:
        parser.exit(2, f"{parser.prog}: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
