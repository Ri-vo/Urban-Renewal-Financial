"""Serve edition-scoped Package E results without matching per project request."""
import os
import json
import logging
from collections import Counter, OrderedDict, defaultdict
from hashlib import sha256
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from time import monotonic

from services.source_geo.batch_identification import for_catalog, load_and_identify, read_snapshot
from services.data_adapter.service import digest
from services.source_geo.site_identity import CatalogScope, project_authority

_lock = Lock()
_cache = OrderedDict()
_TTL = 900
_CACHE_LIMIT = 8
_SUCCESSION_DATASETS = ('r6:', 'r8:')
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


def _succession_pairs(db, edition, legacy):
    """Return {new catalog id: (legacy catalog id, basis)} for reviewed same-project links across two editions.

    Both rows must hold exactly one reviewed link to one site, the same verified official authority (an unknown authority never matches, even when both are unknown) and official project id,
    and a stored raw-row digest that still matches the catalog row. A row linked to several sites, or a site linked to
    several rows of one edition, is ambiguous. Anything else (names, addresses) is not a succession.
    """
    rows = db.execute("""SELECT l.snapshot_id,l.site_key,l.source_key,l.attributes,p.attributes
        FROM catalog.site_identity_links l JOIN catalog.redevelopment_projects p
          ON p.snapshot_id=l.snapshot_id AND p.snapshot_id || ':' || p.source_row::text=l.source_key
        WHERE l.snapshot_id=ANY(%s) AND l.relation_status='reviewed_project_identity'
        ORDER BY 1,2,3""", ([edition, legacy],)).fetchall()
    per_source = Counter((snapshot, source) for snapshot, _, source, _, _ in rows)
    sites = defaultdict(lambda: {edition: [], legacy: []})
    for snapshot, site, source, attrs, raw in rows:
        sites[site][snapshot].append((source, attrs or {}, raw))
    pairs = {}
    for site, groups in sorted(sites.items()):
        if len(groups[edition]) != 1 or len(groups[legacy]) != 1:
            continue
        (new_id, new_attrs, new_raw), (old_id, old_attrs, old_raw) = groups[edition][0], groups[legacy][0]
        official = new_attrs.get('official_project_id')
        if not official or official != old_attrs.get('official_project_id'):
            continue
        authority = project_authority(new_attrs)
        # 기관이 확인되지 않은 쪽(None·빈 값)은 같은 기관으로 보지 않는다: 양쪽이 모두 None이어도 승계하지 않는다.
        if not authority or authority != project_authority(old_attrs):
            continue
        if any(not attrs.get('catalog_raw_digest') or digest(raw) != attrs['catalog_raw_digest']
               for attrs, raw in ((new_attrs, new_raw), (old_attrs, old_raw))):
            continue
        if per_source[(edition, new_id)] != 1 or per_source[(legacy, old_id)] != 1:
            continue
        pairs[new_id] = (old_id, {'site_id': site, 'official_project_id': official,
                                  'authority': authority,
                                  'catalog_raw_digest': new_attrs['catalog_raw_digest'],
                                  'legacy_catalog_raw_digest': old_attrs['catalog_raw_digest']})
    return pairs


def _succession(db, edition, legacy):
    """Legacy R6/R8 observations of reviewed same-project rows, kept as reference-only rows of the new edition."""
    pairs = _succession_pairs(db, edition, legacy)
    if not pairs:
        return {}
    try:
        previous = load_and_identify(db, scope=CatalogScope((legacy,)), include_r6=True, include_r8=True)
    except ValueError:
        # The legacy edition is not loadable: no reference is offered rather than a partial one.
        return {}
    result = {}
    for new_id, (old_id, basis) in pairs.items():
        rows = [row for row in for_catalog(previous, old_id) if row['dataset'].startswith(_SUCCESSION_DATASETS)]
        if rows:
            result[new_id] = {'from_catalog_id': old_id, 'from_edition': legacy, 'basis': basis, 'rows': rows}
    return result


def _load(edition):
    from .source_geo_postgres import connection, database_mode
    path = os.environ.get('URF_IDENTIFICATION_SNAPSHOT_FILE')
    if path:
        result = read_snapshot(Path(path))
    elif database_mode():
        from .atlas_catalog import legacy_edition
        with connection() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            legacy = legacy_edition()[0]
            historical = edition == legacy
            result = load_and_identify(db, scope=CatalogScope((edition,)), include_r6=historical,
                                       include_r8=historical, include_locations=True)
            if not historical:
                result['succession'] = _succession(db, edition, legacy)
            result['dependency_key'] = _database_dependency(db)
            result['dependency_revision'] = result['dependency_key'][0]
    else:
        return None
    if edition not in result['catalog_editions']:
        raise ValueError('identification_edition_mismatch')
    return result


def _historical_references(succession):
    """Past R6/R8 evidence of a reviewed same project, never a current relationship of the new edition.

    The status is fixed to `historical_reference`, so consumers that read verified/supported R6/R8 rows (legal screening,
    parcel membership) do not see it. Scope (district and parcel set) and validity are not re-verified here.
    """
    if not succession:
        return []
    context = {'from_catalog_id': succession['from_catalog_id'], 'from_edition': succession['from_edition'],
               'basis': succession['basis'], 'scope_revalidated': False, 'current_use': 'reference_only'}
    references = []
    for row in succession['rows']:
        entry = {key: row.get(key) for key in ('dataset', 'edition', 'record_id', 'source_status', 'provenance',
                                               'official_identifiers', 'observation')}
        references.append(dict(entry, status='historical_reference', retained_status=row.get('status'), succession=context))
    return references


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
    references = _historical_references((result.get('succession') or {}).get(catalog_id))
    return {'state': state, 'catalog_edition': edition, **meta, 'relationships': relationships,
            **({'location': location} if location else {}),
            **({'historical_references': references} if references else {})}
