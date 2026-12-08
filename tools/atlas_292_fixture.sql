-- ONLY for a new disposable loopback peak292 database; never apply to production.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA geo;
CREATE SCHEMA evidence;
CREATE TABLE evidence.source_snapshots(snapshot_id text PRIMARY KEY,status text,acquired_at timestamptz,metadata jsonb);
CREATE TABLE evidence.source_records(snapshot_id text,record_key text,status text,payload jsonb);
CREATE TABLE geo.planning_validated_editions(snapshot_id text PRIMARY KEY);
CREATE TABLE geo.planning_active_edition(singleton boolean,snapshot_id text);
CREATE TABLE geo.administrative_boundaries(edition text,level text,geom public.geometry(Geometry,5186));
CREATE TABLE geo.planning_zones(snapshot_id text,source_key text,status text,attributes jsonb,geom public.geometry(Geometry,5186));
CREATE INDEX ON geo.planning_zones USING gist(geom);
INSERT INTO evidence.source_snapshots VALUES('synthetic-292','observed',now(),'{"boundary_edition":"synthetic-admin"}');
INSERT INTO geo.planning_validated_editions VALUES('synthetic-292');
INSERT INTO geo.planning_active_edition VALUES(true,'synthetic-292');
INSERT INTO geo.administrative_boundaries VALUES('synthetic-admin','sido',public.ST_Transform(public.ST_MakeEnvelope(126.7,37.3,127.1,37.7,4326),5186));
INSERT INTO geo.planning_zones
SELECT 'synthetic-292',layer,'vworld_spatial_unverified',jsonb_build_object('layer',layer,'properties',jsonb_build_object('uname','Synthetic planning')),
       public.ST_Transform(public.ST_MakeEnvelope(126.8575,37.5034,126.8582,37.5038,4326),5186)
FROM unnest(ARRAY['LT_C_UQ111','LT_C_UQ123','LT_C_UPISUQ161']) layer;
ANALYZE;
