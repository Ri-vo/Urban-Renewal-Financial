"""Read one validated planning edition and its coverage in a single transaction."""
import json

from shapely.geometry import shape

from services.source_geo.edition_refs import Active, EditionError, resolve_planning_edition

from .atlas_parcels import InventoryUnavailable
from .source_geo_postgres import connection
from .atlas_planning import LAYERS, SOURCE, CATALOG, PLAN_CATALOG, feature_properties

LIMIT = 500
MAP_LIMIT = 2000
MAP_GEOMETRY_BYTES = 3_000_000


def map_geometry_rows(db, scope, native, edition, layer, zoom, limit):
    # EPSG:5186 is metric. Larger tolerances suppress subpixel detail, and grouping
    # retains zoning from all intersecting rows before applying the response limits.
    grid = 200 if zoom < 11 else 65 if zoom < 13 else 8 if zoom < 15 else 1 if zoom < 17 else 0
    if layer == 'LT_C_UQ111' and zoom < 13:
        grid = 500 if zoom < 11 else 100
    group_zoning = layer == 'LT_C_UQ111' and zoom < 15
    clipped = ("CASE WHEN z.geom @ q.geom THEN z.geom "
               "ELSE public.ST_Intersection(z.geom,q.geom) END")
    display = f"public.ST_CollectionExtract({clipped},3)"
    if grid:
        display = f"public.ST_Simplify({display},{grid})"
    valid_geometry = ("CASE WHEN public.ST_IsValid(geom) THEN geom "
                      "ELSE public.ST_Buffer(geom,0) END") if grid else 'geom'
    digits = 5 if zoom < 13 else 7
    grouping = """
        SELECT md5(jsonb_build_array(status,label,code)::text) AS source_key,
               status,label,code,public.ST_ForceCollection(public.ST_Collect(geom)) AS geom
        FROM display WHERE NOT public.ST_IsEmpty(geom) GROUP BY status,label,code
    """ if group_zoning else """
        SELECT source_key,status,label,code,geom FROM display WHERE NOT public.ST_IsEmpty(geom)
    """
    return db.execute(f"""WITH q AS MATERIALIZED (SELECT {scope} AS geom), simplified AS MATERIALIZED (
        SELECT z.source_key,z.status,
               COALESCE(NULLIF(z.attributes->'properties'->>'dgm_nm',''),
                        NULLIF(z.attributes->'properties'->>'uname',''),%s) AS label,
               z.attributes->'properties'->>'atrb_se' AS code, {display} AS geom
        FROM geo.planning_zones z CROSS JOIN q
        WHERE z.snapshot_id=%s AND z.attributes->>'layer'=%s
          AND z.status IN ('vworld_spatial_unverified','vworld_spatial_repaired_reference')
          AND z.geom && q.geom AND (z.geom @ q.geom OR public.ST_Intersects(z.geom,q.geom))
    ), display AS MATERIALIZED (
        SELECT source_key,status,label,code,
               public.ST_ReducePrecision(public.ST_Transform({valid_geometry},4326),{10 ** -digits}) AS geom
        FROM simplified WHERE NOT public.ST_IsEmpty(geom)
    ), drawable AS ({grouping})
    SELECT source_key,status,jsonb_build_object('properties',jsonb_build_object('uname',label,'atrb_se',code)),
           public.ST_AsGeoJSON(geom,{digits}),NULL
    FROM drawable ORDER BY source_key LIMIT %s""",
        (native, 4326, LAYERS[layer], edition, layer, limit + 1)).fetchall()


def query(layers, *, geometry=None, pnu=None, parcel_edition=None, map_view=False, zoom=None):
    """Bound results and expose incomplete coverage without treating it as absence."""
    limit = MAP_LIMIT if map_view else LIMIT
    with connection() as db:
        # All reads, including the selected edition, see one snapshot even if activation changes.
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        if map_view:
            db.execute("SET LOCAL statement_timeout = '5s'")
        try:
            active = resolve_planning_edition(db, selection=Active())
        except EditionError:
            raise InventoryUnavailable('planning_edition_unavailable') from None
        edition, observed, admin_edition = active.edition_id, active.acquired_at, active.boundary_edition
        if pnu is not None:
            parcel = db.execute('SELECT public.ST_AsGeoJSON(geom) FROM geo.parcels WHERE edition=%s AND pnu=%s',
                                (parcel_edition, pnu)).fetchone()
            if not parcel:
                raise InventoryUnavailable('parcel_selection_stale')
            native = parcel[0]
            native_srid = 5186
        else:
            native = json.dumps(geometry)
            native_srid = 4326
        scope = "public.ST_Transform(public.ST_SetSRID(public.ST_GeomFromGeoJSON(%s),%s),5186)"
        # Coverage requires the whole query to be within the source's administrative footprint.
        covered = db.execute(f"""WITH q AS (SELECT {scope} AS geom)
            SELECT COALESCE(public.ST_Covers((SELECT public.ST_Union(b.geom)
                FROM geo.administrative_boundaries b WHERE b.edition=%s AND b.level='sido'
                  AND b.geom && q.geom AND public.ST_Intersects(b.geom,q.geom)),q.geom),false)
            FROM q""",
            (native, native_srid, admin_edition)).fetchone()[0]
        results = []
        for layer in layers:
            partial = db.execute(f"""WITH q AS (SELECT {scope} AS geom)
              SELECT EXISTS(SELECT 1 FROM evidence.source_records p
                JOIN evidence.source_records r ON r.snapshot_id=p.snapshot_id
                  AND r.record_key='resolution:'||p.record_key AND r.status='planning_partition_resolution'
                CROSS JOIN q
                WHERE p.snapshot_id=%s AND p.status='planning_partition' AND p.payload->>'layer'=%s
                  AND r.payload->>'resolution' NOT IN ('complete_original','complete_original_empty','complete_with_derived_geometry')
                  AND public.ST_Intersects(public.ST_Transform(q.geom,4326), public.ST_MakeEnvelope(
                    (p.payload->'bounds'->>0)::float8,(p.payload->'bounds'->>1)::float8,
                    (p.payload->'bounds'->>2)::float8,(p.payload->'bounds'->>3)::float8,4326)))""",
                (native, native_srid, edition, layer)).fetchone()[0]
            if map_view and zoom is not None:
                rows = map_geometry_rows(db, scope, native, edition, layer, zoom, limit)
            else:
                rows = db.execute(f"""WITH q AS (SELECT {scope} AS geom)
              SELECT z.source_key,z.status,z.attributes,public.ST_AsGeoJSON(public.ST_Transform(z.geom,4326)),
                CASE WHEN public.ST_Covers(z.geom,q.geom) THEN 'contained'
                     WHEN public.ST_Touches(z.geom,q.geom) THEN 'touching' ELSE 'overlap' END
              FROM geo.planning_zones z CROSS JOIN q
              WHERE z.snapshot_id=%s AND z.attributes->>'layer'=%s
                AND z.status IN ('vworld_spatial_unverified','vworld_spatial_repaired_reference')
                AND z.geom && q.geom AND public.ST_Intersects(z.geom,q.geom)
              ORDER BY z.source_key LIMIT %s""", (native, native_srid, edition, layer, limit + 1)).fetchall()
            truncated = len(rows) > limit
            features = []
            geometry_bytes = 0
            for identifier, status, attrs, geojson, relation in rows[:limit]:
                raw = attrs.get('properties', {})
                if map_view:
                    geometry_bytes += len(geojson)
                    if geometry_bytes > MAP_GEOMETRY_BYTES:
                        truncated = True
                        break
                    props = {'label': raw.get('dgm_nm') or raw.get('uname') or LAYERS[layer],
                             'code': raw.get('atrb_se')}
                else:
                    props = None
                geom = json.loads(geojson)
                if props is None:
                    props = feature_properties(layer, raw, shape(geom))
                props.update(provider_id=identifier, dataset_edition=edition,
                             geometry_quality='repaired_reference' if status == 'vworld_spatial_repaired_reference' else 'original_valid',
                             relation=relation, source_metadata=attrs)
                if map_view:
                    props.pop('source_metadata')
                    props.pop('relation')
                features.append({'type': 'Feature', 'geometry': geom, 'properties': props})
            reasons = ([] if covered else ['outside_dataset_footprint']) + (['unresolved_geometry'] if partial else []) + (['feature_limit'] if truncated else [])
            results.append({'type': 'FeatureCollection', 'features': features,
                'state': 'partial' if reasons else 'ok' if features else 'no_result',
                'coverage': 'partial' if reasons else 'full', 'partial_reasons': reasons,
                'truncated': truncated, 'omitted_features': 0, 'layer': layer, 'label': LAYERS[layer],
                'source': SOURCE, 'source_url': PLAN_CATALOG if layer == 'LT_C_UPISUQ161' else CATALOG,
                'observed_at': observed.isoformat() if observed else None, 'reference_date': None,
                'dataset_edition': edition, 'legal_status': 'reference_only_needs_expert'})
            if map_view and zoom is not None:
                results[-1]['visualization_only'] = True
        return results
