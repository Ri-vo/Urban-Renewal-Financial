"""Read-only, bounded administrative context from an explicitly configured edition."""
import json
import os

from .atlas_parcels import InventoryUnavailable, parse_viewport
from .source_geo_postgres import connection, database_mode, native_bounds

MAX_FEATURES = 100
MAX_BYTES = 250_000


def level_for_zoom(zoom):
    return ('sido', 1000) if zoom < 11 else ('sigungu', 150) if zoom < 13 else ('emd', 15)


def query(query_string):
    bounds, zoom = parse_viewport(query_string)
    level, tolerance = level_for_zoom(zoom)
    result = {'type': 'FeatureCollection', 'features': [], 'state': 'unavailable',
              'coverage': 'unknown', 'level': level, 'source': None}
    edition = os.environ.get('ATLAS_ADMIN_BOUNDARY_EDITION')
    if not edition:
        return result
    try:
        if not database_mode():
            return result
        if bounds[2] < 124 or bounds[0] > 132 or bounds[3] < 32 or bounds[1] > 40:
            return {**result, 'state': 'outside'}
        x1, y1, x2, y2 = native_bounds(bounds)
        with connection() as db:
            meta = db.execute("""SELECT classification,source_name,source_url,reference_date,synthetic,provenance->>'license'
                FROM geo.administrative_editions WHERE edition=%s""", (edition,)).fetchone()
            if not meta:
                return result
            classification, name, url, date, synthetic, license_name = meta
            source = {'edition': edition, 'classification': classification, 'name': name,
                      'url': url, 'reference_date': date.isoformat(), 'synthetic': synthetic, 'license': license_name}
            result['source'] = source
            rows = db.execute("""WITH settings AS (
                    SELECT %s AS tolerance, %s AS edition, %s AS level,
                        public.ST_MakeEnvelope(%s,%s,%s,%s,5186) AS viewport
                )
                SELECT code,name,
                CASE WHEN octet_length(display.geojson) > %s THEN
                    public.ST_AsGeoJSON(public.ST_Transform(public.ST_CollectionExtract(public.ST_MakeValid(
                        public.ST_ClipByBox2D(display.geom,
                            public.ST_Expand(settings.viewport,2*settings.tolerance)::public.box2d)),3),4326),7)
                    ELSE display.geojson END,
                public.ST_AsGeoJSON(public.ST_Transform(public.ST_PointOnSurface(label_part.geom),4326))
                FROM geo.administrative_boundaries AS boundary CROSS JOIN settings
                CROSS JOIN LATERAL (
                    SELECT public.ST_SimplifyPreserveTopology(boundary.geom,settings.tolerance) AS geom
                ) AS simplified
                CROSS JOIN LATERAL (
                    SELECT simplified.geom,public.ST_AsGeoJSON(public.ST_Transform(simplified.geom,4326),7) AS geojson
                ) AS display
                CROSS JOIN LATERAL (
                    SELECT part.geom FROM public.ST_Dump(boundary.geom) AS part
                    ORDER BY public.ST_Area(part.geom) DESC, part.path LIMIT 1
                ) AS label_part
                WHERE boundary.edition=settings.edition AND boundary.level=settings.level
                AND boundary.geom && settings.viewport AND public.ST_Intersects(boundary.geom,settings.viewport)
                ORDER BY code LIMIT %s""", (tolerance, edition, level, x1, y1, x2, y2,
                                            MAX_BYTES // 2, MAX_FEATURES + 1)).fetchall()
        partial = len(rows) > MAX_FEATURES
        for code, name, geometry, label in rows[:MAX_FEATURES]:
            feature = {'type': 'Feature', 'geometry': json.loads(geometry),
                       'properties': {'code': code, 'label': name, 'label_position': json.loads(label)['coordinates']}}
            if len(json.dumps({**result, 'features': [*result['features'], feature]}, ensure_ascii=False).encode('utf8')) > MAX_BYTES - 100:
                partial = True
                continue
            result['features'].append(feature)
        result['state'] = 'partial' if partial else 'ok' if result['features'] else 'empty'
        return result
    except (InventoryUnavailable, ValueError, TypeError, KeyError):
        return {**result, 'state': 'query_failed', 'features': []}
