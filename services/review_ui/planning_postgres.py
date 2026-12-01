"""Read one validated planning edition and its coverage in a single transaction."""
import json
from datetime import datetime, timezone

from shapely.geometry import shape

from .atlas_parcels import InventoryUnavailable
from .source_geo_postgres import connection
from .atlas_planning import LAYERS, SOURCE, CATALOG, PLAN_CATALOG, feature_properties

LIMIT = 500
MAP_LIMIT = 2000
MAP_GEOMETRY_BYTES = 3_000_000


def query(layers, *, geometry=None, pnu=None, parcel_edition=None, map_view=False):
    """Bound results and expose incomplete coverage without treating it as absence."""
    limit = MAP_LIMIT if map_view else LIMIT
    with connection() as db:
        # All reads, including the selected edition, see one snapshot even if activation changes.
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        active = db.execute("""SELECT a.snapshot_id,s.acquired_at,s.metadata->>'boundary_edition' FROM geo.planning_active_edition a
            JOIN geo.planning_validated_editions v ON v.snapshot_id=a.snapshot_id
            JOIN evidence.source_snapshots s ON s.snapshot_id=a.snapshot_id WHERE a.singleton""").fetchone()
        if not active:
            raise InventoryUnavailable('planning_edition_unavailable')
        edition, observed, admin_edition = active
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
        covered = db.execute(f"""SELECT COALESCE(public.ST_Covers(public.ST_Union(geom),{scope}),false)
            FROM geo.administrative_boundaries WHERE edition=%s AND level='sido'""",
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
        return results
