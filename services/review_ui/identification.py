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


def _load(edition):
    from .source_geo_postgres import connection, database_mode
    path = os.environ.get('URF_IDENTIFICATION_SNAPSHOT_FILE')
    if path:
        result = read_snapshot(Path(path))
    elif database_mode():
        with connection() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            result = load_and_identify(db, scope=CatalogScope((edition,)))
    else:
        return None
    if edition not in result['catalog_editions']:
        raise ValueError('identification_edition_mismatch')
    return result


def project_relationships(catalog_id):
    edition = catalog_id.rpartition(':')[0]
    path = os.environ.get('URF_IDENTIFICATION_SNAPSHOT_FILE')
    key = (edition, path, os.environ.get('URF_SOURCE_GEO_MODE'), os.environ.get('URF_SOURCE_GEO_POSTGRES_DSN'))
    with _lock:
        now = monotonic()
        entry = _cache.get(key)
        if entry is None or now - entry[0] >= _TTL:
            try:
                value = _load(edition)
                raw = json.dumps({k: v for k, v in value.items() if k != 'timings'}, ensure_ascii=False,
                                 sort_keys=True, separators=(',', ':')).encode('utf8') if value else b''
                meta = {'snapshot_sha256': sha256(raw).hexdigest() if value else None,
                        'loaded_at': datetime.now(timezone.utc).isoformat(), 'refresh_seconds': _TTL}
                entry = (now, value, 'ready' if value is not None else 'unavailable', meta)
            except Exception as error:
                category = ('missing' if isinstance(error, FileNotFoundError) else
                            'invalid' if isinstance(error, ValueError) else 'unavailable')
                LOGGER.warning('identification snapshot load failed: %s', category)
                entry = (now, None, 'unavailable', {'snapshot_sha256': None,
                         'loaded_at': datetime.now(timezone.utc).isoformat(), 'refresh_seconds': _TTL})
            _cache[key] = entry
            if len(_cache) > _CACHE_LIMIT:
                _cache.popitem(last=False)
        _cache.move_to_end(key)
        _, result, state, meta = entry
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
    return {'state': state, 'catalog_edition': edition, **meta, 'relationships': relationships}
