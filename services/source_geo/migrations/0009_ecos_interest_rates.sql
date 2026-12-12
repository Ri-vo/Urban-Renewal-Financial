BEGIN;
CREATE SCHEMA IF NOT EXISTS macro;

CREATE TABLE macro.interest_rate_observations (
    indicator_id text NOT NULL,
    observation_date date NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    rate_percent numeric NOT NULL,
    statistics_code text NOT NULL,
    item_code text NOT NULL,
    retrieved_at timestamptz NOT NULL,
    snapshot_id text NOT NULL REFERENCES evidence.source_snapshots(snapshot_id),
    PRIMARY KEY (indicator_id, observation_date, revision),
    CHECK ((indicator_id, statistics_code, item_code) IN (
        ('bok_base_rate', '722Y001', '0101000'),
        ('cd_91_day', '817Y002', '010502000')
    ))
);

GRANT USAGE ON SCHEMA macro TO peak_source_geo_reader;
GRANT SELECT ON macro.interest_rate_observations TO peak_source_geo_reader;

INSERT INTO evidence.schema_migrations(version) VALUES ('0009_ecos_interest_rates');
COMMIT;
