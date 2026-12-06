"""Read-only Atlas access to the pinned R6 research snapshot."""
import hashlib
import importlib.util
import json
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs

ROOT = Path(__file__).resolve().parents[2] / 'experiments' / 'r6-nationwide-catalog'
SPEC = importlib.util.spec_from_file_location('r6_catalog_validate', ROOT / 'validate.py')
R6 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(R6)


@lru_cache(maxsize=1)
def _parse_snapshot(raw):
    records, failures = R6.parse(raw)
    if failures or not records:
        raise ValueError('catalog_integrity_failure')
    return records



def _source_catalog():
    manifest = json.loads((ROOT / 'source_manifest.json').read_text(encoding='utf8'))
    source = next(item for item in manifest if item['file'] == 'molit.csv')
    raw = (ROOT / 'raw/molit.csv').read_bytes()
    if hashlib.sha256(raw).hexdigest() != source['sha256']:
        raise ValueError('catalog_integrity_failure')
    return manifest, source, _parse_snapshot(raw)


@lru_cache(maxsize=1)
def legacy_edition():
    _, source, records = _source_catalog()
    return 'molit:15160169:' + source['sha256'], len(records)


def lookup(catalog_id):
    """Resolve the exact pinned file-catalog row for file-only installations."""
    _, source, records = _source_catalog()
    snapshot, _, ordinal = catalog_id.rpartition(':')
    if snapshot != 'molit:15160169:' + source['sha256']:
        return None
    row = next((item for item in records if item['source_row'] == int(ordinal)), None)
    return dict(raw_fields=row['raw'], reference_date=source['reference_date'], url=source['url']) if row else None


def filter_options(rows):
    provinces, cities, types, stages = set(), set(), set(), set()
    for row in rows:
        province, city, project_type, stage = (value.strip() for value in row)
        if province not in R6.MISSING:
            provinces.add(province)
        if city not in R6.MISSING:
            cities.add((province if province not in R6.MISSING else '', city))
        if project_type not in R6.MISSING:
            types.add(project_type)
        if stage not in R6.MISSING:
            stages.add(stage)
    return {
        'provinces': sorted(provinces),
        'cities': [{'province': province, 'name': city} for province, city in sorted(cities)],
        'types': sorted(types),
        'stages': sorted(stages),
    }


def search(query, *, today=None):
    try:
        params = parse_qs(query, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        raise ValueError('invalid_catalog_query') from None
    allowed = {'q', 'province', 'city', 'type', 'stage', 'page', 'page_size', 'include_filters', 'edition',
               'location', 'review', 'eligible_ids', 'check_ids'}
    limits = {'edition': 200, 'eligible_ids': 10000, 'check_ids': 10000}
    if set(params) - allowed or any(len(v) != 1 or len(v[0]) > limits.get(k, 100) for k, v in params.items()):
        raise ValueError('invalid_catalog_query')
    values = {k: v[0].strip() for k, v in params.items()}
    try:
        page = int(values.get('page', '1'))
        size = int(values.get('page_size', '20'))
        if page < 1 or not 1 <= size <= 100 or values.get('include_filters', '0') not in {'0', '1'}:
            raise ValueError()
        location_filter = values.get('location') or None
        if location_filter and location_filter not in {'located', 'unlocated', 'unknown'}:
            raise ValueError()
        review_filter = values.get('review') or None
        if review_filter and review_filter not in {'eligible', 'catalog', 'unavailable', 'unknown'}:
            raise ValueError()
    except ValueError:
        raise ValueError('invalid_catalog_query') from None
    manifest, source, records = _source_catalog()
    if values.get('edition') and values['edition'] != 'molit:15160169:' + source['sha256']:
        raise ValueError('catalog_edition_unavailable')
    # Client-supplied eligible_ids is a workspace UI filtering hint only, never an authorization decision.
    eligible_set = {item.strip() for item in values.get('eligible_ids', '').split(',') if item.strip()}
    check_set = {item.strip() for item in values.get('check_ids', '').split(',') if item.strip()}
    reviews = R6.load_review_registry(records, manifest=manifest)
    fields = R6.FIELDS
    def matches(record):
        row = record['raw']
        text = values.get('q', '').casefold()
        if text and not any(text in row[f].casefold() for f in fields[:3]):
            return False
        if not all(not values.get(key) or values[key] == row[field].strip() for key, field in
                   [('province', fields[0]), ('city', fields[1]), ('type', fields[4]), ('stage', fields[3])]):
            return False
        if location_filter in ('located', 'unlocated'):
            return False
        cid = f"molit:15160169:{source['sha256']}:{record['source_row']}"
        if review_filter == 'eligible' and cid not in eligible_set:
            return False
        if review_filter == 'catalog' and cid in eligible_set:
            return False
        if review_filter in ('unavailable', 'unknown'):
            return False
        return True
    matched = [r for r in records if matches(r)]
    output = []
    for record in matched[(page-1)*size:page*size]:
        item = R6.catalog_row(record, source)
        item['raw_fields'] = item['raw_fields'].copy()
        review = reviews.get(record['source_row'])
        item['source_row'] = record['source_row']
        item['verification'] = review['status'] if review else 'unverified'
        item['review_basis'] = review['review_basis'] if review else None
        item['review_evidence'] = review['evidence'] if review else None
        household = record['raw'][fields[6]].strip()
        item['households'] = None if household in R6.MISSING else int(household)
        item['coordinates'] = None
        item['legal_site_area'] = None
        if location_filter:
            item['location_state'] = location_filter
        output.append(item)
    reference = date.fromisoformat(source['reference_date'])
    stale = (today or date.today()) > reference + timedelta(days=365)
    response = {'contract_version': 'atlas-r6-catalog-v1', 'mode': 'catalog_only',
            'state': 'stale' if stale else ('ready' if matched else 'empty'),
            'source': source, 'total_snapshot_records': len(records), 'total': len(matched),
            'page': page, 'page_size': size, 'records': output,
            'limitations': ['Historical catalog observations; current status and coverage are unverified.',
                            'Identity-only review does not verify geometry, legal applicability or investment availability.',
                            'Stale means more than 365 days after the reference date; it is not a freshness guarantee.']}
    if values.get('include_filters') == '1':
        response['filter_options'] = filter_options(
            (r['raw'][fields[0]], r['raw'][fields[1]], r['raw'][fields[4]], r['raw'][fields[3]])
            for r in records
        )
    if 'check_ids' in values:
        response['matched_check_ids'] = [
            f"molit:15160169:{source['sha256']}:{r['source_row']}"
            for r in matched
            if f"molit:15160169:{source['sha256']}:{r['source_row']}" in check_set
        ]
    return response
