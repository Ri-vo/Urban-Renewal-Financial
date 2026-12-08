"""Serve edition-scoped Package E results without matching per project request."""
import os
import json
import logging
from collections import OrderedDict
from hashlib import sha256
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from time import monotonic

from services.source_geo.batch_identification import for_catalog, load_and_identify, read_snapshot
from services.source_geo.site_identity import CatalogScope

_lock = Lock()
_cache = OrderedDict()
_TTL = 900
_CACHE_LIMIT = 8
LOGGER = logging.getLogger(__name__)


def _revision(db):
    if not db.execute("SELECT to_regclass('evidence.identification_revision')").fetchone()[0]:
        return None
    return db.execute('SELECT revision FROM evidence.identification_revision WHERE singleton').fetchone()[0]


def _database_dependency(db):
    revision = _revision(db)
    if revision is None:
        return None, ()
    rows = db.execute("""SELECT a.scope,a.snapshot_id,s.status
        FROM geo.planning_active_edition a
        JOIN evidence.source_snapshots s USING(snapshot_id)
        WHERE a.scope='catalog' OR a.scope LIKE 'parcel:%%'
        ORDER BY a.scope""").fetchall()
    return revision, tuple(rows)


def _dependency(path):
    if path:
        try:
            state = Path(path).stat()
            return state.st_mtime_ns, state.st_size
        except OSError:
            return None
    if os.environ.get('URF_SOURCE_GEO_MODE', 'postgres') == 'postgres' and os.environ.get('URF_SOURCE_GEO_POSTGRES_DSN'):
        from .source_geo_postgres import connection
        from .atlas_parcels import InventoryUnavailable
        try:
            with connection() as db:
                return _database_dependency(db)
        except InventoryUnavailable:
            return 'unavailable'
    return None


def _load(edition):
    from .source_geo_postgres import connection, database_mode
    path = os.environ.get('URF_IDENTIFICATION_SNAPSHOT_FILE')
    if path:
        result = read_snapshot(Path(path))
    elif database_mode():
        from .atlas_catalog import legacy_edition
        with connection() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            historical = edition == legacy_edition()[0]
            result = load_and_identify(db, scope=CatalogScope((edition,)), include_r6=historical,
                                       include_r8=historical, include_locations=True)
            result['dependency_key'] = _database_dependency(db)
            result['dependency_revision'] = result['dependency_key'][0]
    else:
        return None
    if edition not in result['catalog_editions']:
        raise ValueError('identification_edition_mismatch')
    return result


def project_relationships(catalog_id):
    edition = catalog_id.rpartition(':')[0]
    path = os.environ.get('URF_IDENTIFICATION_SNAPSHOT_FILE')
    key = (edition, path, os.environ.get('URF_SOURCE_GEO_MODE', 'postgres'), os.environ.get('URF_SOURCE_GEO_POSTGRES_DSN'))
    dependency = _dependency(path)
    with _lock:
        now = monotonic()
        entry = _cache.get(key)
        if entry is None or dependency != entry[4] or now - entry[0] >= (_TTL if entry[2] == 'ready' else 15):
            try:
                value = _load(edition)
                raw = json.dumps({k: v for k, v in value.items() if k != 'timings'}, ensure_ascii=False,
                                 sort_keys=True, separators=(',', ':')).encode('utf8') if value else b''
                meta = {'snapshot_sha256': sha256(raw).hexdigest() if value else None,
                        'loaded_at': datetime.now(timezone.utc).isoformat(), 'refresh_seconds': _TTL,
                        'dependency_revision': value.get('dependency_revision') if value else None}
                version = value.get('dependency_key', value.get('dependency_revision', dependency)) if value and not path else dependency
                entry = (now, value, 'ready' if value is not None else 'unavailable', meta, version)
            except Exception as error:
                category = ('missing' if isinstance(error, FileNotFoundError) else
                            'invalid' if isinstance(error, ValueError) else 'unavailable')
                LOGGER.warning('identification snapshot load failed: %s', category)
                entry = (now, None, 'unavailable', {'snapshot_sha256': None,
                         'loaded_at': datetime.now(timezone.utc).isoformat(), 'refresh_seconds': 15}, dependency)
            _cache[key] = entry
            if len(_cache) > _CACHE_LIMIT:
                _cache.popitem(last=False)
        _cache.move_to_end(key)
        _, result, state, meta, _ = entry
    if result is None:
        return {'state': state, 'catalog_edition': edition, **meta, 'relationships': []}
    rows = for_catalog(result, catalog_id)
    relationships = []
    for row in rows:
        entry = {key: row.get(key) for key in ('dataset', 'edition', 'record_id', 'status', 'source_status',
                                               'provenance', 'official_identifiers', 'observation')}
        entry['candidate_count'] = len(row['candidates'])
        entry['candidate_evidence'] = [match for match in row['candidates'] if match['catalog_id'] == catalog_id]
        relationships.append(entry)
    location = (result.get('spatial_locations') or {}).get(catalog_id)
    return {'state': state, 'catalog_edition': edition, **meta, 'relationships': relationships,
            **({'location': location} if location else {})}
