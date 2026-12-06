BEGIN;
-- Extend the existing Planning registry in place. Its existing validated
-- snapshots and active/previous selection are the 'planning' scope.
ALTER TABLE geo.planning_validated_editions
    ADD COLUMN scope text NOT NULL DEFAULT 'planning',
    ADD UNIQUE (scope, snapshot_id);
ALTER TABLE geo.planning_active_edition
    ADD COLUMN scope text NOT NULL DEFAULT 'planning',
    DROP CONSTRAINT planning_active_edition_pkey,
    -- Keep main's Planning-only WHERE singleton and ON CONFLICT (singleton)
    -- working during a staged upgrade. Other scopes carry a NULL marker.
    ALTER COLUMN singleton DROP NOT NULL,
    ADD UNIQUE (singleton),
    ADD CHECK (singleton IS NOT DISTINCT FROM CASE WHEN scope = 'planning' THEN true END),
    ADD PRIMARY KEY (scope),
    ADD FOREIGN KEY (scope, snapshot_id) REFERENCES geo.planning_validated_editions(scope, snapshot_id),
    ADD FOREIGN KEY (scope, previous_snapshot_id) REFERENCES geo.planning_validated_editions(scope, snapshot_id);
CREATE TABLE evidence.identification_revision (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    revision bigint NOT NULL DEFAULT 0,
    writer_xid bigint
);
INSERT INTO evidence.identification_revision DEFAULT VALUES;
GRANT SELECT ON evidence.identification_revision TO peak_source_geo_reader;
CREATE FUNCTION evidence.bump_identification_revision() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
    UPDATE evidence.identification_revision SET revision=revision+1, writer_xid=txid_current()
    WHERE singleton AND writer_xid IS DISTINCT FROM txid_current();
    RETURN NULL;
END;
$$;
REVOKE ALL ON FUNCTION evidence.bump_identification_revision() FROM PUBLIC;
CREATE TRIGGER identification_pf_observations AFTER INSERT OR UPDATE OR DELETE ON pf.observations
    FOR EACH STATEMENT EXECUTE FUNCTION evidence.bump_identification_revision();
CREATE TRIGGER identification_pf_links AFTER INSERT OR UPDATE OR DELETE ON pf.site_links
    FOR EACH STATEMENT EXECUTE FUNCTION evidence.bump_identification_revision();
CREATE TRIGGER identification_contracts AFTER INSERT OR UPDATE OR DELETE ON evidence.contract_disclosures
    FOR EACH STATEMENT EXECUTE FUNCTION evidence.bump_identification_revision();
CREATE TRIGGER identification_site_links AFTER INSERT OR UPDATE OR DELETE ON catalog.site_identity_links
    FOR EACH STATEMENT EXECUTE FUNCTION evidence.bump_identification_revision();
CREATE TRIGGER identification_references AFTER INSERT OR UPDATE OR DELETE ON geo.spatial_references
    FOR EACH STATEMENT EXECUTE FUNCTION evidence.bump_identification_revision();
CREATE TRIGGER identification_memberships AFTER INSERT OR UPDATE OR DELETE ON geo.site_parcel_memberships
    FOR EACH STATEMENT EXECUTE FUNCTION evidence.bump_identification_revision();
CREATE TRIGGER identification_source_status AFTER UPDATE OF status ON evidence.source_snapshots
    FOR EACH ROW WHEN (OLD.status IS DISTINCT FROM NEW.status AND
        split_part(NEW.source_id, ':', 1) IN ('pf','kind','opendart','redevelopment','r8-d'))
    EXECUTE FUNCTION evidence.bump_identification_revision();
INSERT INTO evidence.schema_migrations(version) VALUES ('0008_dataset_activation');
COMMIT;
