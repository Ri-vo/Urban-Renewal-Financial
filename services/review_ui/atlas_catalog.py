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
    if failures or len(records) != 1566:
        raise ValueError('catalog_integrity_failure')
    return records


def search(query, *, today=None):
    try:
        params = parse_qs(query, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        raise ValueError('invalid_catalog_query') from None
    allowed = {'q', 'province', 'city', 'type', 'stage', 'page', 'page_size'}
    if set(params) - allowed or any(len(v) != 1 or len(v[0]) > 100 for v in params.values()):
        raise ValueError('invalid_catalog_query')
    values = {k: v[0].strip() for k, v in params.items()}
    try:
        page = int(values.get('page', '1'))
        size = int(values.get('page_size', '20'))
        if page < 1 or not 1 <= size <= 100:
            raise ValueError()
    except ValueError:
        raise ValueError('invalid_catalog_query') from None
    manifest = json.loads((ROOT / 'source_manifest.json').read_text(encoding='utf8'))
    source = next(s for s in manifest if s['file'] == 'molit.csv')
    raw = (ROOT / 'raw/molit.csv').read_bytes()
    if hashlib.sha256(raw).hexdigest() != source['sha256']:
        raise ValueError('catalog_integrity_failure')
    records = _parse_snapshot(raw)
    reviews = R6.load_review_registry(records, manifest=manifest)
    fields = R6.FIELDS
    def matches(record):
        row = record['raw']
        text = values.get('q', '').casefold()
        if text and not any(text in row[f].casefold() for f in fields[:3]):
            return False
        return all(not values.get(key) or values[key] == row[field].strip() for key, field in
                   [('province', fields[0]), ('city', fields[1]), ('type', fields[4]), ('stage', fields[3])])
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
        output.append(item)
    reference = date.fromisoformat(source['reference_date'])
    stale = (today or date.today()) > reference + timedelta(days=365)
    return {'contract_version': 'atlas-r6-catalog-v1', 'mode': 'catalog_only',
            'state': 'stale' if stale else ('ready' if matched else 'empty'),
            'source': source, 'total_snapshot_records': len(records), 'total': len(matched),
            'page': page, 'page_size': size, 'records': output,
            'limitations': ['Historical catalog observations; current status and coverage are unverified.',
                            'Identity-only review does not verify geometry, legal applicability or investment availability.',
                            'Stale means more than 365 days after the reference date; it is not a freshness guarantee.']}
