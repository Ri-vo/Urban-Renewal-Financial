-- Run with psql in autocommit mode. Concurrent creation cannot run in BEGIN.
-- Supports both exact and suffix address lookup without scanning all parcels.
CREATE INDEX CONCURRENTLY IF NOT EXISTS parcels_edition_reverse_address_idx
    ON geo.parcels (edition, reverse(address) text_pattern_ops);
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
                   JOIN pg_namespace n ON n.oid=c.relnamespace
                   WHERE n.nspname='geo' AND c.relname='parcels_edition_reverse_address_idx'
                         AND i.indisvalid AND i.indisready) THEN
        RAISE EXCEPTION 'parcel address index is missing or invalid';
    END IF;
END $$;
ANALYZE geo.parcels;
INSERT INTO evidence.schema_migrations(version) VALUES ('0004_parcel_address_index')
    ON CONFLICT DO NOTHING;
