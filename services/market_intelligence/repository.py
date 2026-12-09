"""Shared P32 snapshot selection; PostgreSQL never falls back to a file."""
from functools import lru_cache
import hashlib
import json
import os
import re

from .snapshot import SCHEMA_VERSION, read_snapshot
from services.data_adapter.service import digest as object_digest

SOURCE_ID = 'p32:reviewed-snapshot'


@lru_cache(maxsize=2)
def _database_snapshot(dsn, digest):
    # The DSN is part of the cache key, so databases cannot share cached editions.
    from services.review_ui.source_geo_postgres import connection
    from services.review_ui.atlas_parcels import InventoryUnavailable
    with connection() as db:
        row = db.execute('''SELECT s.source_id,s.sha256,s.status,r.source_identifier,r.status,r.payload
            FROM evidence.source_snapshots s JOIN evidence.source_records r USING(snapshot_id)
            WHERE s.snapshot_id=%s AND r.record_key='document' ''',
            (f'{SOURCE_ID}:{digest}',)).fetchone()
    if not row or row[:5] != (SOURCE_ID, digest, 'observed', SOURCE_ID, 'observed'):
        raise InventoryUnavailable('source_geo_evidence_missing')
    payload = row[5]
    if not isinstance(payload, dict) or not isinstance(payload.get('text'), str):
        raise InventoryUnavailable('source_geo_evidence_mismatch')
    raw = payload['text'].encode('utf8')
    if hashlib.sha256(raw).hexdigest() != digest:
        raise InventoryUnavailable('source_geo_evidence_mismatch')
    try:
        doc = json.loads(raw, parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
    except (ValueError, RecursionError):
        raise InventoryUnavailable('source_geo_evidence_mismatch') from None
    if (not isinstance(doc, dict) or doc.get('schema_version') != SCHEMA_VERSION
            or not isinstance(doc.get('sites'), dict) or not doc['sites']):
        raise InventoryUnavailable('source_geo_evidence_mismatch')
    for entry in doc['sites'].values():
        if not isinstance(entry, dict):
            raise InventoryUnavailable('source_geo_evidence_mismatch')
        version = entry.get('_evidence_version')
        if version is not None and version != object_digest({k: v for k, v in entry.items()
                                                               if k not in ('_evidence_version', '_approved_adoption')}):
            raise InventoryUnavailable('source_geo_evidence_mismatch')
    return doc['sites']


def get_snapshot():
    """Load the explicitly configured edition, returning None on unavailable evidence.

    A previously verified edition remains usable from the bounded in-process cache
    during an outage. Changing DSN or edition requires a fresh successful read.
    """
    from services.review_ui.source_geo_postgres import database_mode
    from services.review_ui.atlas_parcels import InventoryUnavailable
    try:
        if not database_mode():
            path = os.environ.get('P32_MARKET_SNAPSHOT')
            return (read_snapshot(path) if path else None), None
        digest = os.environ.get('URF_P32_SNAPSHOT_SHA256', '')
        dsn = os.environ.get('URF_SOURCE_GEO_POSTGRES_DSN')
        if not dsn or not re.fullmatch(r'[0-9a-f]{64}', digest):
            return None, None
        return _database_snapshot(dsn, digest), digest
    except (InventoryUnavailable, UnicodeError, ValueError, TypeError, RecursionError):
        return None, None


def get_sites():
    return get_snapshot()[0]


def database_selection():
    """Return the configured DB selection without connecting or exposing it."""
    if os.environ.get('URF_SOURCE_GEO_MODE', 'postgres') != 'postgres':
        return None
    return (os.environ.get('URF_SOURCE_GEO_POSTGRES_DSN'),
            os.environ.get('URF_P32_SNAPSHOT_SHA256'))
