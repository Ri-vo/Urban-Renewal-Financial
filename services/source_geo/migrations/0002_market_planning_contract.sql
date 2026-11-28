BEGIN;
CREATE TABLE geo.planning_zones (
 snapshot_id text NOT NULL, source_key text NOT NULL, zone_code text, zone_name text,
 status text NOT NULL, attributes jsonb NOT NULL, geom public.geometry(Geometry,5186),
 PRIMARY KEY(snapshot_id,source_key), CHECK(geom IS NULL OR public.ST_IsValid(geom)));
CREATE INDEX planning_zones_geom_gist ON geo.planning_zones USING gist(geom);
CREATE TABLE market.apartment_complexes (
 snapshot_id text NOT NULL, provider text NOT NULL, complex_id text NOT NULL, complex_name text,
 pnu text CHECK(pnu IS NULL OR pnu ~ '^[0-9]{19}$'), status text NOT NULL, attributes jsonb NOT NULL,
 PRIMARY KEY(snapshot_id,provider,complex_id));
CREATE INDEX apartment_complexes_pnu_idx ON market.apartment_complexes(pnu);
CREATE TABLE market.apartment_transactions (
 snapshot_id text NOT NULL, page_key text NOT NULL, row_ordinal integer NOT NULL CHECK(row_ordinal > 0),
 apt_seq text, contract_date date, exclusive_area_m2 numeric CHECK(exclusive_area_m2 IS NULL OR exclusive_area_m2 > 0),
 price_krw numeric CHECK(price_krw IS NULL OR price_krw >= 0), cancelled boolean,
 status text NOT NULL, attributes jsonb NOT NULL, PRIMARY KEY(snapshot_id,page_key,row_ordinal));
CREATE INDEX apartment_transactions_apt_date_idx ON market.apartment_transactions(apt_seq,contract_date);
CREATE TABLE market.housing_models (
 snapshot_id text NOT NULL, house_manage_no text NOT NULL, pblanc_no text NOT NULL, model_no text NOT NULL,
 exclusive_area_m2 numeric CHECK(exclusive_area_m2 IS NULL OR exclusive_area_m2 > 0), status text NOT NULL,
 attributes jsonb NOT NULL, PRIMARY KEY(snapshot_id,house_manage_no,pblanc_no,model_no));
CREATE TABLE market.subscription_competition (
 snapshot_id text NOT NULL, house_manage_no text NOT NULL, pblanc_no text NOT NULL, record_key text NOT NULL,
 model_no text, supply_kind text NOT NULL, rank_code text, residence_code text, status text NOT NULL,
 attributes jsonb NOT NULL, PRIMARY KEY(snapshot_id,house_manage_no,pblanc_no,record_key));
CREATE TABLE market.occupancy_records (
 snapshot_id text NOT NULL, source_row integer NOT NULL CHECK(source_row > 0), complex_name text,
 planned_month date, status text NOT NULL, attributes jsonb NOT NULL, PRIMARY KEY(snapshot_id,source_row));
INSERT INTO evidence.schema_migrations(version) VALUES ('0002_market_planning_contract');
COMMIT;
