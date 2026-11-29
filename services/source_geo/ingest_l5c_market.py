"""Register one explicitly hash-identified P32 document, without publishing it.

Registration does not select an edition or attest to its financial approval.
Run with a separately authorized Source & Geo writer; no acquisition is performed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

from services.market_intelligence.snapshot import SCHEMA_VERSION

SOURCE_ID = 'p32:reviewed-snapshot'


def validate_document(path, expected_sha256):
    """Return the exact UTF-8 document after checking its caller-supplied digest."""
    raw = Path(path).read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != expected_sha256:
        raise ValueError('P32 snapshot hash mismatch')
    text = raw.decode('utf8')
    document = json.loads(text, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('invalid JSON constant')))
    if (not isinstance(document, dict) or document.get('schema_version') != SCHEMA_VERSION
            or not isinstance(document.get('sites'), dict) or not document['sites']):
        raise ValueError('invalid P32 snapshot')
    return text


def ingest(conn, path, expected_sha256):
    """Register a packet atomically and reject existing conflicting content."""
    # insert_packet independently rechecks the file hash and verifies the stored row.
    # Only use this function with reviewed real evidence, never synthetic approvals.
    from services.source_geo.ingest_l5a import insert_packet

    validate_document(path, expected_sha256)
    with conn.transaction():
        with conn.cursor() as cur:
            insert_packet(cur, (SOURCE_ID, expected_sha256), Path(path))
    return {'snapshot_id': f'{SOURCE_ID}:{expected_sha256}', 'sha256': expected_sha256}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('--sha256', required=True, help='independently checked lowercase SHA-256')
    args = parser.parse_args()
    if len(args.sha256) != 64 or any(c not in '0123456789abcdef' for c in args.sha256):
        parser.error('--sha256 must be 64 lowercase hexadecimal characters')
    validate_document(args.snapshot, args.sha256)
    dsn = os.environ.get('SOURCE_GEO_POSTGRES_DSN')
    if not dsn:
        raise SystemExit('SOURCE_GEO_POSTGRES_DSN is not configured')
    import psycopg
    with psycopg.connect(dsn) as conn:
        if conn.execute('SELECT current_database()').fetchone()[0] != 'source_geo':
            raise ValueError('refusing connection outside source_geo')
        conn.commit()
        print(json.dumps(ingest(conn, args.snapshot, args.sha256)))


if __name__ == '__main__':
    main()
