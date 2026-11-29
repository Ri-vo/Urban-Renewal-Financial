"""Ingest the pinned R8 membership evidence atomically; no provider requests."""
import argparse
import json
import os
from pathlib import Path
import psycopg

from services.review_ui.r8_membership import REPORTS, PROJECTION_SHA, _recorded_repository
from services.source_geo.ingest_l5a import insert_packet
from services.source_geo.ingest import ROOT


def ingest(conn, root=ROOT):
    root = Path(root)
    r8 = root / 'experiments/r8-api-transfer'
    projection = root / 'services/review_ui/data/r8c_membership_provenance.json'
    # Validate lineage and all domain evidence before opening a write transaction.
    repository = _recorded_repository(r8, projection)
    packets = [(('r8:membership:' + name, digest), r8 / name) for name, digest in REPORTS.items()]
    packets.append((('r8:membership:projection', PROJECTION_SHA), projection))
    with conn.transaction(), conn.cursor() as cur:
        for identity, path in packets:
            insert_packet(cur, identity, path)
    return {'packets': len(packets), 'evidence_records': len(repository.evidence())}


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
