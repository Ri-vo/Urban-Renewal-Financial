"""Ingest retained B1 planning lookup packets atomically."""
import argparse
import json
import os
from pathlib import Path
import psycopg
from services.review_ui.evidence_packets import R3_LOCAL_MANIFEST, R3_PLANNING
from services.source_geo.ingest import ROOT
from services.source_geo.ingest_l5a import insert_packet


def ingest(conn, root=ROOT):
    base = Path(root) / 'services/data_adapter/_r3'
    paths = [base/'reports/localhost-20261105/raw_manifest.json',
             base/'data/samples/localhost-zones-20261105-zone.txt',
             base/'data/samples/localhost-zones-20261105-land-use.txt']
    identities = [R3_LOCAL_MANIFEST, R3_PLANNING['zones'][1], R3_PLANNING['land_use'][1]]
    with conn.transaction(), conn.cursor() as cur:
        for identity, path in zip(identities, paths):
            insert_packet(cur, identity, path)
    return {'packets': len(paths)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, default=ROOT)
    args = parser.parse_args()
    dsn = os.environ.get('SOURCE_GEO_POSTGRES_DSN')
    if not dsn:
        raise SystemExit('SOURCE_GEO_POSTGRES_DSN is not configured')
    with psycopg.connect(dsn) as conn:
        if conn.execute('SELECT current_database()').fetchone()[0] != 'source_geo':
            raise ValueError('refusing connection outside source_geo')
        conn.commit()
        print(json.dumps(ingest(conn, args.source_root)))


if __name__ == '__main__':
    main()
