"""Bounded read-only access to the deployed Source & Geo snapshot."""
from services.source_geo.site_identity import CatalogScope, SiteRef, project_authority, resolve_site, reviewed_catalog_links

import atexit
import json
import os
import re
from contextlib import contextmanager, suppress
from datetime import date, timedelta
from queue import Empty, LifoQueue
from threading import BoundedSemaphore
from time import monotonic
from .read_request import current_read_request, ReadRequestCancelled
from urllib.parse import parse_qs

from shapely.geometry import box

from services.data_adapter.service import digest

from .atlas_indexed_parcels import IndexedParcelInventory, projections
from .atlas_parcels import InventoryUnavailable, address_key, has_province_prefix, parse_viewport

PARCEL_EDITIONS = {
    'AL_D002_11_20261108': '590401ddc91cf5298e005de31631bb9e35b57a31a7039247559557ce1c9c48e6',
    'AL_D002_41_20261108': '557dee466142a73291732e5817ad4ebb555930f6a0309cbe53356d35d22690c9',
}
BUILDING_EDITIONS = {
    'AL_D010_11_20261109': 'd0c8ca441900653addc18e909058a6ac6718a39f7c62a57297fa4230736884d5',
    'AL_D010_41_20261109': '2523bbbc81a1b4dd2403a65b4af79b90d64e817e3c48f2ccdeae2c596800e411',
}
BUILDING_SHARDS = ['AL_D010_11_20261109', 'AL_D010_41_20261109(2)',
                   'AL_D010_41_20261109(3)', 'AL_D010_41_20261109']
DISPLAY_FETCH_ROWS = 1000
POOL_SIZE = 4
POOL_WAIT_SECONDS = 2
READ_OPTIONS = ('-c default_transaction_read_only=on -c statement_timeout=15000 '
                '-c lock_timeout=3000 -c idle_in_transaction_session_timeout=20000')


def database_mode():
    mode = os.environ.get('URF_SOURCE_GEO_MODE', 'postgres')
    if mode not in ('file', 'postgres'):
        raise InventoryUnavailable('source_geo_invalid_mode')
    return mode == 'postgres'


class SourceGeoPool:
    def __init__(self, size=POOL_SIZE, wait=POOL_WAIT_SECONDS):
        self.slots = BoundedSemaphore(size)
        self.idle = LifoQueue()
        self.wait = wait

    def _checkout(self, driver, dsn):
        while True:
            try:
                saved_dsn, db = self.idle.get_nowait()
            except Empty:
                return driver.connect(dsn, connect_timeout=5, options=READ_OPTIONS)
            if saved_dsn == dsn and not db.closed and not db.broken:
                return db
            self._close(db)

    @staticmethod
    def _close(db):
        with suppress(Exception):
            db.close()

    def close_idle(self):
        while True:
            try:
                _, db = self.idle.get_nowait()
            except Empty:
                return
            self._close(db)

    @contextmanager
    def borrow(self, driver, dsn):
        request = current_read_request()
        if request is None:
            acquired = self.slots.acquire(timeout=self.wait)
        else:
            deadline = monotonic() + self.wait
            while True:
                request.check()
                acquired = self.slots.acquire(timeout=max(0, min(.05, deadline - monotonic())))
                if acquired or monotonic() >= deadline:
                    break
        if not acquired:
            raise InventoryUnavailable('source_geo_unavailable')
        db = None
        discard = False
        try:
            if request:
                request.check()
            db = self._checkout(driver, dsn)
            if request:
                with request.bind(db) as guarded:
                    yield guarded
            else:
                yield db
        except ReadRequestCancelled:
            discard = True
            raise
        except driver.OperationalError:
            discard = True
            raise
        finally:
            try:
                if db is not None:
                    if not discard and not db.closed and not db.broken:
                        try:
                            db.rollback()
                        except Exception:
                            discard = True
                    else:
                        discard = True
                    if discard:
                        self._close(db)
                    else:
                        self.idle.put((dsn, db))
            finally:
                self.slots.release()


_pool = SourceGeoPool()
atexit.register(_pool.close_idle)


@contextmanager
def connection():
    dsn = os.environ.get('URF_SOURCE_GEO_POSTGRES_DSN')
    if not dsn:
        raise InventoryUnavailable('source_geo_unconfigured')
    try:
        # File-only installations do not need psycopg.
        import psycopg
        with _pool.borrow(psycopg, dsn) as db:
            yield db
    except (InventoryUnavailable, ReadRequestCancelled):
        raise
    except Exception:
        # Driver failures may contain connection configuration.
        raise InventoryUnavailable('source_geo_unavailable') from None


def editions(db, table, expected):
    from services.source_geo.edition_refs import EditionError, check_pinned_geo_editions
    layers = {'parcel_editions': 'parcel', 'building_editions': 'building'}
    try:
        check_pinned_geo_editions(db, layer=layers[table], expected=expected)
    except (EditionError, KeyError):
        raise InventoryUnavailable('source_geo_edition_mismatch') from None


def spatial_inventory(db, layers, *, selected=None):
    """Resolve regional editions once for an Atlas operation."""
    from services.source_geo.edition_refs import EditionRef, active_spatial_editions
    selected = active_spatial_editions(db) if selected is None else selected
    output = {}
    for layer in layers:
        legacy = PARCEL_EDITIONS if layer == 'parcel' else BUILDING_EDITIONS
        active = {scope.split(':')[1]: value for scope, value in selected.items() if scope.startswith(layer + ':')}
        exact = {edition: sha for edition, sha in legacy.items() if edition.split('_')[2] not in active}
        if exact:
            editions(db, layer + '_editions', exact)
        historical = {
            edition.split('_')[2]: (EditionRef(layer, edition.split('_')[2], edition, sha256=sha),
                                    {'shards': [shard for shard in BUILDING_SHARDS if shard.startswith(edition)]})
            for edition, sha in exact.items()
        }
        output[layer] = historical | {region: value for region, value in active.items() if value is not None}
    return output


def parcel_refs(db):
    return {region: entry[0] for region, entry in spatial_inventory(db, ('parcel',))['parcel'].items()}


def native_bounds(bounds):
    west, south, east, north = bounds
    return projections()[0].transform_bounds(max(west, 124), max(south, 32),
        min(east, 132), min(north, 40), densify_pts=101, errcheck=True)


class PostgresParcelInventory:
    inventory_mode = 'postgis'

    def viewport(self, bounds, limit):
        west, south, east, north = bounds
        if east < 124 or west > 132 or north < 32 or south > 40:
            return [], 'outside', []
        x1, y1, x2, y2 = native_bounds(bounds)
        window = box(*bounds)
        features, sources = [], []
        with connection() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            for region, ref in parcel_refs(db).items():
                edition, digest = ref.edition_id, ref.sha256
                before = len(features)
                # Server-side cursor bounds memory while the spatial GiST filters candidates.
                with db.cursor(name='atlas_viewport') as cur:
                    cur.execute('''SELECT pnu,address,area_m2,public.ST_AsBinary(geom)
                        FROM geo.parcels WHERE edition=%s AND geom &&
                        public.ST_MakeEnvelope(%s,%s,%s,%s,5186)''',
                        (edition, x1-1, y1-1, x2+1, y2+1))
                    for row in cur:
                        geom = IndexedParcelInventory._wgs(bytes(row[3]))
                        if geom.intersects(window):
                            features.append(IndexedParcelInventory._feature(row, region, edition, geom))
                            if len(features) == limit:
                                break
                if len(features) != before:
                    sources.append(dict(region=region, source_edition=edition,
                                        reference_date=None, source_sha256=digest))
                if len(features) == limit:
                    break
        return features, 'unknown', sources

    def display_viewport(self, bounds, limit, zoom):
        """Display only: indexed candidates, exact WGS84 test and bounded spatial order."""
        west, south, east, north = bounds
        if east < 124 or west > 132 or north < 32 or south > 40:
            return [], 'outside', []
        x1, y1, x2, y2 = native_bounds(bounds)
        features, sources = [], []
        with connection() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            by_edition = {ref.edition_id: (region, ref) for region, ref in parcel_refs(db).items()}
            # One bounded nearest-neighbour query avoids exhausting the budget in
            # the first edition. Order by native-CRS distance with stable ties.
            # The planner can use spatial filtering followed by a sort.
            with db.cursor(name='atlas_display') as cur:
                cur.itersize = DISPLAY_FETCH_ROWS
                cur.execute('''SELECT pnu,address,area_m2,
                    public.ST_AsGeoJSON(public.ST_Transform(
                        CASE WHEN %s THEN public.ST_SimplifyPreserveTopology(geom, 1.5)
                             WHEN %s THEN public.ST_RemoveRepeatedPoints(geom, 0)
                             ELSE geom END,4326),15), edition
                    FROM geo.parcels WHERE edition = ANY(%s)
                    AND geom && public.ST_MakeEnvelope(%s,%s,%s,%s,5186)
                    AND public.ST_Intersects(public.ST_Transform(geom,4326),
                        public.ST_MakeEnvelope(%s,%s,%s,%s,4326))
                    ORDER BY geom OPERATOR(public.<->) public.ST_SetSRID(public.ST_MakePoint(%s,%s),5186), edition, pnu
                    LIMIT %s''', (zoom < 15, zoom < 17, list(by_edition), x1-1, y1-1, x2+1, y2+1,
                                  west, south, east, north, (x1+x2)/2, (y1+y2)/2, limit))
                for pnu, address, area, geojson, edition in cur:
                    region = by_edition[edition][0]
                    features.append({'type': 'Feature', 'geometry': json.loads(geojson),
                        'properties': {'pnu': pnu, 'address': address, 'region': region,
                            'source_edition': edition, 'reference_date': None, 'map_area_m2': area}})
            for edition in sorted({f['properties']['source_edition'] for f in features}):
                sources.append(dict(region=by_edition[edition][0], source_edition=edition,
                                    reference_date=None, source_sha256=by_edition[edition][1].sha256))
        return features, 'unknown', sources

    def find_parcels(self, *, pnus=(), lot=None, related=(), limit, attributes=True):
        result = {}
        columns = 'pnu,address,area_m2,public.ST_AsBinary(geom)'
        if attributes:
            columns += ',source_shard,source_row,attributes'
        with connection() as db:
            db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
            for region, ref in parcel_refs(db).items():
                edition = ref.edition_id
                selected = sorted(p for p in pnus if p[:2] == region)[:limit]
                queries = []
                if selected:
                    queries.append((f'SELECT {columns} FROM geo.parcels WHERE edition=%s AND pnu=ANY(%s) ORDER BY pnu LIMIT %s', (edition, selected, limit)))
                for address in ([lot] if lot else related):
                    address, kind = address_key(address)
                    if has_province_prefix(address):
                        queries.append((f'SELECT {columns} FROM geo.parcels WHERE edition=%s AND reverse(address)=%s AND substring(pnu,11,1)=%s LIMIT %s', (edition, address[::-1], kind, limit)))
                    else:
                        # Escape LIKE wildcards; the matching policy is the same as SQLite's suffix lookup.
                        reversed_address = address[::-1]
                        escaped = reversed_address.replace('!', '!!').replace('%', '!%').replace('_', '!_')
                        queries.append((f"SELECT {columns} FROM geo.parcels WHERE edition=%s AND (reverse(address) LIKE %s ESCAPE '!' OR reverse(address)=%s) AND substring(pnu,11,1)=%s LIMIT %s", (edition, escaped + ' %', reversed_address, kind, limit)))
                for sql, args in queries:
                    for row in db.execute(sql, args):
                        if row[0] not in result:
                            geom = IndexedParcelInventory._wgs(bytes(row[3]))
                            result[row[0]] = IndexedParcelInventory._feature(row, region, edition, geom, attributes=attributes)
                        if len(result) >= limit:
                            return list(result.values())
        return list(result.values())

    def candidates(self, pnus):
        return [(p['source_edition'], None, p['pnu'], f['geometry'])
                for f in self.find_parcels(pnus=pnus, limit=len(pnus), attributes=False)
                for p in [f['properties']]]


def buildings(query, *, map_view=False):
    from .atlas_buildings import MAP_MAX_FEATURES, MAX_FEATURES
    limit = MAP_MAX_FEATURES if map_view else MAX_FEATURES
    bounds, zoom = parse_viewport(query)
    result = {'type': 'FeatureCollection', 'state': 'unavailable', 'coverage': 'unknown',
              'features': [], 'source_editions': [], 'partial_reasons': []}
    if zoom < (15 if map_view else 16) or bounds[2] - bounds[0] > .1 or bounds[3] - bounds[1] > .1:
        result['state'] = 'zoom_in_required'
        return result
    west, south, east, north = bounds
    if east < 124 or west > 132 or north < 32 or south > 40:
        result.update(state='partial', coverage='partial', source_editions=[],
                      partial_reasons=['invalid_geometries_skipped'])
        return result
    x1, y1, x2, y2 = native_bounds(bounds)
    with connection() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        selected = spatial_inventory(db, ('building',))['building']
        building_ids = [ref.edition_id for ref, _ in selected.values()]
        shards = [shard for _, report in selected.values() for shard in report['shards']]
        columns = ("jsonb_strip_nulls(jsonb_build_object('building_id',attributes->'building_id',"
                   "'label',attributes->'label','code',attributes->'code'))" if map_view else 'attributes')
        with db.cursor(name='atlas_buildings') as cur:
            cur.itersize = DISPLAY_FETCH_ROWS
            cur.execute(f'''SELECT {columns},public.ST_AsGeoJSON(public.ST_Transform(geom,4326),15)
                FROM geo.buildings WHERE edition=ANY(%s)
                AND geom && public.ST_MakeEnvelope(%s,%s,%s,%s,5186)
                AND public.ST_Intersects(public.ST_Transform(geom,4326),
                    public.ST_MakeEnvelope(%s,%s,%s,%s,4326))
                ORDER BY public.ST_XMin(public.Box2D(geom)), public.ST_YMin(public.Box2D(geom)),
                    array_position(%s::text[],source_shard),source_row LIMIT %s''',
                (building_ids, x1-1, y1-1, x2+1, y2+1,
                 west, south, east, north, shards, limit+1))
            geometry_bytes = 0
            for attrs, geojson in cur:
                geometry_bytes += len(geojson)
                if len(result['features']) == limit or (map_view and geometry_bytes > 3_000_000):
                    result['partial_reasons'].append('feature_limit')
                    break
                result['features'].append({'type': 'Feature', 'geometry': json.loads(geojson), 'properties': attrs})
    # The pinned source index excludes 65 invalid source geometries (DB-L3).
    result['partial_reasons'].append('invalid_geometries_skipped')
    result.update(state='partial', coverage='partial', source_editions=shards, dataset_editions=building_ids)
    return result


def catalog_snapshot(db, *, selection=None, regional=False):
    """Resolve the active catalog or its exact predecessor."""
    from .atlas_catalog import legacy_edition
    from services.source_geo.edition_refs import Active, Exact, scoped_editions

    selection = Active() if selection is None else selection
    from services.source_geo.regional_catalog import SCOPE, SOURCE_ID

    scope = SCOPE if regional else 'catalog'
    selected = scoped_editions(db, (scope,), selection=selection).get(scope)
    if regional and not selected:
        raise InventoryUnavailable('catalog_edition_unavailable')
    legacy_snapshot, legacy_count = legacy_edition()
    if selected and selected[0].edition_id != legacy_snapshot:
        ref, source_id, metadata, validation = selected
        if source_id == SOURCE_ID:
            source = dict(file=metadata['file'], url=metadata.get('url'), sha256=ref.sha256,
                          reference_date=None, retrieved_at=None, encoding=metadata['encoding'],
                          edition_id=ref.edition_id, source_id=source_id,
                          record_count=validation['count'], aliases=metadata['aliases'])
            return [], source, ref.edition_id, {}
        if not ref.reference_date or not ref.acquired_at or not validation.get('count'):
            raise InventoryUnavailable('catalog_snapshot_mismatch')
        source = dict(file='molit.csv', url=metadata['url'], sha256=ref.sha256,
                      reference_date=ref.reference_date.isoformat(), retrieved_at=ref.acquired_at.isoformat(),
                      encoding=metadata['encoding'], record_count=validation['count'])
        return [], source, ref.edition_id, {}
    if isinstance(selection, Exact) and selection.edition_id != legacy_snapshot:
        raise InventoryUnavailable('catalog_edition_unavailable')
    from .atlas_catalog import R6
    from .evidence_packets import r6_packets
    manifest, registry, source_hashes = r6_packets(db)
    source = next(item for item in manifest if item['file'] == 'molit.csv')
    snapshot = 'molit:15160169:' + source['sha256']
    total, = db.execute('SELECT count(*) FROM catalog.redevelopment_projects WHERE snapshot_id=%s',
                        (snapshot,)).fetchone()
    if total != legacy_count:
        raise InventoryUnavailable('catalog_snapshot_mismatch')
    review_rows = [entry['source_row'] for entry in registry['reviews']]
    reviewed = db.execute('SELECT source_row,attributes FROM catalog.redevelopment_projects WHERE snapshot_id=%s AND source_row=ANY(%s)',
                          (snapshot, review_rows)).fetchall()
    reviews = R6.load_review_registry([{'source_row': row, 'raw': raw} for row, raw in reviewed],
                                      registry=registry, manifest=manifest, source_hashes=source_hashes)
    return manifest, dict(source, record_count=legacy_count), snapshot, reviews


def catalog_record(ordinal, raw, source, reviews, regional=None, alias_payloads=None, household_evidence=None):
    from .atlas_catalog import R6, interpret_catalog_households
    item = R6.catalog_row({'source_row': ordinal, 'raw': raw}, source)
    review = reviews.get(ordinal)
    household = raw[R6.FIELDS[6]].strip()
    nat_hh = None if household in R6.MISSING else int(household)
    if household_evidence is None:
        regional_list = []
        if regional is not None:
            regional_list.append(regional)
        if alias_payloads:
            regional_list.extend(alias_payloads)
        household_evidence = interpret_catalog_households(nat_hh, regional_list)
    item.update(source_row=ordinal, verification=review['status'] if review else 'unverified',
                review_basis=review['review_basis'] if review else None,
                review_evidence=review['evidence'] if review else None,
                households=nat_hh,
                household_evidence=household_evidence,
                coordinates=None, legal_site_area=None)
    if regional is not None:
        item.update(source_snapshot={key: value for key, value in source.items() if key != 'aliases'},
                    catalog_id=f"{source['edition_id']}:{ordinal}",
                    regional_source=regional['source'], regional_record_id=regional['record_id'],
                    representative_location=regional['address']['location'],
                    canonical_catalog_id=source['aliases'].get(str(ordinal), {}).get('catalog_id'))
    return item


def _parse_catalog_edition(edition):
    from services.source_geo.edition_refs import Active, Exact
    from services.source_geo.regional_catalog import EDITION_PATTERN, SOURCE_ID

    if not edition:
        return 'unified', Active(), Active()
    if edition == 'regional':
        return 'single_regional', Active(), None
    if ',' in edition:
        parts = edition.split(',')
        if len(parts) != 2 or any(not re.fullmatch(EDITION_PATTERN, part) for part in parts):
            raise ValueError()
        nat = [part for part in parts if not part.startswith(SOURCE_ID + ':')]
        reg = [part for part in parts if part.startswith(SOURCE_ID + ':')]
        if len(nat) != 1 or len(reg) != 1:
            raise ValueError()
        return 'pinned_unified', Exact(nat[0]), Exact(reg[0])
    if not re.fullmatch(EDITION_PATTERN, edition):
        raise ValueError()
    if edition.startswith(SOURCE_ID + ':'):
        return 'single_regional', Exact(edition), None
    return 'single_national', Exact(edition), None


def _active_aliases(db, nat_snapshot, reg_source):
    raw_aliases = reg_source.get('aliases', {}) if reg_source else {}
    candidates = []
    for reg_key, alias in raw_aliases.items():
        if not isinstance(alias, dict) or alias.get('status') != 'confirmed_identity_only':
            continue
        target_id = alias.get('catalog_id', '')
        target_edition, _, target_row = target_id.rpartition(':')
        if target_edition == nat_snapshot and reg_key.isdecimal() and target_row.isdecimal():
            candidates.append((int(reg_key), int(target_row)))
    if not candidates:
        return {}, {}
    existing = {row for row, in db.execute(
        'SELECT source_row FROM catalog.redevelopment_projects WHERE snapshot_id=%s AND source_row=ANY(%s)',
        (nat_snapshot, [nat_row for _, nat_row in candidates])).fetchall()}
    reg_to_nat = {}
    nat_to_regs = {}
    for reg_row, nat_row in sorted(candidates):
        if nat_row in existing:
            reg_to_nat[reg_row] = nat_row
            nat_to_regs.setdefault(nat_row, []).append(reg_row)
    return reg_to_nat, nat_to_regs


def _clean_source(source):
    return {key: value for key, value in source.items() if key != 'aliases'}


def _parse_id_list(raw):
    from services.source_geo.regional_catalog import EDITION_PATTERN

    if not raw:
        return []
    parts = [part.strip() for part in raw.split(',') if part.strip()]
    if len(parts) > 100:
        raise ValueError()
    pattern = EDITION_PATTERN + r':[1-9][0-9]{0,8}'
    parsed = []
    for part in parts:
        if not re.fullmatch(pattern, part):
            raise ValueError()
        snap, _, ordinal = part.rpartition(':')
        parsed.append((snap, int(ordinal)))
    return parsed


def _id_set_condition(id_pairs, *, negate=False):
    if not id_pairs:
        return ('TRUE', []) if negate else ('FALSE', [])
    snaps = [snap for snap, _ in id_pairs]
    rows = [row for _, row in id_pairs]
    expr = '(p.snapshot_id,p.source_row) IN (SELECT * FROM unnest(%s::text[],%s::integer[]))'
    return (f'NOT ({expr})' if negate else expr), [snaps, rows]


def _location_filter_condition(location_filter, located_ids, usable_location):
    if not location_filter:
        return None, []
    pairs = [(cid.rpartition(':')[0], int(cid.rpartition(':')[2])) for cid in sorted(located_ids)]
    if location_filter == 'located':
        return _id_set_condition(pairs, negate=False)
    if location_filter == 'unlocated':
        return _id_set_condition(pairs, negate=True) if usable_location else ('FALSE', [])
    if location_filter == 'unknown':
        return ('FALSE', []) if usable_location else _id_set_condition(pairs, negate=True)
    raise ValueError()


def _catalog_location_order(located_ids):
    condition, args = _location_filter_condition('located', located_ids, True)
    return f'CASE WHEN {condition} THEN 0 ELSE 1 END, p.source_row, p.snapshot_id', args


def _catalog_location_state(catalog_id, located_ids, usable_location):
    return 'located' if catalog_id in located_ids else ('unlocated' if usable_location else 'unknown')


def _review_filter_condition(review_filter, eligible_pairs):
    # Client-supplied eligible_ids is a workspace UI filtering hint only, never an authorization decision.
    if not review_filter:
        return None, []
    if review_filter == 'eligible':
        return _id_set_condition(eligible_pairs, negate=False)
    if review_filter == 'catalog':
        return _id_set_condition(eligible_pairs, negate=True)
    if review_filter in ('unavailable', 'unknown'):
        return 'FALSE', []
    raise ValueError()


def _stage_group_condition(db, scope_sql, scope_args, stage_groups):
    from .atlas_catalog import normalize_stage_group

    if not stage_groups:
        return None, []
    distinct = db.execute(
        f"SELECT DISTINCT COALESCE(btrim(p.stage), '') FROM catalog.redevelopment_projects p WHERE {scope_sql}",
        scope_args,
    ).fetchall()
    matched = [raw for raw, in distinct if normalize_stage_group(raw) in stage_groups]
    if not matched:
        return 'FALSE', []
    if '' in matched:
        return "COALESCE(btrim(p.stage), '') = ANY(%s)", [matched]
    return 'btrim(p.stage) = ANY(%s)', [matched]


def _type_group_condition(db, scope_sql, scope_args, type_groups):
    from .atlas_catalog import normalize_project_type_group

    if not type_groups:
        return None, []
    distinct = db.execute(
        f"SELECT DISTINCT COALESCE(btrim(p.project_type), '') FROM catalog.redevelopment_projects p WHERE {scope_sql}",
        scope_args,
    ).fetchall()
    matched = [raw for raw, in distinct if normalize_project_type_group(raw) in type_groups]
    if not matched:
        return 'FALSE', []
    return 'btrim(p.project_type) = ANY(%s)', [matched]


def catalog(query, *, today=None):
    from .atlas_catalog import (R6, filter_options, household_matches_range,
                                interpret_catalog_households, parse_household_query,
                                parse_project_type_groups, parse_stage_groups)
    from .atlas_projects import located_catalog_ids
    try:
        params = parse_qs(query, keep_blank_values=True, strict_parsing=True)
        allowed = {'q', 'province', 'city', 'type', 'type_groups', 'stage', 'stage_groups', 'page', 'page_size',
                   'include_filters', 'edition', 'location', 'review', 'eligible_ids', 'check_ids',
                   'location_priority', 'min_households', 'max_households', 'sort'}
        limits = {'edition': 200, 'stage_groups': 300, 'type_groups': 200, 'eligible_ids': 10000, 'check_ids': 10000}
        if set(params) - allowed or any(
                len(v) != 1 or len(v[0]) > limits.get(k, 100) for k, v in params.items()):
            raise ValueError()
        values = {k: v[0].strip() for k, v in params.items()}
        mode, sel1, sel2 = _parse_catalog_edition(values.get('edition'))
        if values.get('location_priority', '0') not in {'0', '1'}:
            raise ValueError()
        location_priority = values.get('location_priority') == '1'
        location_filter = values.get('location') or None
        if location_filter and location_filter not in {'located', 'unlocated', 'unknown'}:
            raise ValueError()
        review_filter = values.get('review') or None
        if review_filter and review_filter not in {'eligible', 'catalog', 'unavailable', 'unknown'}:
            raise ValueError()
        stage_groups = set(parse_stage_groups(values.get('stage_groups')))
        type_groups = set(parse_project_type_groups(values.get('type_groups')))
        min_households, max_households, sort_mode = parse_household_query(values)
        needs_household_pass = (min_households is not None or max_households is not None
                                or sort_mode in ('households_desc', 'households_asc'))
        eligible_pairs = _parse_id_list(values.get('eligible_ids'))
        check_pairs = _parse_id_list(values.get('check_ids'))
        has_check_ids = 'check_ids' in values
        page, size = int(values.get('page', '1')), int(values.get('page_size', '20'))
        if page < 1 or not 1 <= size <= 100 or values.get('include_filters', '0') not in {'0', '1'}:
            raise ValueError()
    except ValueError:
        raise ValueError('invalid_catalog_query') from None

    def _raw_national_households(raw):
        text = raw[R6.FIELDS[6]].strip()
        return None if text in R6.MISSING else int(text)

    def _sort_household_entries(entries):
        if sort_mode == 'households_desc':
            entries.sort(key=lambda entry: (
                0 if entry['hh']['status'] == 'observed' else 1,
                -(entry['hh']['value'] or 0),
                entry['ordinal'],
                entry['snap'],
            ))
        elif sort_mode == 'households_asc':
            entries.sort(key=lambda entry: (
                0 if entry['hh']['status'] == 'observed' else 1,
                entry['hh']['value'] or 0,
                entry['ordinal'],
                entry['snap'],
            ))

    # Fetch the pinned registry and provenance from the same read transaction.
    with connection() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        if mode in ('single_national', 'single_regional'):
            select_regional = mode == 'single_regional'
            manifest, source, snapshot, reviews = catalog_snapshot(db, selection=sel1, regional=select_regional)
            conditions = ['p.snapshot_id=%s']
            args = [snapshot]
            if values.get('q'):
                q_val = ' '.join(values['q'].split()).casefold()
                conditions.append(
                    "(strpos(lower(p.province),lower(%s))>0 OR strpos(lower(p.district),lower(%s))>0"
                    " OR strpos(lower(btrim(btrim(coalesce(p.province,'')) || ' ' || btrim(coalesce(p.district,'')))),lower(%s))>0"
                    " OR strpos(lower(p.project_name),lower(%s))>0 OR strpos(lower(p.project_type),lower(%s))>0)"
                )
                args.extend([q_val] * 5)
            for key, column in [('province', 'province'), ('city', 'district'), ('type', 'project_type'), ('stage', 'stage')]:
                if values.get(key):
                    conditions.append(f'btrim(p.{column})=%s')
                    args.append(values[key])
            regional = 'edition_id' in source
            aliases = [int(key) for key in source.get('aliases', {})]
            if aliases:
                conditions.append('NOT (p.source_row=ANY(%s))')
                args.append(aliases)
            if stage_groups:
                sg_scope = 'p.snapshot_id=%s AND NOT (p.source_row=ANY(%s))' if aliases else 'p.snapshot_id=%s'
                sg_args = [snapshot, aliases] if aliases else [snapshot]
                sg_cond, sg_params = _stage_group_condition(db, sg_scope, sg_args, stage_groups)
                conditions.append(sg_cond)
                args.extend(sg_params)
            if type_groups:
                tg_scope = 'p.snapshot_id=%s AND NOT (p.source_row=ANY(%s))' if aliases else 'p.snapshot_id=%s'
                tg_args = [snapshot, aliases] if aliases else [snapshot]
                tg_cond, tg_params = _type_group_condition(db, tg_scope, tg_args, type_groups)
                conditions.append(tg_cond)
                args.extend(tg_params)
            loc_ids, usable_loc = set(), False
            if location_filter or location_priority:
                if regional:
                    loc_ids = {
                        f'{snapshot}:{row}' for row, in db.execute(
                            """SELECT p.source_row FROM catalog.redevelopment_projects p
                               JOIN evidence.source_records r
                                 ON r.snapshot_id=p.snapshot_id AND r.record_key='regional:' || p.source_row::text
                               WHERE p.snapshot_id=%s AND r.status='observed'
                                 AND r.payload->'address'->'location'->'location' IS NOT NULL
                                 AND jsonb_typeof(r.payload->'address'->'location'->'location')='object'""",
                            (snapshot,),
                        ).fetchall()
                    }
                    usable_loc = True
                else:
                    candidate_filter = (' AND '.join(conditions), tuple(args)) if location_priority and len(conditions) > 1 else None
                    loc_ids, usable_loc = located_catalog_ids(
                        db, snapshot, source, manifest, candidate_filter=candidate_filter,
                    )
            if location_filter:
                loc_cond, loc_args = _location_filter_condition(location_filter, loc_ids, usable_loc)
                conditions.append(loc_cond)
                args.extend(loc_args)
            rev_cond, rev_args = _review_filter_condition(review_filter, eligible_pairs)
            if rev_cond:
                conditions.append(rev_cond)
                args.extend(rev_args)
            where = ' AND '.join(conditions)
            offset = (page - 1) * size
            order, order_args = (_catalog_location_order(loc_ids) if location_priority and not location_filter
                                 else ('p.source_row', []))
            hh_evidence_map = {}
            if needs_household_pass:
                all_rows = db.execute(
                    f'SELECT p.source_row,p.attributes FROM catalog.redevelopment_projects p WHERE {where} ORDER BY {order}',
                    [*args, *order_args]).fetchall()
                payloads = {}
                if regional and all_rows:
                    payloads = dict(db.execute(
                        "SELECT record_key,payload FROM evidence.source_records WHERE snapshot_id=%s AND record_key=ANY(%s) AND status='observed'",
                        (snapshot, [f'regional:{ordinal}' for ordinal, _ in all_rows])).fetchall())
                    if len(payloads) != len(all_rows):
                        raise InventoryUnavailable('catalog_snapshot_mismatch')
                entries = []
                for ordinal, raw in all_rows:
                    reg_payload = payloads.get(f'regional:{ordinal}') if regional else None
                    hh = interpret_catalog_households(_raw_national_households(raw), [reg_payload] if reg_payload else None)
                    if household_matches_range(hh, min_households, max_households):
                        entries.append(dict(snap=snapshot, ordinal=ordinal, raw=raw, hh=hh))
                _sort_household_entries(entries)
                total = len(entries)
                page_entries = entries[offset:offset + size]
                rows = [(e['ordinal'], e['raw']) for e in page_entries]
                hh_evidence_map = {e['ordinal']: e['hh'] for e in page_entries}
                matched_checks = ([f'{snapshot}:{e["ordinal"]}' for e in entries if (snapshot, e['ordinal']) in set(check_pairs)]
                                  if has_check_ids and check_pairs else [])
            else:
                total, = db.execute(f'SELECT count(*) FROM catalog.redevelopment_projects p WHERE {where}', args).fetchone()
                rows = [] if offset >= total else db.execute(
                    f'SELECT p.source_row,p.attributes FROM catalog.redevelopment_projects p WHERE {where} ORDER BY {order} LIMIT %s OFFSET %s',
                    [*args, *order_args, size, offset]).fetchall()
                matched_checks = []
                if has_check_ids and check_pairs and total > 0:
                    chk_cond, chk_args = _id_set_condition(check_pairs, negate=False)
                    matched_checks = [
                        f'{snap}:{row}' for snap, row in db.execute(
                            f'SELECT p.snapshot_id,p.source_row FROM catalog.redevelopment_projects p WHERE ({where}) AND {chk_cond}',
                            [*args, *chk_args],
                        ).fetchall()
                    ]
                payloads = {}
                if regional and rows:
                    payloads = dict(db.execute(
                        "SELECT record_key,payload FROM evidence.source_records WHERE snapshot_id=%s AND record_key=ANY(%s) AND status='observed'",
                        (snapshot, [f'regional:{ordinal}' for ordinal, _ in rows])).fetchall())
                    if len(payloads) != len(rows):
                        raise InventoryUnavailable('catalog_snapshot_mismatch')
            options = None
            if values.get('include_filters') == '1':
                options = filter_options(db.execute(
                    '''SELECT DISTINCT province,district,project_type,stage
                       FROM catalog.redevelopment_projects WHERE snapshot_id=%s AND NOT (source_row=ANY(%s))''',
                    (snapshot, aliases)).fetchall())
            output = [catalog_record(ordinal, raw, source, reviews, payloads.get(f'regional:{ordinal}'),
                                     household_evidence=hh_evidence_map.get(ordinal))
                      for ordinal, raw in rows]
            if location_filter or location_priority:
                for item in output:
                    item['location_state'] = _catalog_location_state(item['catalog_id'], loc_ids, usable_loc)
            stale = bool(source['reference_date'] and
                         (today or date.today()) > date.fromisoformat(source['reference_date']) + timedelta(days=365))
            response = {'contract_version': 'atlas-r6-catalog-v1', 'mode': 'catalog_only',
                    'state': 'stale' if stale else ('ready' if total else 'empty'),
                    'source': _clean_source(source),
                    'total_snapshot_records': source['record_count'], 'total': total, 'page': page, 'page_size': size,
                    'records': output, 'limitations': [
                        'Historical catalog observations; current status and coverage are unverified.',
                        'Identity-only review does not verify geometry, legal applicability or investment availability.',
                        'Stale means more than 365 days after the reference date; it is not a freshness guarantee.']}
            if regional:
                response['limitations'] = [
                    'Regional observations have distinct provider editions and reference dates.',
                    'Confirmed aliases are available by exact record ID; the national identity is canonical.',
                    'Representative points preserve research provenance and do not establish project boundaries.']
            if options is not None:
                response['filter_options'] = options
            if has_check_ids:
                response['matched_check_ids'] = matched_checks
            return response

        manifest, nat_source, nat_snapshot, nat_reviews = catalog_snapshot(db, selection=sel1, regional=False)
        reg_source = reg_snapshot = None
        reg_reviews = {}
        try:
            _, reg_source, reg_snapshot, reg_reviews = catalog_snapshot(db, selection=sel2, regional=True)
        except InventoryUnavailable:
            if mode == 'pinned_unified':
                raise

        reg_to_nat, nat_to_regs = _active_aliases(db, nat_snapshot, reg_source) if reg_snapshot else ({}, {})
        excluded_reg_rows = sorted(reg_to_nat)
        alias_pairs = [(nat_row, reg_row) for nat_row, reg_rows in nat_to_regs.items() for reg_row in reg_rows]
        alias_nat_rows = [nat_row for nat_row, _ in alias_pairs]
        alias_reg_rows = [reg_row for _, reg_row in alias_pairs]

        if reg_snapshot:
            scope_sql = '(p.snapshot_id=%s OR (p.snapshot_id=%s AND NOT (p.source_row=ANY(%s))))'
            scope_args = [nat_snapshot, reg_snapshot, excluded_reg_rows]
        else:
            scope_sql = 'p.snapshot_id=%s'
            scope_args = [nat_snapshot]

        conditions = [scope_sql]
        args = list(scope_args)
        if values.get('q'):
            q_val = ' '.join(values['q'].split()).casefold()
            if reg_snapshot and alias_nat_rows:
                conditions.append(
                    '(strpos(lower(p.province),lower(%s))>0 OR strpos(lower(p.district),lower(%s))>0'
                    " OR strpos(lower(btrim(btrim(coalesce(p.province,'')) || ' ' || btrim(coalesce(p.district,'')))),lower(%s))>0"
                    ' OR strpos(lower(p.project_name),lower(%s))>0 OR strpos(lower(p.project_type),lower(%s))>0'
                    ' OR (p.snapshot_id=%s AND EXISTS ('
                    ' SELECT 1 FROM unnest(%s::integer[], %s::integer[]) AS a(nat_row, reg_row)'
                    ' JOIN catalog.redevelopment_projects rp ON rp.snapshot_id=%s AND rp.source_row=a.reg_row'
                    ' WHERE a.nat_row=p.source_row AND (strpos(lower(rp.province),lower(%s))>0'
                    " OR strpos(lower(rp.district),lower(%s))>0"
                    " OR strpos(lower(btrim(btrim(coalesce(rp.province,'')) || ' ' || btrim(coalesce(rp.district,'')))),lower(%s))>0"
                    ' OR strpos(lower(rp.project_name),lower(%s))>0 OR strpos(lower(rp.project_type),lower(%s))>0))))'
                )
                args.extend([q_val] * 5 + [nat_snapshot, alias_nat_rows, alias_reg_rows, reg_snapshot] + [q_val] * 5)
            else:
                conditions.append(
                    '(strpos(lower(p.province),lower(%s))>0 OR strpos(lower(p.district),lower(%s))>0'
                    " OR strpos(lower(btrim(btrim(coalesce(p.province,'')) || ' ' || btrim(coalesce(p.district,'')))),lower(%s))>0"
                    ' OR strpos(lower(p.project_name),lower(%s))>0 OR strpos(lower(p.project_type),lower(%s))>0)'
                )
                args.extend([q_val] * 5)
        for key, column in [('province', 'province'), ('city', 'district'), ('type', 'project_type'), ('stage', 'stage')]:
            if values.get(key):
                conditions.append(f'btrim(p.{column})=%s')
                args.append(values[key])
        if stage_groups:
            sg_cond, sg_params = _stage_group_condition(db, scope_sql, scope_args, stage_groups)
            conditions.append(sg_cond)
            args.extend(sg_params)
        if type_groups:
            tg_cond, tg_params = _type_group_condition(db, scope_sql, scope_args, type_groups)
            conditions.append(tg_cond)
            args.extend(tg_params)
        loc_ids, usable_loc = set(), False
        if location_filter or location_priority:
            candidate_filter = (' AND '.join(conditions), tuple(args)) if location_priority and len(conditions) > 1 else None
            loc_ids, usable_loc = located_catalog_ids(
                db, nat_snapshot, nat_source, manifest,
                reg_snapshot=reg_snapshot, nat_to_regs=nat_to_regs, reg_to_nat=reg_to_nat,
                candidate_filter=candidate_filter,
            )
        if location_filter:
            loc_cond, loc_args = _location_filter_condition(location_filter, loc_ids, usable_loc)
            conditions.append(loc_cond)
            args.extend(loc_args)
        rev_cond, rev_args = _review_filter_condition(review_filter, eligible_pairs)
        if rev_cond:
            conditions.append(rev_cond)
            args.extend(rev_args)

        where = ' AND '.join(conditions)
        offset = (page - 1) * size
        if location_priority:
            order, order_args = (('p.source_row, p.snapshot_id', []) if location_filter
                                 else _catalog_location_order(loc_ids))
        else:
            order, order_args = '(p.snapshot_id != %s), p.source_row, p.snapshot_id', [nat_snapshot]
        hh_evidence_map = {}
        payloads = {}
        if needs_household_pass:
            all_rows = db.execute(
                f'''SELECT p.snapshot_id, p.source_row, p.attributes
                    FROM catalog.redevelopment_projects p
                    WHERE {where}
                    ORDER BY {order}''',
                [*args, *order_args]).fetchall()
            needed_reg_ordinals = {ordinal for snap, ordinal, _ in all_rows if snap == reg_snapshot}
            if reg_snapshot:
                for snap, ordinal, _ in all_rows:
                    if snap == nat_snapshot and ordinal in nat_to_regs:
                        needed_reg_ordinals.update(nat_to_regs[ordinal])
            if reg_snapshot and needed_reg_ordinals:
                payloads = dict(db.execute(
                    "SELECT record_key,payload FROM evidence.source_records WHERE snapshot_id=%s AND record_key=ANY(%s) AND status='observed'",
                    (reg_snapshot, [f'regional:{ordinal}' for ordinal in sorted(needed_reg_ordinals)])).fetchall())
            direct_reg_ordinals = [ordinal for snap, ordinal, _ in all_rows if snap == reg_snapshot]
            if reg_snapshot and any(f'regional:{ordinal}' not in payloads for ordinal in direct_reg_ordinals):
                raise InventoryUnavailable('catalog_snapshot_mismatch')
            entries = []
            for snap, ordinal, raw in all_rows:
                if snap == reg_snapshot:
                    reg_list = [payloads[f'regional:{ordinal}']]
                elif reg_snapshot and ordinal in nat_to_regs:
                    reg_list = [payloads[f'regional:{r}'] for r in nat_to_regs[ordinal] if f'regional:{r}' in payloads]
                else:
                    reg_list = []
                hh = interpret_catalog_households(_raw_national_households(raw), reg_list)
                if household_matches_range(hh, min_households, max_households):
                    entries.append(dict(snap=snap, ordinal=ordinal, raw=raw, hh=hh))
            _sort_household_entries(entries)
            total = len(entries)
            page_entries = entries[offset:offset + size]
            rows = [(e['snap'], e['ordinal'], e['raw']) for e in page_entries]
            hh_evidence_map = {(e['snap'], e['ordinal']): e['hh'] for e in page_entries}
            check_pair_set = set(check_pairs)
            matched_checks = ([f'{e["snap"]}:{e["ordinal"]}' for e in entries if (e['snap'], e['ordinal']) in check_pair_set]
                              if has_check_ids and check_pairs else [])
            reg_ordinals = [ordinal for snap, ordinal, _ in rows if snap == reg_snapshot]
        else:
            total, = db.execute(
                f'SELECT count(*) FROM catalog.redevelopment_projects p WHERE {where}',
                args).fetchone()
            rows = [] if offset >= total else db.execute(
                f'''SELECT p.snapshot_id, p.source_row, p.attributes
                    FROM catalog.redevelopment_projects p
                    WHERE {where}
                    ORDER BY {order}
                    LIMIT %s OFFSET %s''',
                [*args, *order_args, size, offset]).fetchall()
            matched_checks = []
            if has_check_ids and check_pairs and total > 0:
                chk_cond, chk_args = _id_set_condition(check_pairs, negate=False)
                matched_checks = [
                    f'{snap}:{row}' for snap, row in db.execute(
                        f'SELECT p.snapshot_id,p.source_row FROM catalog.redevelopment_projects p WHERE ({where}) AND {chk_cond}',
                        [*args, *chk_args],
                    ).fetchall()
                ]
            reg_ordinals = [ordinal for snap, ordinal, _ in rows if snap == reg_snapshot]
            needed_reg_ordinals = set(reg_ordinals)
            if reg_snapshot:
                for snap, ordinal, _ in rows:
                    if snap == nat_snapshot and ordinal in nat_to_regs:
                        needed_reg_ordinals.update(nat_to_regs[ordinal])
            if reg_snapshot and needed_reg_ordinals:
                payloads = dict(db.execute(
                    "SELECT record_key,payload FROM evidence.source_records WHERE snapshot_id=%s AND record_key=ANY(%s) AND status='observed'",
                    (reg_snapshot, [f'regional:{ordinal}' for ordinal in sorted(needed_reg_ordinals)])).fetchall())
        options = None
        if values.get('include_filters') == '1':
            options = filter_options(db.execute(
                f'SELECT DISTINCT p.province, p.district, p.project_type, p.stage FROM catalog.redevelopment_projects p WHERE {scope_sql}',
                scope_args).fetchall())

    if reg_snapshot and any(f'regional:{ordinal}' not in payloads for ordinal in reg_ordinals):
        raise InventoryUnavailable('catalog_snapshot_mismatch')

    output = []
    for snap, ordinal, raw in rows:
        if snap == nat_snapshot:
            alias_payloads = ([payloads[f'regional:{r}'] for r in nat_to_regs[ordinal] if f'regional:{r}' in payloads]
                              if reg_snapshot and ordinal in nat_to_regs else None)
            item = catalog_record(ordinal, raw, nat_source, nat_reviews, alias_payloads=alias_payloads,
                                  household_evidence=hh_evidence_map.get((snap, ordinal)))
            if ordinal in nat_to_regs:
                linked_ids = [f'{reg_snapshot}:{reg_row}' for reg_row in nat_to_regs[ordinal]]
                item['regional_catalog_id'] = linked_ids[0]
                item['regional_catalog_ids'] = linked_ids
        else:
            item = catalog_record(ordinal, raw, reg_source, reg_reviews, payloads[f'regional:{ordinal}'],
                                  household_evidence=hh_evidence_map.get((snap, ordinal)))
        if location_filter or location_priority:
            item['location_state'] = _catalog_location_state(item['catalog_id'], loc_ids, usable_loc)
        output.append(item)

    nat_clean = _clean_source(nat_source)
    sources = [nat_clean]
    editions = [nat_snapshot]
    total_snapshot_records = nat_source['record_count']
    limitations = [
        'Historical catalog observations; current status and coverage are unverified.',
        'Identity-only review does not verify geometry, legal applicability or investment availability.',
        'Stale means more than 365 days after the reference date; it is not a freshness guarantee.',
    ]
    if reg_snapshot:
        sources.append(_clean_source(reg_source))
        editions.append(reg_snapshot)
        total_snapshot_records += reg_source['record_count']
        limitations.extend([
            'Regional observations have distinct provider editions and reference dates.',
            'Confirmed aliases retain the national canonical ID while linking regional evidence.',
            'Representative points preserve research provenance and do not establish project boundaries.',
        ])
    stale = bool(nat_source['reference_date'] and
                 (today or date.today()) > date.fromisoformat(nat_source['reference_date']) + timedelta(days=365))
    response = {
        'contract_version': 'atlas-r6-catalog-v1', 'mode': 'catalog_only',
        'state': 'stale' if stale else ('ready' if total else 'empty'),
        'source': nat_clean, 'sources': sources, 'editions': editions,
        'total_snapshot_records': total_snapshot_records, 'total': total, 'page': page, 'page_size': size,
        'records': output, 'limitations': limitations,
    }
    if options is not None:
        response['filter_options'] = options
    if has_check_ids:
        response['matched_check_ids'] = matched_checks
    return response


def project_evidence(catalog_id):
    """Resolve one catalog edition and load only explicitly linked project records."""
    snapshot, _, ordinal = catalog_id.rpartition(':')
    with connection() as db:
        # Keep identity, payload, and all evidence reads on one database snapshot.
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
        return _read_project(db, catalog_id, snapshot, int(ordinal))


def _read_project(db, catalog_id, snapshot, ordinal):
    result = db.execute("""SELECT p.attributes,s.reference_date,s.metadata->>'url'
        FROM catalog.redevelopment_projects p JOIN evidence.source_snapshots s USING(snapshot_id)
        WHERE p.snapshot_id=%s AND p.source_row=%s AND s.source_id='molit:15160169'
          AND s.status='observed'""", (snapshot, ordinal)).fetchone()
    if result is None:
        return None, None
    raw, reference, url = result
    if not reference or not url:
        raise InventoryUnavailable('source_geo_evidence_mismatch')
    from .atlas_catalog import legacy_edition
    from services.source_geo.edition_refs import Exact, scoped_editions
    if snapshot != legacy_edition()[0] and not scoped_editions(db, ('catalog',), selection=Exact(snapshot)):
        return None, None
    catalog_row = dict(raw_fields=raw, reference_date=reference.isoformat(), url=url)
    links = reviewed_catalog_links(db, catalog_id, snapshot)
    if not links:
        return catalog_row, None
    if any(attrs.get('catalog_raw_digest') != digest(raw) for _, attrs in links):
        raise InventoryUnavailable('source_geo_evidence_mismatch')
    if len(links) != 1:
        return catalog_row, dict(identity_conflict=True, binding={}, fields={}, observations=[], notices=[])
    site_id, binding = links[0]
    official = binding['official_project_id']
    evidence_snapshot = binding['evidence_snapshot']
    authority = project_authority(binding)
    if authority and official and resolve_site(db, SiteRef('official', official, authority),
                                               scope=CatalogScope((snapshot,))).status == 'conflicting':
        return catalog_row, dict(identity_conflict=True, binding={}, fields={}, observations=[], notices=[])
    packet = _project_records(db, evidence_snapshot, official, catalog_id)
    if packet is None:
        return catalog_row, dict(binding=dict(binding, site_id=site_id), fields={}, observations=[], notices=[],
                                 packet_unavailable=True)
    fields, observations, notices = packet
    if fields.get('site', {}).get('site_id', site_id) != site_id:
        raise InventoryUnavailable('source_geo_evidence_mismatch')
    return catalog_row, dict(binding=dict(binding, site_id=site_id), fields=fields,
                             observations=observations, notices=notices)


def _project_records(db, snapshot, official, catalog_id):
    row = db.execute("""SELECT s.sha256, r.payload, s.metadata->>'digest_contract' FROM evidence.source_records r
        JOIN evidence.source_snapshots s USING(snapshot_id)
        WHERE r.snapshot_id=%s AND r.source_identifier=%s AND r.record_key='review'
          AND r.status='observed' AND s.status='observed' AND s.source_id='redevelopment:review'""",
                     (snapshot, official)).fetchone()
    if not row:
        return None
    sha, fields, digest_contract = row
    observations = [r[0] for r in db.execute("""SELECT payload FROM evidence.source_records
        WHERE snapshot_id=%s AND source_identifier=%s AND record_key LIKE 'observation:%%'
          AND status='observed' ORDER BY record_key""", (snapshot, official)).fetchall()]
    notices = [r[0] for r in db.execute("""SELECT attributes->'review_notice' FROM evidence.official_notices
        WHERE snapshot_id=%s AND attributes->>'official_project_id'=%s ORDER BY notice_key""",
                                     (snapshot, official)).fetchall()]
    contract_rows = db.execute("""SELECT record_key,receipt_no,issuer,publication_date,status,attributes
        FROM evidence.contract_disclosures
        WHERE snapshot_id=%s AND attributes->>'official_project_id'=%s ORDER BY record_key""",
                               (snapshot, official)).fetchall()
    contracts = [row[-1].get('review_observations') for row in contract_rows]
    content = dict(official=official, fields=fields, observations=observations, notices=notices, contracts=contracts)
    if digest_contract == 'reviewed_packet_v2':
        content.update(catalog_id=catalog_id, contracts=[(key, receipt, issuer, day.isoformat() if day else None, status, attrs)
                        for key, receipt, issuer, day, status, attrs in contract_rows])
    elif digest_contract is not None:
        raise InventoryUnavailable('source_geo_evidence_mismatch')
    if digest(content) != sha or snapshot != 'redevelopment:review:' + sha:
        raise InventoryUnavailable('source_geo_evidence_mismatch')
    return fields, observations + [value for contract in contracts for value in contract], notices
