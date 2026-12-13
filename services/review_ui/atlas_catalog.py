"""Read-only Atlas access to the pinned R6 research snapshot."""
import hashlib
import importlib.util
import json
import re
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs

STAGE_GROUPS = (
    ('before_designation', '예정·사전 단계'),
    ('zone_designated', '정비구역 단계'),
    ('committee', '추진위원회 단계'),
    ('association', '조합설립 단계'),
    ('trustee_or_public', '신탁·공공시행 단계'),
    ('project_approval', '사업시행 단계'),
    ('management_disposal', '관리처분·이주 단계'),
    ('under_construction', '착공·시공 단계'),
    ('completed', '준공·완료 단계'),
    ('other', '기타·미확인'),
)
STAGE_GROUP_IDS = frozenset(group_id for group_id, _ in STAGE_GROUPS)
_MISSING_STAGE_TOKENS = frozenset({'', '-', '미정', '미상', '해당없음', '없음', 'n/a', 'N/A', 'null'})


def normalize_stage_group(value):
    """Map raw source stage strings into construction-opportunity lifecycle categories."""
    raw = (value or '').strip()
    if raw in _MISSING_STAGE_TOKENS:
        return 'other'
    cleaned = re.sub(r'^\s*\d+\s*[).:\-]?\s*', '', raw)
    compact = re.sub(r'\s+', '', cleaned)
    if not compact or compact in _MISSING_STAGE_TOKENS:
        return 'other'
    if any(token in compact for token in ('해제', '취소', '중단', '실효')):
        return 'other'
    if any(token in compact for token in ('준공', '사용승인', '이전고시', '조합해산', '해산', '청산', '사업완료', '입주완료')):
        return 'completed'
    if any(token in compact for token in ('착공', '공사중', '시공중')):
        return 'under_construction'
    if any(token in compact for token in ('관리처분', '이주', '철거')):
        return 'management_disposal'
    if any(token in compact for token in ('사업시행자', '시행자지정', '신탁', '사업대행', '공공시행', '지정개발자')):
        return 'trustee_or_public'
    if any(token in compact for token in ('사업시행', '건축심의', '통합심의')):
        return 'project_approval'
    if any(token in compact for token in ('조합설립', '조합인가', '창립총회')):
        return 'association'
    if '추진위' in compact:
        return 'committee'
    if any(token in compact for token in ('정비구역', '촉진구역', '촉진지구', '구역지정', '정비계획결정', '지구지정')):
        return 'zone_designated'
    if any(token in compact for token in ('예정구역', '후보지', '안전진단', '정비계획입안', '정비계획수립', '사전검토', '신속통합', '모아타운')):
        return 'before_designation'
    return 'other'


def parse_stage_groups(raw_value):
    if not raw_value:
        return []
    groups = []
    for item in raw_value.split(','):
        token = item.strip()
        if not token:
            continue
        if token not in STAGE_GROUP_IDS:
            raise ValueError('invalid_catalog_query')
        if token not in groups:
            groups.append(token)
    return groups


PROJECT_TYPE_GROUPS = (
    ('redevelopment', '재개발'),
    ('reconstruction', '재건축'),
    ('residential_env', '주거환경개선'),
    ('small_scale', '소규모정비'),
    ('urban_env', '도시환경정비'),
)
PROJECT_TYPE_GROUP_IDS = frozenset(group_id for group_id, _ in PROJECT_TYPE_GROUPS)
PROJECT_TYPE_GROUP_ALIASES = {
    '재개발': 'redevelopment',
    '재개발사업': 'redevelopment',
    '주택재개발': 'redevelopment',
    '주택재개발사업': 'redevelopment',
    'redevelopment': 'redevelopment',
    '재건축': 'reconstruction',
    '재건축사업': 'reconstruction',
    '주택재건축': 'reconstruction',
    '주택재건축사업': 'reconstruction',
    'reconstruction': 'reconstruction',
    '주거환경개선': 'residential_env',
    '주거환경개선사업': 'residential_env',
    '주거환경관리': 'residential_env',
    'residential_env': 'residential_env',
    '소규모재건축': 'small_scale',
    '소규모재개발': 'small_scale',
    '소규모정비': 'small_scale',
    '소규모주택정비': 'small_scale',
    '가로주택정비': 'small_scale',
    '가로주택정비사업': 'small_scale',
    'small_scale': 'small_scale',
    '도시환경정비': 'urban_env',
    '도시환경정비사업': 'urban_env',
    'urban_env': 'urban_env',
}


def normalize_project_type_group(value):
    """Map raw national/regional project-type strings into canonical redevelopment groups."""
    raw = (value or '').strip()
    if not raw or raw in _MISSING_STAGE_TOKENS:
        return None
    cleaned = re.sub(r'^\s*\d+\s*[).:\-]?\s*', '', raw)
    compact = re.sub(r'\s+', '', cleaned)
    if not compact:
        return None
    if any(token in compact for token in ('소규모', '가로주택', '자율주택')):
        return 'small_scale'
    if '도시환경' in compact:
        return 'urban_env'
    if '주거환경' in compact:
        return 'residential_env'
    if '재건축' in compact:
        return 'reconstruction'
    if '재개발' in compact:
        return 'redevelopment'
    return None


def parse_project_type_groups(raw_value):
    if not raw_value:
        return []
    groups = []
    for item in raw_value.split(','):
        token = item.strip()
        if not token:
            continue
        if token not in PROJECT_TYPE_GROUP_IDS:
            raise ValueError('invalid_catalog_query')
        if token not in groups:
            groups.append(token)
    return groups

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
    provinces, cities, types, stages, observed_groups = set(), set(), set(), set(), set()
    for row in rows:
        province, city, project_type, stage = ((value or '').strip() for value in row)
        if province not in R6.MISSING:
            provinces.add(province)
        if city not in R6.MISSING:
            cities.add((province if province not in R6.MISSING else '', city))
        if project_type not in R6.MISSING:
            types.add(project_type)
        if stage not in R6.MISSING:
            stages.add(stage)
        observed_groups.add(normalize_stage_group(stage))
    return {
        'provinces': sorted(provinces),
        'cities': [{'province': province, 'name': city} for province, city in sorted(cities)],
        'types': sorted(types),
        'stages': sorted(stages),
        'stage_groups': [{'id': gid, 'label': label} for gid, label in STAGE_GROUPS if gid in observed_groups],
    }


HOUSEHOLD_SORTS = frozenset({'default', 'households_desc', 'households_asc'})


def interpret_catalog_households(national_households, regional_payloads=None):
    """Interpret planned households by reusing existing national and regional contracts.

    Preserves observed, assumed, missing, and conflicting distinctions without
    introducing an independent AX-specific normalization.
    """
    from .project_review import regional_assumptions

    observed_sources = []
    assumed_sources = []
    conflicting_sources = []
    if type(national_households) is int and national_households > 0:
        observed_sources.append(dict(source='national', value=national_households, semantic='planned_households'))
    for payload in regional_payloads or ():
        if not isinstance(payload, dict):
            continue
        fields = payload.get('fields') or {}
        hh_field = fields.get('households') if isinstance(fields, dict) else None
        assumed = regional_assumptions(payload) if isinstance(hh_field, dict) else {}
        if 'total_units' in assumed:
            observed_sources.append(dict(
                source='regional',
                record_id=payload.get('record_id'),
                value=assumed['total_units']['value'],
                semantic=hh_field.get('semantic'),
                evidence_id=assumed['total_units']['evidence_id'],
            ))
        elif isinstance(hh_field, dict):
            status = hh_field.get('status')
            if status == 'assumed':
                assumed_sources.append(dict(
                    source='regional',
                    record_id=payload.get('record_id'),
                    value=hh_field.get('value'),
                    semantic=hh_field.get('semantic'),
                ))
            elif status == 'conflicting':
                conflicting_sources.append(dict(
                    source='regional',
                    record_id=payload.get('record_id'),
                    value=hh_field.get('value'),
                    semantic=hh_field.get('semantic'),
                ))
    distinct_observed = sorted({item['value'] for item in observed_sources})
    if len(distinct_observed) > 1 or conflicting_sources:
        return dict(
            status='conflicting',
            value=None,
            conflict_values=distinct_observed,
            sources=observed_sources + conflicting_sources,
        )
    if len(distinct_observed) == 1:
        return dict(
            status='observed',
            value=distinct_observed[0],
            sources=observed_sources,
        )
    if assumed_sources:
        return dict(
            status='assumed',
            value=None,
            sources=assumed_sources,
        )
    return dict(status='missing', value=None, sources=[])


def parse_household_query(values):
    min_raw = values.get('min_households') or ''
    max_raw = values.get('max_households') or ''
    sort_raw = values.get('sort') or 'default'
    if sort_raw not in HOUSEHOLD_SORTS:
        raise ValueError('invalid_catalog_query')
    min_val = int(min_raw) if min_raw else None
    max_val = int(max_raw) if max_raw else None
    if (min_val is not None and min_val < 0) or (max_val is not None and max_val < 0):
        raise ValueError('invalid_catalog_query')
    if min_val is not None and max_val is not None and min_val > max_val:
        raise ValueError('invalid_catalog_query')
    return min_val, max_val, sort_raw


def household_matches_range(evidence, min_households, max_households):
    if min_households is None and max_households is None:
        return True
    if not isinstance(evidence, dict) or evidence.get('status') != 'observed':
        return False
    value = evidence.get('value')
    if type(value) is not int:
        return False
    if min_households is not None and value < min_households:
        return False
    if max_households is not None and value > max_households:
        return False
    return True


def search(query, *, today=None):
    try:
        params = parse_qs(query, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        raise ValueError('invalid_catalog_query') from None
    allowed = {'q', 'province', 'city', 'type', 'type_groups', 'stage', 'stage_groups', 'page', 'page_size',
               'include_filters', 'edition', 'location', 'review', 'eligible_ids', 'check_ids',
               'min_households', 'max_households', 'sort'}
    limits = {'edition': 200, 'stage_groups': 300, 'type_groups': 200, 'eligible_ids': 10000, 'check_ids': 10000}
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
        stage_groups = set(parse_stage_groups(values.get('stage_groups')))
        type_groups = set(parse_project_type_groups(values.get('type_groups')))
        min_households, max_households, sort_mode = parse_household_query(values)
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
        text = ' '.join(values.get('q', '').split()).casefold()
        if text:
            combined_region = ' '.join(part for part in (row[fields[0]].strip(), row[fields[1]].strip()) if part)
            haystacks = (row[fields[0]], row[fields[1]], combined_region, row[fields[2]], row[fields[4]])
            if not any(text in value.casefold() for value in haystacks):
                return False
        if not all(not values.get(key) or values[key] == row[field].strip() for key, field in
                   [('province', fields[0]), ('city', fields[1]), ('type', fields[4]), ('stage', fields[3])]):
            return False
        if stage_groups and normalize_stage_group(row[fields[3]]) not in stage_groups:
            return False
        if type_groups and normalize_project_type_group(row[fields[4]]) not in type_groups:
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
    def household_info(record):
        raw_hh = record['raw'][fields[6]].strip()
        nat_hh = None if raw_hh in R6.MISSING else int(raw_hh)
        return interpret_catalog_households(nat_hh)

    matched_pairs = []
    for record in records:
        if not matches(record):
            continue
        hh_ev = household_info(record)
        if not household_matches_range(hh_ev, min_households, max_households):
            continue
        matched_pairs.append((record, hh_ev))
    if sort_mode == 'households_desc':
        matched_pairs.sort(key=lambda pair: (
            0 if pair[1]['status'] == 'observed' else 1,
            -(pair[1]['value'] or 0),
            pair[0]['source_row'],
        ))
    elif sort_mode == 'households_asc':
        matched_pairs.sort(key=lambda pair: (
            0 if pair[1]['status'] == 'observed' else 1,
            pair[1]['value'] or 0,
            pair[0]['source_row'],
        ))
    matched = [pair[0] for pair in matched_pairs]
    output = []
    for record, hh_ev in matched_pairs[(page-1)*size:page*size]:
        item = R6.catalog_row(record, source)
        item['raw_fields'] = item['raw_fields'].copy()
        review = reviews.get(record['source_row'])
        raw_hh = record['raw'][fields[6]].strip()
        nat_hh = None if raw_hh in R6.MISSING else int(raw_hh)
        item['source_row'] = record['source_row']
        item['verification'] = review['status'] if review else 'unverified'
        item['review_basis'] = review['review_basis'] if review else None
        item['review_evidence'] = review['evidence'] if review else None
        item['households'] = nat_hh
        item['household_evidence'] = hh_ev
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
