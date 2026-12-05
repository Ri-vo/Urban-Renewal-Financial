"""Bounded on-demand BuildingHUB observations for exact cadastral lots."""
from collections import OrderedDict
from copy import deepcopy
from datetime import date
from importlib.util import module_from_spec, spec_from_file_location
import hashlib
import json
import os
from pathlib import Path
import re
from threading import Lock
from time import monotonic

from domain.korean_identifiers import validate_pnu

from .atlas_parcels import InventoryUnavailable
from .source_geo_postgres import connection, database_mode

PATH = Path(__file__).resolve().parents[2] / 'experiments/r8-legal-api/buildinghub.py'
spec = spec_from_file_location('_urf_buildinghub', PATH)
hub = module_from_spec(spec)
spec.loader.exec_module(hub)
OPERATIONS = frozenset(('register_title', 'register_recap', 'register_floor',
    'housing_approval', 'housing_building', 'building_permit', 'permit_building'))
MAX_PARCELS = 5
PAGE_LIMIT = 2
CACHE_LIMIT = 256
SUCCESS_TTL = 86400
FAILURE_TTL = 60
_cache = OrderedDict()
_last_refresh = {}
_lock = Lock()


def valid_pnu(value):
    return validate_pnu(value) is not None


def observed_record(row, today):
    row = deepcopy(row)
    approval = row.get('dates', {}).get('useAprDay')
    age = None
    if approval and row.get('entity') == 'register' and row.get('level') == 'building':
        try:
            day = date.fromisoformat(approval)
            if day <= today:
                age = today.year - day.year - ((today.month, today.day) < (day.month, day.day))
        except ValueError:
            pass
    row['building_age_years'] = age
    row['observation_kind'] = ('existing_approved' if row.get('entity') == 'register' and row.get('level') == 'building' and age is not None
                               else 'register_approval_unknown' if row.get('entity') == 'register' and row.get('level') == 'building'
                               else 'register_non_building_grain' if row.get('entity') == 'register'
                               else 'permit_or_approval_not_existing_building')
    return row


def acquire_one(pnu, operation, refresh=False):
    cache_key = (pnu, operation)
    with _lock:
        now = monotonic()
        item = _cache.get(cache_key)
        recently_refreshed = refresh and now - _last_refresh.get(cache_key, float('-inf')) < 30
        if item and item[0] > now and (not refresh or recently_refreshed):
            _cache.move_to_end(cache_key)
            return {**deepcopy(item[1]), 'cache': 'hit'}
        if refresh:
            _last_refresh[cache_key] = now
        key = os.environ.get('DATA_GO_KR_SERVICE_KEY')
        pages = []
        for page in range(1, PAGE_LIMIT + 1):
            event, rows = hub.probe(operation, (pnu[:5], pnu[5:10]), (pnu[11:15], pnu[15:]),
                                    key, page=page, page_limit=PAGE_LIMIT,
                                    lot_type=str(int(pnu[10]) - 1))
            pages.append((event, rows))
            paging = event.get('pagination') or {}
            if event['outcome'] != 'success' or page * paging.get('page_size', 0) >= paging.get('total', 0):
                break
        records = {}
        returned_rows = 0
        off_parcel = 0
        for event, rows in pages:
            returned_rows += len(rows)
            for row in rows:
                if row.get('pnu') == pnu:
                    floor = row.get('floor_reference') or {}
                    record_id = row.get('record_id')
                    if operation == 'register_floor' and record_id:
                        record_id = (record_id, floor.get('flrGbCd'), floor.get('flrNo'))
                    identity = (record_id, row['provenance']['row_sha256'])
                    records[identity] = row
                else:
                    off_parcel += 1
        ids = [key[0] for key in records]
        last = pages[-1][0]
        paging = last.get('pagination') or {}
        totals = {event['pagination']['total'] for event, _ in pages if event.get('pagination')}
        complete = (all(event['outcome'] in ('success', 'empty') for event, _ in pages)
                    and bool(paging) and paging['page'] * paging['page_size'] >= paging['total']
                    and len(totals) == 1 and returned_rows == paging['total'] and off_parcel == 0)
        conflict = None in ids or len(set(ids)) != len(ids)
        result = {'pnu': pnu, 'operation': operation, 'outcomes': [event['outcome'] for event, _ in pages],
                  'complete': complete, 'conflicting_records': conflict, 'off_parcel_records': off_parcel,
                  'pages': [event for event, _ in pages], 'records': list(records.values())}
        ttl = SUCCESS_TTL if complete and not conflict else FAILURE_TTL
        _cache[cache_key] = (now + ttl, result)
        _cache.move_to_end(cache_key)
        while len(_cache) > CACHE_LIMIT:
            evicted, _ = _cache.popitem(last=False)
            _last_refresh.pop(evicted, None)
        return {**deepcopy(result), 'cache': 'miss'}


def recorded(pnus, operation=None):
    """Previously ingested records retain snapshot provenance and are not treated as a complete query."""
    try:
        if not database_mode():
            return [], 'not_configured'
        with connection() as db:
            rows = db.execute('''SELECT b.snapshot_id,b.pnu,b.operation,b.attributes
                FROM evidence.building_registry b JOIN evidence.source_snapshots s USING(snapshot_id)
                WHERE b.pnu=ANY(%s) AND b.operation=ANY(%s) AND b.status='observed' AND s.status='observed'
                ORDER BY b.snapshot_id,b.pnu,b.operation,b.record_id LIMIT 1001''',
                (pnus, [operation] if operation else sorted(OPERATIONS))).fetchall()
        return ([{'snapshot_id': snapshot, 'pnu': pnu, **attrs, **({'operation': op} if operation is None else {})}
                 for snapshot, pnu, op, attrs in rows[:1000]],
                'truncated' if len(rows) > 1000 else 'available')
    except InventoryUnavailable:
        return [], 'unavailable'


def recorded_observation(item, operation, today):
    """Older ingested records have a smaller schema than the live normalizer."""
    original = item.get('record') or {}
    row = deepcopy(original)
    _, entity, level, _ = hub.OPS[operation]
    row.setdefault('entity', entity)
    row.setdefault('level', level)
    row.setdefault('pnu', item['pnu'])
    row.setdefault('record_id', None)
    row.setdefault('use', None)
    row.setdefault('values', {})
    row.setdefault('dates', {})
    row.setdefault('provenance', {
        'endpoint': hub.BASE + hub.OPS[operation][0],
        'retrieved_at': item.get('retrieved_at'),
        'row_sha256': hashlib.sha256(json.dumps(original, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
        'row_hash_kind': 'retained_normalized_record',
        'response_sha256': item.get('page_response_sha256'),
    })
    item['record'] = observed_record(row, today)
    return item


def query(body, today=None):
    if not isinstance(body, dict) or set(body) - {'pnus', 'operation', 'refresh'}:
        raise ValueError('invalid_buildinghub_request')
    pnus, operation, refresh = body.get('pnus'), body.get('operation', 'register_title'), body.get('refresh', False)
    if (not isinstance(pnus, list) or not 1 <= len(pnus) <= MAX_PARCELS
            or any(not valid_pnu(pnu) for pnu in pnus) or not isinstance(operation, str)
            or operation not in OPERATIONS or type(refresh) is not bool):
        raise ValueError('invalid_buildinghub_request')
    pnus = sorted(set(pnus))
    results = [acquire_one(pnu, operation, refresh) for pnu in pnus]
    today = today or date.today()
    for result in results:
        result['records'] = [observed_record(row, today) for row in result['records']]
    saved, saved_state = recorded(pnus, operation)
    saved = [recorded_observation(item, operation, today) for item in saved if isinstance(item.get('record'), dict)]
    return {'operation': operation, 'results': results, 'recorded_evidence': saved,
            'recorded_evidence_state': saved_state,
            'recorded_evidence_scope': 'individual_observations_not_complete_query',
            'page_limit': PAGE_LIMIT, 'cache_scope': 'process_memory', 'age_as_of': today.isoformat()}
