BEGIN;
CREATE SCHEMA pf;
CREATE TABLE pf.disclosures (
 receipt_no text PRIMARY KEY CHECK (receipt_no ~ '^(KIND:)?[0-9]{14}$'),
 source_url text NOT NULL
);
CREATE TABLE pf.facilities (facility_id text PRIMARY KEY, identity jsonb NOT NULL);
CREATE TABLE pf.observations (
 observation_id text PRIMARY KEY,
 receipt_no text NOT NULL REFERENCES pf.disclosures,
 facility_id text REFERENCES pf.facilities,
 snapshot_id text NOT NULL REFERENCES evidence.source_snapshots,
 field text NOT NULL,
 as_of_date date,
 payload jsonb NOT NULL
);
CREATE INDEX pf_observation_receipt ON pf.observations(receipt_no);
CREATE INDEX pf_observation_facility ON pf.observations(facility_id, as_of_date, field);
CREATE TABLE pf.site_links (
 link_id text PRIMARY KEY,
 observation_id text NOT NULL REFERENCES pf.observations,
 site_id text,
 status text NOT NULL CHECK (status IN ('verified','candidate','ambiguous','unmatched','rejected')),
 evidence jsonb NOT NULL,
 CHECK (status <> 'verified' OR site_id IS NOT NULL)
);
CREATE INDEX pf_site_lookup ON pf.site_links(site_id, status, observation_id);
CREATE TABLE pf.events (
 event_id text PRIMARY KEY,
 observation_id text NOT NULL UNIQUE REFERENCES pf.observations,
 event_date date,
 classification text NOT NULL CHECK (classification IN ('observed','derived','planned','explicitly_confirmed'))
);
CREATE TABLE pf.relationships (
 relationship_id text PRIMARY KEY,
 from_facility text NOT NULL REFERENCES pf.facilities,
 to_facility text REFERENCES pf.facilities,
 kind text NOT NULL,
 evidence jsonb NOT NULL
);
GRANT USAGE ON SCHEMA pf TO peak_source_geo_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA pf TO peak_source_geo_reader;
INSERT INTO evidence.schema_migrations(version) VALUES ('0007_pf_evidence');
COMMIT;
