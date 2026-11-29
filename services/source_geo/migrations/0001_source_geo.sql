BEGIN;
CREATE SCHEMA IF NOT EXISTS evidence;
CREATE SCHEMA IF NOT EXISTS catalog;
CREATE SCHEMA IF NOT EXISTS geo;
CREATE SCHEMA IF NOT EXISTS market;
CREATE TABLE evidence.schema_migrations (version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now());
INSERT INTO evidence.schema_migrations(version) VALUES ('0001_source_geo');
CREATE TABLE evidence.source_snapshots (
 snapshot_id text PRIMARY KEY, source_id text NOT NULL, sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
 reference_date date, acquired_at timestamptz, status text NOT NULL, metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
 UNIQUE(source_id, sha256));
CREATE TABLE evidence.source_records (
 snapshot_id text NOT NULL, record_key text NOT NULL, source_identifier text, status text NOT NULL,
 payload jsonb NOT NULL, PRIMARY KEY(snapshot_id, record_key));
CREATE TABLE evidence.legal_articles (
 snapshot_id text NOT NULL, document_id text NOT NULL, version_id text NOT NULL, article_id text NOT NULL,
 effective_date date, body_xml text NOT NULL, status text NOT NULL, attributes jsonb NOT NULL DEFAULT '{}'::jsonb,
 PRIMARY KEY(snapshot_id, document_id, version_id, article_id));
CREATE TABLE evidence.official_notices (
 snapshot_id text NOT NULL, notice_key text NOT NULL, authority text, notice_id text, publication_date date,
 status text NOT NULL, attributes jsonb NOT NULL, PRIMARY KEY(snapshot_id, notice_key));
CREATE TABLE evidence.contract_disclosures (
 snapshot_id text NOT NULL, record_key text NOT NULL, receipt_no text, issuer text, project_name text,
 publication_date date, status text NOT NULL, attributes jsonb NOT NULL, PRIMARY KEY(snapshot_id, record_key));
CREATE TABLE evidence.building_registry (
 snapshot_id text NOT NULL, operation text NOT NULL, record_id text NOT NULL, pnu text CHECK (pnu IS NULL OR pnu ~ '^[0-9]{19}$'),
 status text NOT NULL, attributes jsonb NOT NULL, PRIMARY KEY(snapshot_id, operation, record_id));
CREATE TABLE catalog.redevelopment_projects (
 snapshot_id text NOT NULL, source_row integer NOT NULL CHECK(source_row > 0), province text, district text,
 project_name text, stage text, project_type text, planned_households integer CHECK(planned_households IS NULL OR planned_households >= 0),
 status text NOT NULL, attributes jsonb NOT NULL, PRIMARY KEY(snapshot_id, source_row));
CREATE INDEX redevelopment_projects_name_idx ON catalog.redevelopment_projects(province,district,project_name);
CREATE TABLE catalog.site_identity_links (
 snapshot_id text NOT NULL, site_key text NOT NULL, source_key text NOT NULL, relation_status text NOT NULL,
 attributes jsonb NOT NULL, PRIMARY KEY(snapshot_id, site_key, source_key));
CREATE TABLE geo.parcel_editions (
 edition text PRIMARY KEY, snapshot_id text NOT NULL, source_sha256 text NOT NULL CHECK(source_sha256 ~ '^[0-9a-f]{64}$'),
 source_srid integer NOT NULL CHECK(source_srid = 5186), attributes jsonb NOT NULL DEFAULT '{}'::jsonb);
CREATE TABLE geo.parcels (
 edition text NOT NULL, pnu text NOT NULL CHECK(pnu ~ '^[0-9]{19}$'), source_shard text NOT NULL, source_row bigint NOT NULL CHECK(source_row >= 0),
 address text, area_m2 double precision CHECK(area_m2 > 0), attributes jsonb NOT NULL, geom public.geometry(Geometry,5186) NOT NULL,
 PRIMARY KEY(edition,pnu), UNIQUE(edition,source_shard,source_row), CHECK(public.ST_IsValid(geom)), CHECK(public.GeometryType(geom) IN ('POLYGON','MULTIPOLYGON')));
CREATE INDEX parcels_geom_gist ON geo.parcels USING gist(geom);
CREATE TABLE geo.building_editions (
 edition text PRIMARY KEY, snapshot_id text NOT NULL, source_sha256 text NOT NULL CHECK(source_sha256 ~ '^[0-9a-f]{64}$'),
 source_srid integer NOT NULL CHECK(source_srid = 5186), attributes jsonb NOT NULL DEFAULT '{}'::jsonb);
CREATE TABLE geo.buildings (
 edition text NOT NULL, source_shard text NOT NULL, source_row bigint NOT NULL CHECK(source_row >= 0), source_id text,
 pnu text CHECK(pnu IS NULL OR pnu ~ '^[0-9]{19}$'), attributes jsonb NOT NULL, geom public.geometry(Geometry,5186) NOT NULL,
 PRIMARY KEY(edition,source_shard,source_row), CHECK(public.ST_IsValid(geom)), CHECK(public.GeometryType(geom) IN ('POLYGON','MULTIPOLYGON')));
CREATE INDEX buildings_geom_gist ON geo.buildings USING gist(geom);
CREATE INDEX buildings_pnu_idx ON geo.buildings(pnu);
CREATE TABLE geo.spatial_references (
 snapshot_id text NOT NULL, reference_key text NOT NULL, source_srid integer, status text NOT NULL,
 attributes jsonb NOT NULL, geom public.geometry(Geometry,5186), PRIMARY KEY(snapshot_id,reference_key),
 CHECK(geom IS NULL OR public.ST_IsValid(geom)));
CREATE INDEX spatial_references_geom_gist ON geo.spatial_references USING gist(geom);
CREATE TABLE geo.site_parcel_memberships (
 snapshot_id text NOT NULL, site_key text NOT NULL, parcel_edition text NOT NULL, pnu text NOT NULL CHECK(pnu ~ '^[0-9]{19}$'),
 reference_relation text, official_membership text, status text NOT NULL, attributes jsonb NOT NULL,
 PRIMARY KEY(snapshot_id,site_key,parcel_edition,pnu));
CREATE TABLE market.sale_announcements (
 snapshot_id text NOT NULL, house_manage_no text NOT NULL, pblanc_no text NOT NULL,
 announcement_date date, status text NOT NULL, attributes jsonb NOT NULL, PRIMARY KEY(snapshot_id,house_manage_no,pblanc_no));
COMMIT;
