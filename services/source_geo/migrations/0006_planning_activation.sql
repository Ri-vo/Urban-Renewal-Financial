BEGIN;
CREATE TABLE geo.planning_validated_editions (
 snapshot_id text PRIMARY KEY REFERENCES evidence.source_snapshots(snapshot_id),
 validated_at timestamptz NOT NULL DEFAULT now(),
 validation jsonb NOT NULL
);
CREATE TABLE geo.planning_active_edition (
 singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
 snapshot_id text NOT NULL REFERENCES geo.planning_validated_editions(snapshot_id),
 previous_snapshot_id text REFERENCES geo.planning_validated_editions(snapshot_id),
 activated_at timestamptz NOT NULL DEFAULT now()
);
GRANT SELECT ON geo.planning_validated_editions, geo.planning_active_edition TO peak_source_geo_reader;
INSERT INTO evidence.schema_migrations(version) VALUES ('0006_planning_activation');
COMMIT;
