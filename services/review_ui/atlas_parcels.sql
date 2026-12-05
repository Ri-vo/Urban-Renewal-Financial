CREATE SCHEMA IF NOT EXISTS atlas;
CREATE TABLE IF NOT EXISTS atlas.edition (
    edition text PRIMARY KEY,
    reference_date date NOT NULL,
    source_sha256 text NOT NULL CHECK (source_sha256 ~ '^[0-9a-f]{64}$'),
    source_name text NOT NULL,
    coverage geometry(Polygon, 4326) NOT NULL,
    CHECK (ST_IsValid(coverage) AND NOT ST_IsEmpty(coverage))
);
ALTER TABLE atlas.edition ADD COLUMN IF NOT EXISTS region text NOT NULL DEFAULT '11';
ALTER TABLE atlas.edition DROP CONSTRAINT IF EXISTS edition_region_check;
ALTER TABLE atlas.edition ADD CONSTRAINT edition_region_check CHECK (region ~ '^[0-9]{2}$');
ALTER TABLE atlas.edition ADD COLUMN IF NOT EXISTS coverage_is_extent boolean NOT NULL DEFAULT false;
ALTER TABLE atlas.edition ADD COLUMN IF NOT EXISTS parcel_count bigint CHECK (parcel_count > 0);
CREATE UNIQUE INDEX IF NOT EXISTS atlas_edition_region_key ON atlas.edition (region, edition);
CREATE TABLE IF NOT EXISTS atlas.parcel (
    edition text NOT NULL REFERENCES atlas.edition(edition),
    pnu text NOT NULL CHECK (pnu ~ '^[0-9]{19}$'),
    address text,
    geom geometry(Geometry, 4326) NOT NULL,
    PRIMARY KEY (edition, pnu),
    CHECK (GeometryType(geom) IN ('POLYGON', 'MULTIPOLYGON')
           AND ST_IsValid(geom) AND NOT ST_IsEmpty(geom))
);
CREATE INDEX IF NOT EXISTS atlas_parcel_geom_gist ON atlas.parcel USING gist (geom);
CREATE INDEX IF NOT EXISTS atlas_parcel_edition_address ON atlas.parcel (edition, address);
CREATE INDEX IF NOT EXISTS atlas_parcel_edition_address_suffix
    ON atlas.parcel (edition, reverse(address) text_pattern_ops);
ALTER TABLE atlas.parcel ADD COLUMN IF NOT EXISTS geometry_repaired boolean NOT NULL DEFAULT false;
CREATE TABLE IF NOT EXISTS atlas.active_edition (
    region text PRIMARY KEY,
    edition text NOT NULL,
    CONSTRAINT atlas_active_region_fk FOREIGN KEY (region, edition) REFERENCES atlas.edition (region, edition)
);
-- Upgrade the pilot's singleton row in place. It is a Seoul edition.
ALTER TABLE atlas.active_edition ADD COLUMN IF NOT EXISTS region text NOT NULL DEFAULT '11';
ALTER TABLE atlas.active_edition DROP COLUMN IF EXISTS singleton;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conrelid = 'atlas.active_edition'::regclass AND contype = 'p'
    ) THEN
        ALTER TABLE atlas.active_edition ADD PRIMARY KEY (region);
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'atlas.active_edition'::regclass AND conname = 'atlas_active_region_fk'
    ) THEN
        ALTER TABLE atlas.active_edition ADD CONSTRAINT atlas_active_region_fk
            FOREIGN KEY (region, edition) REFERENCES atlas.edition (region, edition);
    END IF;
END;
$$;
