BEGIN;
ALTER TABLE market.apartment_transactions ADD COLUMN district_code text;
ALTER TABLE market.apartment_transactions ADD COLUMN build_year integer;
ALTER TABLE market.apartment_transactions ADD COLUMN correction_state text NOT NULL DEFAULT 'unknown' CHECK (correction_state IN ('unknown','observed_corrected'));
CREATE INDEX apartment_transactions_district_date_idx ON market.apartment_transactions(district_code,contract_date);
CREATE TABLE market.regional_unsold (
 snapshot_id text NOT NULL, source_key text NOT NULL, province text, district text, reference_month date,
 unsold_units integer CHECK(unsold_units IS NULL OR unsold_units>=0), status text NOT NULL, attributes jsonb NOT NULL,
 PRIMARY KEY(snapshot_id,source_key));
INSERT INTO evidence.schema_migrations(version) VALUES ('0003_market_ingestion');
COMMIT;
