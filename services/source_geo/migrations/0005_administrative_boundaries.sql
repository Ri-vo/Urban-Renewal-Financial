BEGIN;
CREATE TABLE geo.administrative_editions (
 edition text PRIMARY KEY,
 classification text NOT NULL CHECK (classification IN ('legal','administrative')),
 source_url text NOT NULL, source_name text NOT NULL, reference_date date NOT NULL,
 source_sha256 text NOT NULL CHECK (source_sha256 ~ '^[0-9a-f]{64}$'),
 provenance jsonb NOT NULL, synthetic boolean NOT NULL,
 UNIQUE (classification, edition)
);
CREATE TABLE geo.administrative_boundaries (
 edition text NOT NULL REFERENCES geo.administrative_editions(edition),
 level text NOT NULL CHECK (level IN ('sido','sigungu','emd')),
 code text NOT NULL CHECK (code ~ '^[0-9]{2,10}$'),
 name text NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
 geom public.geometry(Geometry,5186) NOT NULL,
 PRIMARY KEY (edition, level, code),
 CHECK (public.ST_IsValid(geom) AND NOT public.ST_IsEmpty(geom)),
 CHECK (public.GeometryType(geom) IN ('POLYGON','MULTIPOLYGON'))
);
CREATE INDEX administrative_boundaries_geom_gist ON geo.administrative_boundaries USING gist(geom);
INSERT INTO evidence.schema_migrations(version) VALUES ('0005_administrative_boundaries');
COMMIT;
