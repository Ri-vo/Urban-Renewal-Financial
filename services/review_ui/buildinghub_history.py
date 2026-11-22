"""Compare saved BuildingHUB pages at the same endpoint and parcel query."""
from datetime import datetime
from decimal import Decimal, localcontext

from services.screening_adapter.ratio_evidence import quantity


OPERATIONS = ('housing_approval', 'housing_building', 'building_permit', 'permit_building')
LOT_KEYS = ('sigunguCd', 'bjdongCd', 'platGbCd', 'bun', 'ji')
PAGE_FIELDS = ('operation', 'endpoint', 'params', 'retrieved_at', 'pagination', 'response_sha256', 'outcome')


def _scope(page):
    return (page['operation'], page['endpoint'],
            {k: v for k, v in page['params'].items() if k not in ('pageNo', 'numOfRows')})


def _complete_rows(pages, scope, *, allowed_parcels=None):
    operation, _, query = scope
    if any(_scope(page) != scope or page['outcome'] not in ('success', 'empty') for page in pages):
        return None
    region, district, lot_type, main, sub = (query.get(key) for key in LOT_KEYS)
    if not (region and district and lot_type in ('0', '1') and main and sub):
        return None
    pnu = region + district + str(int(lot_type) + 1) + main + sub
    allowed_parcels = {pnu} if allowed_parcels is None else allowed_parcels
    first = pages[0]['pagination']
    if not first or first['page_size'] < 1 or first['total'] < 0:
        return None
    total, size = first['total'], first['page_size']
    if len(pages) != max(1, (total + size - 1) // size):
        return None
    indices = set()
    rows = {}
    for page in pages:
        pagination = page['pagination']
        if not pagination:
            return None
        index = pagination['page']
        if (pagination['total'] != total or pagination['page_size'] != size
                or index in indices or not 1 <= index <= len(pages)
                or index != page['params']['pageNo'] or size != page['params']['numOfRows']
                or len(page['records']) != min(size, total - (index - 1) * size)):
            return None
        indices.add(index)
        for row in page['records']:
            key = row['record_id']
            if not key or key in rows or row['pnu'] not in allowed_parcels or row['operation'] != operation:
                return None
            rows[key] = row
    return rows


def _capture_times(pages):
    times = [datetime.fromisoformat(page['retrieved_at']) for page in pages]
    if any(time.utcoffset() is None for time in times):
        raise ValueError('capture_timezone_required')
    return times


def compare_snapshots(before, after, operation, *, expected_query=None, allowed_parcels=None, parent=None):
    """Whole-query differences are available only for complete, ordered captures."""
    captures = [[{key: page.get(key) for key in PAGE_FIELDS} for page in pages] for pages in (before, after)]
    result = dict(operation=operation, captures=captures, counts=None, added=None, removed=None, modified=None,
                  collection_complete=[False, False], raw_date_coverage=None,
                  official_amendment=None, state='unresolved')
    if not before or not after:
        return dict(result, reason='missing_capture')
    try:
        scope = _scope(before[0])
        if (scope != _scope(after[0]) or scope[0] != operation
                or expected_query is not None and scope[2] != expected_query):
            return dict(result, reason='incompatible_query_scope')
        earlier, later = (_complete_rows(pages, scope, allowed_parcels=allowed_parcels)
                          for pages in (before, after))
        result['collection_complete'] = [earlier is not None, later is not None]
        if earlier is None or later is None:
            return dict(result, reason='incomplete_collection')
        if max(_capture_times(before)) >= min(_capture_times(after)):
            return dict(result, reason='capture_order_unverified')
        if parent:
            field, parent_id = parent
            earlier, later = ({key: row for key, row in rows.items()
                              if row['identifiers'].get(field) == parent_id} for rows in (earlier, later))
        raw_coverage = [all('raw_dates' in row for row in rows.values()) for rows in (earlier, later)]
        modified = []
        for key in sorted(earlier.keys() & later.keys()):
            old, new = earlier[key], later[key]
            if old['identifiers'] != new['identifiers']:
                return dict(result, reason='ambiguous_record_identity')
            fields = {}
            if parent:
                for field in ('pnu', 'use', 'reported_zoning'):
                    if old.get(field) != new.get(field):
                        fields[field] = [old.get(field), new.get(field)]
            for field in sorted(old['values'].keys() | new['values'].keys()):
                a, b = (row['values'].get(field) for row in (old, new))
                if quantity(a) != quantity(b):
                    fields[field] = [a, b]
            date_key = 'raw_dates' if 'raw_dates' in old and 'raw_dates' in new else 'dates'
            old_dates, new_dates = (row.get(date_key, {}) for row in (old, new))
            date_fields = (old_dates.keys() | new_dates.keys() if date_key == 'raw_dates'
                           else old_dates.keys() & new_dates.keys())
            for field in sorted(date_fields):
                if old_dates.get(field) != new_dates.get(field):
                    fields[field] = [old_dates.get(field), new_dates.get(field)]
            if fields:
                modified.append(dict(record_id=key, fields=fields))
    except (KeyError, ValueError, TypeError, AttributeError):
        return dict(result, reason='invalid_capture')
    return dict(result, state='observed', reason=None, counts=[len(earlier), len(later)],
                added=sorted(later.keys() - earlier.keys()), removed=sorted(earlier.keys() - later.keys()),
                modified=modified, raw_date_coverage=raw_coverage)


def housing_totals(pages, parent):
    """Aggregate published fields only for a complete single-parent building collection."""
    if not pages:
        return None
    scope = _scope(pages[0])
    rows = _complete_rows(pages, scope)
    if scope[0] != 'housing_building' or not rows or any(
            row['identifiers'].get('mgmHsrgstPk') != parent for row in rows.values()):
        return None
    totals = {}
    for field in ('archArea', 'totArea', 'vlRatEstmTotArea'):
        values = [quantity(row['values'].get(field)) for row in rows.values()]
        with localcontext() as context:
            context.prec = 50
            totals[field] = None if None in values else format(sum(values, Decimal(0)), 'f')
    return totals
