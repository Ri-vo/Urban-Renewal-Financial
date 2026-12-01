-- Run read-only against source_geo. Region intersection counts may overlap.
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT payload->>'layer' AS layer, payload->>'region' AS region,
       payload->>'state' AS state, count(*)
FROM evidence.source_records
WHERE snapshot_id LIKE 'vworld:planning:20261201:%' AND status='planning_partition'
GROUP BY 1,2,3 ORDER BY 1,2,3;

SELECT attributes->>'layer' AS layer, count(*) AS features,
       count(*) FILTER (WHERE NOT public.ST_IsValid(geom)) AS invalid,
       array_agg(DISTINCT public.ST_SRID(geom)) AS srids
FROM geo.planning_zones WHERE status='vworld_spatial_unverified'
GROUP BY 1 ORDER BY 1;

SELECT a.code AS sgis_sido_code, z.attributes->>'layer' AS layer, count(*) AS intersecting_features
FROM geo.administrative_boundaries a JOIN geo.planning_zones z
  ON z.geom && a.geom AND public.ST_Intersects(z.geom,a.geom)
WHERE a.edition='sgis-2025q2-11-31' AND a.level='sido' AND z.status='vworld_spatial_unverified'
GROUP BY 1,2 ORDER BY 1,2;

SELECT sum((payload->>'requests')::integer) AS completed_partition_requests,
       sum((payload->>'returned')::integer) AS returned_features,
       sum((payload->>'inserted')::integer) AS inserted,
       sum((payload->>'duplicates')::integer) AS duplicates,
       sum(jsonb_array_length(COALESCE(payload->'invalid_ids','[]'::jsonb))) AS invalid_occurrences,
       sum(jsonb_array_length(COALESCE(payload->'conflict_ids','[]'::jsonb))) AS conflicts
FROM evidence.source_records
WHERE snapshot_id LIKE 'vworld:planning:20261201:%' AND status='planning_partition';

WITH points(name,lon,lat) AS (VALUES ('Gocheok',126.8604,37.5084),
 ('Seoul city hall',126.9780,37.5665),('Suwon city hall',127.0286,37.2636))
SELECT p.name,coalesce(z.attributes->>'layer','no_match') AS layer,count(z.source_key)
FROM points p LEFT JOIN geo.planning_zones z ON z.status='vworld_spatial_unverified'
 AND public.ST_Intersects(z.geom,public.ST_Transform(public.ST_SetSRID(public.ST_MakePoint(p.lon,p.lat),4326),5186))
GROUP BY 1,2 ORDER BY 1,2;
COMMIT;
