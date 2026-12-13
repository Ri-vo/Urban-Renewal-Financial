"""Atomically ingest pinned B1 legal and notification review documents."""
import argparse
import json
import os
from pathlib import Path
import psycopg
from services.review_ui.legal_packets import HASHES
from services.source_geo.ingest import ROOT
from services.source_geo.ingest_l5a import insert_packet


def ingest(conn, root=ROOT, *, include_p0=False, p0_only=False):
    legacy = {} if p0_only else HASHES
    p0 = {}
    if include_p0 or p0_only:
        from services.review_ui.legal_retrieval import APPROVED_FULL_PACKETS
        p0 = APPROVED_FULL_PACKETS
    with conn.transaction(), conn.cursor() as cur:
        for name, digest in legacy.items():
            insert_packet(cur, ('b1:legal:' + name, digest), Path(root) / name)
        for (law, version, _effective), (name, digest) in sorted(p0.items()):
            insert_packet(cur, ('law:p0:' + law + ':' + version, digest), Path(root) / name)
    return {'packets': len(legacy) + len(p0)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, default=ROOT)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--include-p0', action='store_true', help='Include approved #426 packets with the legacy packets')
    mode.add_argument('--p0-only', action='store_true', help='Ingest only approved #426 packets from the source root')
    args = parser.parse_args()
    dsn = os.environ.get('SOURCE_GEO_POSTGRES_DSN')
    if not dsn:
        raise SystemExit('SOURCE_GEO_POSTGRES_DSN is not configured')
    with psycopg.connect(dsn) as conn:
        if conn.execute('SELECT current_database()').fetchone()[0] != 'source_geo':
            raise ValueError('refusing connection outside source_geo')
        conn.commit()
        print(json.dumps(ingest(conn, args.source_root, include_p0=args.include_p0, p0_only=args.p0_only)))


if __name__ == '__main__':
    main()
