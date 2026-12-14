"""Geographic reads of the immutable DB-L4 market captures."""
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import date, timedelta
from decimal import Decimal
from math import isfinite
import json
import re
from urllib.parse import parse_qs

from domain.gwangju_jeonnam import active_lookup_pnu, alternate_address, alternate_district, alternate_pnu
from domain.korean_identifiers import canonical_text, validate_pnu
from services.data_adapter.service import digest
from services.review_ui.atlas_parcels import InventoryUnavailable, address_key
from services.review_ui.atlas_projects import ADDRESS_SQL
from services.review_ui.source_geo_postgres import connection, database_mode, parcel_refs
from services.source_geo.edition_refs import EditionRef, scoped_editions
from services.source_geo.site_identity import JURISDICTION_ALIASES

from .analysis import FILTER_KEYS, parse_filters, InvalidComparableSelection
from .housing_review import MIN_COMPLEXES
from .market import candidate_index, distribution, lot_pnu, match_complex, road_name, summary
from .supply import anchor_lot, canonical_name, units

SOURCES = {
    'transactions': 'molit:15126468:detail-capture:9f5bf9f3732954d6ab67f1367bba7076447a6820fe1a13939f1c5fad27b7582f',
    'complexes': 'reb:15106861:87272863d9c2edcd69d1a5319eb5755c288f13e8d0525dafb92c10a54c3cb00d',
    'supply': 'applyhome:15101046:da0722409157619242fb614c145541051e1584aadfd1176f946910c5085d4ae2',
    'housing_models': 'applyhome:15101047:f6a71618eee61414d9cc401f047192ea218f711927396fc5c1786060406d8642',
    'competition': 'applyhome:15098905:competition-capture:5b0a88aa552fdabdc6c586334f94bb9214c4dbdc8c7a98637f84e4f59e080036',
    'occupancy': 'reb:15111714:occupancy:b3067ffb5c27b2e9dcc9fc32d17e6ca5610ce0eb92f42ee9592c6c05e1a7b060',
}
# Legal district labels for the edition's captured districts. Capture pages, not
# these labels, establish coverage. Atlas administrative codes use another system.
DISTRICT_NAMES = {
    '11110': '서울특별시 종로구', '11140': '서울특별시 중구', '11170': '서울특별시 용산구',
    '11200': '서울특별시 성동구', '11230': '서울특별시 동대문구', '11470': '서울특별시 양천구',
    '11530': '서울특별시 구로구', '11545': '서울특별시 금천구', '11560': '서울특별시 영등포구',
    '11590': '서울특별시 동작구', '26110': '부산광역시 중구', '26140': '부산광역시 서구',
    '26170': '부산광역시 동구', '26290': '부산광역시 남구', '30110': '대전광역시 동구',
    '30140': '대전광역시 중구', '41210': '경기도 광명시', '41290': '경기도 과천시',
}
DEALS = {'brokered': '중개거래', 'direct': '직거래'}
PAGE_SIZE = 30
TRANSACTION_PAGE_SIZE = 20
REGIONAL_FILTERS = ('announced_from', 'announced_to', 'move_from', 'move_to')

PARCEL_GEOMETRIES = """
    SELECT p.geom
    FROM unnest(%s::text[],%s::text[]) AS input(pnu,edition)
    JOIN geo.parcels p USING(pnu,edition)
    WHERE NOT public.ST_IsEmpty(p.geom)
"""
SCOPE = 'SELECT public.ST_Collect(geom) AS geom FROM (' + PARCEL_GEOMETRIES + ') AS lots'
POINT = 'SELECT public.ST_Transform(public.ST_SetSRID(public.ST_MakePoint(%s,%s),4326),5186) AS geom'
PARCEL_SCOPE = """
    SELECT p.pnu,p.address
    FROM scope s JOIN geo.parcels p ON public.ST_DWithin(p.geom,s.geom,%s)
    JOIN unnest(%s::text[],%s::text[]) AS selected(region,edition)
        ON selected.edition=p.edition AND selected.region=left(p.pnu,2)
"""
DISTANCES = """
    SELECT p.pnu,public.ST_Distance(public.ST_PointOnSurface(p.geom),s.geom),p.edition
    FROM scope s CROSS JOIN unnest(%s::text[],%s::text[]) AS input(pnu,edition)
    JOIN geo.parcels p USING(pnu,edition)
    WHERE NOT public.ST_IsEmpty(p.geom)
"""
TRANSACTIONS = """
    SELECT page_key,row_ordinal,apt_seq,contract_date,exclusive_area_m2,price_krw,
           district_code,build_year,attributes->'raw'
    FROM market.apartment_transactions
    WHERE snapshot_id=%s AND district_code=ANY(%s) AND contract_date BETWEEN %s AND %s
      AND status='observed' AND cancelled IS FALSE AND exclusive_area_m2 BETWEEN %s AND %s
      AND price_krw>0 AND build_year IS NOT NULL AND attributes->'raw'->>'dealingGbn'=%s
    ORDER BY contract_date DESC,page_key,row_ordinal
"""


def region_name(value):
    parts = (canonical_text(value) or '').split()
    if not 1 <= len(parts) <= 3 or any(not re.fullmatch('[가-힣]{2,15}', p) for p in parts):
        raise ValueError('invalid_market_region')
    province = JURISDICTION_ALIASES.get(parts[0], parts[0])
    if province in JURISDICTION_ALIASES.values():
        return ' '.join([province, *parts[1:]])
    raise ValueError('invalid_market_region')


def address_region(address):
    parts = (address or '').split()
    if len(parts) < 3 or not parts[1].endswith(('시', '군', '구')):
        return None
    tail = 3 if parts[1].endswith('시') and parts[2].endswith('구') else 2
    return ' '.join(parts[:tail])


def parse(query):
    keys = FILTER_KEYS | set(REGIONAL_FILTERS) | {'point', 'pnus', 'region', 'deal', 'page', 'supply_page', 'occupancy_page'}
    params = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=len(keys))
    if set(params) - keys or any(len(v) != 1 or not v[0] or len(v[0]) > 1100 for v in params.values()):
        raise ValueError('invalid_market_query')
    values = {key: v[0] for key, v in params.items()}
    if 'point' in values and 'pnus' in values or not {'point', 'pnus', 'region'} & values.keys():
        raise ValueError('invalid_market_context')
    context = {}
    if 'region' in values:
        context['region'] = region_name(values['region'])
    if 'point' in values:
        point = tuple(map(float, values['point'].split(',')))
        if len(point) != 2 or not all(map(isfinite, point)) or not (124 <= point[0] <= 132 and 32 <= point[1] <= 40):
            raise ValueError('invalid_market_point')
        context['point'] = list(point)
    if 'pnus' in values:
        pnus = values['pnus'].split(',')
        if len(pnus) > 50 or not all(validate_pnu(pnu) for pnu in pnus):
            raise ValueError('invalid_market_parcels')
        context['pnus'] = sorted(set(pnus))
    options = {key: values[key] for key in FILTER_KEYS if key in values}
    if not {'point', 'pnus'} & context.keys():
        options.setdefault('scope', 'district')
        if options['scope'] != 'district':
            raise ValueError('market_radius_requires_location')
    filters = parse_filters(options)
    deal = values.get('deal', 'brokered')
    pages = {}
    for key in ('page', 'supply_page', 'occupancy_page'):
        value = values.get(key, '1')
        if not re.fullmatch(r'[0-9]{1,4}', value) or not int(value):
            raise ValueError('invalid_market_page')
        pages[key] = int(value)
    if deal not in DEALS:
        raise ValueError('invalid_market_deal')
    for lower, upper in (REGIONAL_FILTERS[:2], REGIONAL_FILTERS[2:]):
        for key in (lower, upper):
            if key in values:
                value = values[key]
                if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
                    raise ValueError('invalid_market_period')
                pages[key] = date.fromisoformat(value).isoformat()
        if lower in pages and upper in pages and pages[lower] > pages[upper]:
            raise ValueError('invalid_market_period')
    return context, {**filters, 'deal': deal}, pages


def pinned_sources(db, selection=None):
    selection = SOURCES if selection is None else selection
    rows = db.execute("""SELECT snapshot_id,source_id,sha256,reference_date,acquired_at
        FROM evidence.source_snapshots WHERE snapshot_id=ANY(%s) AND status='observed'""",
        (list(selection.values()),)).fetchall()
    indexed = {row[0]: row[1:] for row in rows}
    result = {}
    for dataset, edition in selection.items():
        row = indexed.get(edition)
        if row is not None and ':'.join(row[:2]) == edition:
            result[dataset] = asdict(EditionRef(dataset, 'pinned_market_capture', edition, edition,
                                               row[1], row[2].isoformat() if row[2] else None,
                                               row[3].isoformat() if row[3] else None))
    return result


def parcel_params(pnus, parcel_regions):
    resolved = {active_lookup_pnu(pnu, parcel_regions) for pnu in pnus}
    supported = [(pnu, parcel_regions[pnu[:2]]) for pnu in sorted(resolved) if pnu[:2] in parcel_regions]
    return tuple(map(list, zip(*supported))) if supported else ([], [])


def spatial_scope(db, context, radius, parcel_regions, district_names):
    regions = {context['region']} if 'region' in context else set()
    districts_by_name = regions | {alias for region in regions if (alias := alternate_address(region))}
    districts = {code for code, name in district_names.items()
                 if any(name == r or name.startswith(r + ' ') for r in districts_by_name)}
    if not ('pnus' in context or 'point' in context):
        return '', (), sorted(districts), sorted(regions), []
    if 'pnus' in context:
        args = parcel_params(context['pnus'], parcel_regions)
        anchors = db.execute("""SELECT pnu,address FROM geo.parcels
            JOIN unnest(%s::text[],%s::text[]) AS input(pnu,edition) USING(pnu,edition)
            WHERE NOT public.ST_IsEmpty(geom)""", args).fetchall()
        found = {pnu for pnu, _ in anchors}
        missing = sorted(pnu for pnu in context['pnus'] if active_lookup_pnu(pnu, parcel_regions) not in found)
        scope = SCOPE
        parts = PARCEL_GEOMETRIES
    else:
        args, scope, missing = tuple(context['point']), POINT, []
        parts = POINT
        anchors = db.execute('WITH scope AS (' + scope + ')' + PARCEL_SCOPE,
                             (*args, 0, list(parcel_regions), list(parcel_regions.values()))).fetchall()
    regions.update(region for _, address in anchors if (region := address_region(address)))
    if radius is None:
        districts.update(pnu[:5] for pnu, _ in anchors)
    else:
        # Search around each component, avoiding a large index window between
        # distant parcels. Actual distances still use the full selected area.
        nearby = db.execute('WITH scope AS (' + parts + ') SELECT DISTINCT left(pnu,5) FROM (' + PARCEL_SCOPE + ') lots',
                            (*args, radius, list(parcel_regions), list(parcel_regions.values()))).fetchall()
        districts = {code for code, in nearby}
    districts |= {alias for code in districts if (alias := alternate_district(code)) in district_names}
    return scope, args, sorted(districts), sorted(regions), missing


def coverage_for(db, edition, districts):
    rows = db.execute("""SELECT payload->>'district',payload->>'contract_month'
        FROM evidence.source_records WHERE snapshot_id=%s AND record_key LIKE 'page:%%'
        AND status='observed' AND payload->>'outcome' IN ('success','empty') GROUP BY 1,2""", (edition,)).fetchall()
    months = defaultdict(set)
    for district, period in rows:
        if district in districts and period and re.fullmatch(r'[0-9]{4}(0[1-9]|1[0-2])', period):
            months[district].add(period)
    return months, max((period for _, period in rows if period), default=None)


def complex_metadata(db, edition, pnus):
    if not edition or not pnus:
        return candidate_index([]), {}
    linked = set(pnus) | {alias for pnu in pnus if (alias := alternate_pnu(pnu))}
    keys = sorted(linked | {pnu[:15] + '0000' for pnu in linked})
    rows = db.execute("""SELECT complex_id,complex_name,pnu,attributes FROM market.apartment_complexes
        WHERE snapshot_id=%s AND provider='REB' AND status='observed' AND pnu=ANY(%s)
          AND attributes->'raw'->>'단지종류'='1'""", (edition, keys)).fetchall()
    candidates, meta = [], {}
    for identifier, name, source_pnu, attrs in rows:
        raw = attrs['raw']
        resolved = attrs.get('address_adjusted_pnu_candidate') or source_pnu
        year = (raw.get('사용승인일') or '')[:4]
        for lookup in dict.fromkeys((resolved, alternate_pnu(resolved))):
            if lookup:
                candidates.append(dict(pnu=lookup, reb_id=identifier,
                                       names={canonical_name(raw.get('단지명_' + field)) for field in ('공시가격','건축물대장','도로명주소')} - {''},
                                       roads=[(raw.get('도로명주소') or '').strip()],
                                       approval_year=int(year) if year.isascii() and year.isdecimal() else None))
        meta[identifier] = dict(name=name, households=units(raw.get('세대수')), building_count=units(raw.get('동수')))
    return candidate_index(candidates), meta


def area_band(area, width=5):
    """Fixed half-open area bands (default 5 m²); no nominal housing-type inference."""
    return int(Decimal(str(area)) // width) * width


def _cohort_summary(items):
    complexes = len({r['transaction_complex_id'] for r in items if r['transaction_complex_id']})
    sufficient = len(items) >= 3
    return dict(state='reference_only' if sufficient else 'insufficient_data',
                transaction_count=len(items), complex_count=complexes,
                sparse_complexes=complexes < MIN_COMPLEXES,
                build_year_range=[min(r['build_year'] for r in items),
                                  max(r['build_year'] for r in items)] if items else None,
                price_krw=distribution([Decimal(r['price_krw']) for r in items]) if sufficient else None,
                krw_per_exclusive_m2=distribution([r['price_per_m2'] for r in items]) if sufficient else None,
                example_observation_ids=[r['id'] for r in items[:5]])


def area_price_breakdown(rows):
    """Use the complete eligible P32 selection before observation pagination."""
    groups = defaultdict(lambda: defaultdict(list))
    for row in rows:
        age = row['day'].year - row['build_year']
        if age < 0:
            continue
        band = area_band(row['exclusive_m2'])
        groups[band]['all'].append(row)
        if age <= 5:
            groups[band]['new'].append(row)
        elif age >= 21:
            groups[band]['old'].append(row)

    output = []
    for band, grouped in sorted(groups.items()):
        old, new = _cohort_summary(grouped['old']), _cohort_summary(grouped['new'])
        a, b = old['krw_per_exclusive_m2'], new['krw_per_exclusive_m2']
        delta = b['median'] - a['median'] if a and b else None
        old_price, new_price = old['price_krw'], new['price_krw']
        total_delta = new_price['median'] - old_price['median'] if old_price and new_price else None
        output.append(dict(area_min_m2=band, area_max_exclusive_m2=band + 5,
                           all_transactions=_cohort_summary(grouped['all']), old=old, new=new,
                           median_difference_krw=total_delta,
                           median_difference_krw_per_m2=delta,
                           median_difference_pct=round(100 * delta / a['median'], 2)
                           if delta is not None and a['median'] else None))
    return output


EXPANDED_BENCHMARK_SPECS = ((5, 10), (10, 5), (10, 15))


def progressive_benchmark_cohorts(rows):
    """Aggregate approved expanded fallback cohorts (L2–L4) from the single transaction query."""
    grouped = {f'{age_max}:{width}': defaultdict(list) for age_max, width in EXPANDED_BENCHMARK_SPECS}
    for row in rows:
        age = row['day'].year - row['build_year']
        if not 0 <= age <= 10:
            continue
        for age_max, width in EXPANDED_BENCHMARK_SPECS:
            if age <= age_max:
                grouped[f'{age_max}:{width}'][area_band(row['exclusive_m2'], width)].append(row)
    return {
        key: {str(band): _cohort_summary(items) for band, items in sorted(bands.items())}
        for key, bands in grouped.items()
    }


def _verified_project_districts(context, regions, district_names):
    """Resolve only the selected project's verified administrative district codes (never adjacent districts)."""
    districts = set()
    by_name = set(regions or ())
    if 'region' in context:
        by_name.add(context['region'])
    by_name |= {alias for region in list(by_name) if (alias := alternate_address(region))}
    for code, name in district_names.items():
        if any(name == r or name.startswith(r + ' ') for r in by_name):
            districts.add(code)
    if not districts:
        for code, name in district_names.items():
            if any(r.startswith(name + ' ') for r in by_name):
                districts.add(code)
    for pnu in context.get('pnus') or ():
        if isinstance(pnu, str) and len(pnu) >= 5 and pnu[:5] in district_names:
            districts.add(pnu[:5])
    districts |= {alias for code in list(districts) if (alias := alternate_district(code)) in district_names}
    return sorted(districts)


def _is_eligible_market_analysis(analysis):
    stats = analysis.get('summary') or {}
    return (
        analysis.get('state') in ('observed', 'partial')
        and int(stats.get('transaction_count') or 0) >= 3
        and int(stats.get('complex_count') or 0) >= MIN_COMPLEXES
    )


def transaction_analysis(db, sources, districts, scope, args, filters, page, *, missing, parcel_regions,
                         include_area_breakdown=False, prefetched=None, capture_rows=None, include_chart_sample=False):
    base = {'state': 'unsupported', 'observations': [], 'complexes': [], 'summary': None, 'period': None,
            'district_months': {}, 'missing_location': None}
    if include_area_breakdown:
        base['area_price_breakdown'] = []
        base['progressive_cohorts'] = {}
    if 'transactions' not in sources:
        return {**base, 'state': 'unavailable'}
    if filters['property_type'] != 'apartment':
        return base
    radius = filters['radius_m']
    if radius is not None and (missing or not scope):
        return {**base, 'state': 'outside_or_missing_parcels'}
    edition = sources['transactions']['edition_id']
    if prefetched is not None and prefetched['edition'] == edition and set(districts) <= prefetched['queried_districts']:
        months = {d: prefetched['months'][d] for d in districts if d in prefetched['months']}
        last = prefetched['last']
        if not last or not months:
            return base
        start, end = prefetched['start'], prefetched['end']
        coverage = {d: sum(start.strftime('%Y%m') <= month <= last for month in months[d]) for d in districts}
        rows = [row for row in prefetched['rows'] if row[6] in months]
    else:
        months, last = coverage_for(db, edition, districts)
        if not last or not months:
            return base
        y, m = int(last[:4]), int(last[4:])
        start_y, start_m = divmod(y * 12 + m - filters['months'], 12)
        end_y, end_m = divmod(y * 12 + m, 12)
        start = date(start_y, start_m + 1, 1)
        end = date(end_y, end_m + 1, 1) - timedelta(days=1)
        coverage = {d: sum(start.strftime('%Y%m') <= month <= last for month in months[d]) for d in districts}
        rows = db.execute(TRANSACTIONS, (edition, sorted(months), start, end, filters['area_min'], filters['area_max'],
                                         DEALS[filters['deal']])).fetchall()
        if capture_rows is not None:
            capture_rows.update(edition=edition, queried_districts=set(districts), months=months,
                                last=last, start=start, end=end, rows=rows)
    # Public copies without a unique contract ID can be indistinguishable.
    # Follow the P32 replay rule and exclude every member of such a group.
    def row_key(row):
        return (*row[3:8], tuple(sorted(row[-1].items())))
    counts = Counter(map(row_key, rows))
    duplicate_count = sum(count for count in counts.values() if count > 1)
    rows = [row for row in rows if counts[row_key(row)] == 1 and
            (filters['age_min'] is None or row[3].year - row[7] >= filters['age_min'])
            and (filters['age_max'] is None or row[3].year - row[7] <= filters['age_max'])]
    pnus = {pnu for row in rows if (pnu := lot_pnu(row[-1]))}
    distances = {}
    if radius is not None and scope:
        distances = {pnu: (dist, ed) for pnu, dist, ed in db.execute(
            'WITH scope AS (' + scope + ')' + DISTANCES,
            (*args, *parcel_params(pnus, parcel_regions))).fetchall() if dist is not None}
    available, unlocated = [], 0
    for key, ordinal, apt, when, area, price, district, year, raw in rows:
        pnu = lot_pnu(raw)
        location_pnu = active_lookup_pnu(pnu, parcel_regions)
        location = distances.get(location_pnu)
        if radius is not None and location is None:
            unlocated += 1
            continue
        if radius is not None and location[0] > radius:
            continue
        row = dict(id=f'{key}:{ordinal}', transaction_complex_id=apt, date=when.isoformat(),
                              price_krw=int(price), exclusive_m2=str(area), price_per_m2=price / area,
                              district=district, build_year=year, pnu=pnu, name=raw.get('aptNm'),
                              road=road_name(raw), day=when, distance_m=round(location[0]) if location else None,
                              parcel_edition=location[1] if location else None)
        if location and location_pnu != pnu:
            row['location_pnu'] = location_pnu
        available.append(row)
    complex_edition = sources.get('complexes', {}).get('edition_id')
    candidates, meta = complex_metadata(db, complex_edition, {r['pnu'] for r in available if r['pnu']})
    for row in available:
        _, row['reb_id'] = match_complex(dict(row, date=row['day'], year=row['build_year']), candidates)
    by_reb = defaultdict(set)
    by_trade = defaultdict(set)
    for row in available:
        if row['reb_id']:
            by_reb[row['reb_id']].add(row['transaction_complex_id'])
            by_trade[row['transaction_complex_id']].add(row['reb_id'])

    metadata = {}
    for row in available:
        reb, key = row['reb_id'], row['transaction_complex_id']
        if reb and (len(by_reb[reb]) != 1 or len(by_trade[key]) != 1):
            row['reb_id'] = reb = None
        data = metadata.setdefault(key, {'name': row['name'], 'distance_m': None, 'reb_ids': set()})
        if reb:
            data['reb_ids'].add(reb)
        distance = row['distance_m']
        if distance is not None and (data['distance_m'] is None or distance < data['distance_m']):
            data['distance_m'] = distance
    included, excluded = set(filters['include']), set(filters['exclude'])
    if (included | excluded) - metadata.keys():
        raise InvalidComparableSelection('market_comparable_selection_out_of_scope')
    selected = [row for row in available if row['transaction_complex_id'] not in excluded
                and (not included or row['transaction_complex_id'] in included)]
    stats = summary(selected, by_verified_complex=False)
    options = summary(available, by_verified_complex=False)['complexes'] if included or excluded else stats['complexes']
    used = {row['id'] for row in stats.pop('complexes')}
    for row in options:
        data = metadata[row['id']]
        ids = data['reb_ids']
        extra = meta.get(next(iter(ids)), {}) if len(ids) == 1 else {}
        row.update(name=data['name'] or extra.get('name'), distance_m=data['distance_m'], selected=row['id'] in used,
                   households=extra.get('households'), building_count=extra.get('building_count'))
    incomplete = any(n < filters['months'] for n in coverage.values()) or bool(unlocated) or bool(duplicate_count)
    state = ('partial' if incomplete else 'empty') if not selected else (
        'sparse' if stats['complex_count'] < MIN_COMPLEXES else 'partial' if incomplete else 'observed')
    chart_sample = []
    if include_chart_sample and selected:
        ordered = sorted(selected, key=lambda row: (Decimal(row['exclusive_m2']), row['day'].year - row['build_year'], row['price_krw'], row['id']))
        count = min(100, len(ordered))
        chart_sample = [dict(id=row['id'], exclusive_m2=row['exclusive_m2'], price_krw=row['price_krw'],
                             name=row['name'], build_year=row['build_year'], date=row['date'])
                        for row in (ordered[round(i * (len(ordered) - 1) / max(1, count - 1))] for i in range(count))]
    observations = [{k: v for k, v in row.items() if k not in ('day', 'road', 'price_per_m2')} |
                    {'krw_per_exclusive_m2': int(round(row['price_per_m2'])),
                     'location_basis': 'reported_cadastral_lot' if radius is not None else 'administrative_region'}
                    for row in selected[(page-1)*TRANSACTION_PAGE_SIZE:page*TRANSACTION_PAGE_SIZE]]
    return {**base, **({'chart_sample': chart_sample} if include_chart_sample else {}),
            **({'area_price_breakdown': area_price_breakdown(selected),
                        'progressive_cohorts': progressive_benchmark_cohorts(selected)} if include_area_breakdown else {}),
            'state': state, 'partial_coverage': incomplete, 'summary': stats,
            'observations': observations, 'complexes': options, 'period': [start.isoformat(), end.isoformat()],
            'district_months': coverage, 'indistinguishable_rows': duplicate_count, 'missing_location': unlocated if radius is not None else None}

def region_patterns(regions):
    patterns = set()
    for region in regions:
        province, _, locality = region.partition(' ')
        labels = {province} | {alias for alias, full in JURISDICTION_ALIASES.items() if full == province}
        for label in labels:
            patterns.add(' '.join(filter(None, (label, locality))) + ' %')
            patterns.add(' '.join(filter(None, (label, locality))))
        if alias := alternate_address(region):
            patterns.update((alias, alias + ' %'))
    return sorted(patterns)


def regional_observations(db, sources, regions, pages):
    def read(dataset, table, address_column, day, controls, sort, page):
        if dataset not in sources:
            return dict(state='unavailable', count=None, rows=[])
        if not regions:
            return dict(state='unsupported', count=None, rows=[])
        # Region words are validated or read from the pinned cadastral address.
        patterns = region_patterns(regions)
        sql = f"""FROM market.{table} t WHERE snapshot_id=%s AND status='observed'
                  AND btrim(regexp_replace(attributes->>'{address_column}', '\\s+', ' ', 'g')) LIKE ANY(%s)"""
        args = [sources[dataset]['edition_id'], patterns]
        for key, operator in zip(controls, ('>=', '<=')):
            if key in pages:
                sql += f' AND {day} {operator} %s'
                args.append(pages[key])
        count, = db.execute('SELECT count(*) ' + sql, args).fetchone()
        rows = db.execute(f'SELECT to_jsonb(t) {sql} ORDER BY {sort} LIMIT %s OFFSET %s',
                          (*args, PAGE_SIZE, (page-1)*PAGE_SIZE)).fetchall()
        # These historical captures are incomplete at district level, including blank addresses.
        return dict(state='partial' if count else 'no_matching_observations', count=count, rows=[row for row, in rows])

    supply = read('supply', 'sale_announcements', '공급위치', 'announcement_date', REGIONAL_FILTERS[:2],
                  'announcement_date DESC NULLS LAST,house_manage_no,pblanc_no', pages['supply_page'])
    raw_announcements = supply.pop('rows')
    keys = [(row['house_manage_no'], row['pblanc_no']) for row in raw_announcements]
    linked = defaultdict(lambda: {'models': [], 'competition': []})
    if keys:
        key_args = list(map(list, zip(*keys)))
        child_specs = (('housing_models', 'housing_models', 'models', 'model_no'),
                       ('competition', 'subscription_competition', 'competition', 'record_key'))
        for dataset, table, key, order in child_specs:
            if dataset not in sources:
                continue
            rows = db.execute(f"""SELECT t.house_manage_no,t.pblanc_no,t.model_no,t.attributes->'normalized'
                FROM unnest(%s::text[],%s::text[]) AS a(house_manage_no,pblanc_no)
                JOIN market.{table} t USING(house_manage_no,pblanc_no)
                WHERE t.snapshot_id=%s AND t.status='observed'
                ORDER BY t.house_manage_no,t.pblanc_no,t.{order}""",
                (*key_args, sources[dataset]['edition_id'])).fetchall()
            for house, notice, model, observed in rows:
                if observed:
                    linked[house, notice][key].append(dict(model=model, **observed))
    supply['rows'] = [dict(house_manage_no=house, pblanc_no=notice, date=row['announcement_date'],
                          name=row['attributes'].get('주택명'), address=row['attributes'].get('공급위치'),
                          units=units(row['attributes'].get('공급규모')),
                          housing_category=row['attributes'].get('주택구분명'),
                          expected_move_month=row['attributes'].get('입주예정월'),
                          **linked[house, notice])
                      for row, (house, notice) in zip(raw_announcements, keys)]
    occupancy = read('occupancy', 'occupancy_records', '주소', 'planned_month', REGIONAL_FILTERS[2:],
                     'planned_month ASC NULLS LAST,source_row', pages['occupancy_page'])
    occupancy['rows'] = [dict(source_row=row['source_row'], planned_month=row['planned_month'],
                             name=row['complex_name'], address=row['attributes'].get('주소'),
                             units=units(row['attributes'].get('세대수')),
                             category=row['attributes'].get('사업유형')) for row in occupancy['rows']]
    return supply, occupancy


def resolve_regional_addresses(db, rows, parcel_regions):
    """Find unique cadastral matches for explicit reported addresses only."""
    signals = []
    for ordinal, row in enumerate(rows):
        raw = row.get('address')
        if not isinstance(raw, str):
            continue
        address = anchor_lot(re.sub(r'\s+일대$', '', raw.strip()))
        if not address:
            continue
        prefix = address.split()[0]
        edition = parcel_regions.get({'서울특별시': '11', '경기도': '41'}.get(prefix))
        if edition:
            key, kind = address_key(address)
            signals.append((ordinal, edition, key[::-1], kind))
    if not signals:
        return {}
    grouped = defaultdict(list)
    for ordinal, edition, pnu, point in db.execute(ADDRESS_SQL, tuple(map(list, zip(*signals)))).fetchall():
        grouped[ordinal].append((pnu, edition, point))
    return {ordinal: group[0][:2] for ordinal, group in grouped.items()
            if len(group) == 1 and group[0][2] is not None and json.loads(group[0][2])['coordinates']}


def annotate_regional(db, rows, scope, args, parcel_regions):
    addresses = resolve_regional_addresses(db, rows, parcel_regions)
    distances = {}
    if addresses:
        pnus, eds = map(list, zip(*sorted(set(addresses.values()))))
        distances = {pnu: dist for pnu, dist, _ in db.execute(
            'WITH scope AS (' + scope + ')' + DISTANCES, (*args, pnus, eds)).fetchall() if dist is not None}
    for ordinal, (pnu, edition) in addresses.items():
        if pnu in distances:
            rows[ordinal].update(address_pnu=pnu, parcel_edition=edition, distance_m=round(distances[pnu]))


def query(context, filters, pages, *, include_regional=True, include_area_breakdown=False, include_chart_sample=False):
    if not database_mode():
        raise InventoryUnavailable('market_database_unavailable')
    with connection() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        active = scoped_editions(db, ('market',)).get('market')
        selected = active[3]['members'] if active else None
        sources = pinned_sources(db, selected) if active else pinned_sources(db)
        if active and sources.keys() != selected.keys():
            raise InventoryUnavailable('market_edition_incomplete')
        district_names = active[3]['districts'] if active else DISTRICT_NAMES
        parcel_regions, parcel_hashes = {}, {}
        try:
            with db.transaction():
                if 'point' in context or 'pnus' in context:
                    refs = parcel_refs(db)
                    parcel_regions = {region: ref.edition_id for region, ref in refs.items()}
                    parcel_hashes = {ref.edition_id: ref.sha256 for ref in refs.values()}
                scope, args, districts, regions, missing = spatial_scope(
                    db, context, filters['radius_m'], parcel_regions, district_names)
        except InventoryUnavailable:
            scope, args, districts, regions, _ = spatial_scope(
                db, {'region': context['region']} if 'region' in context else {}, None, {}, district_names)
            missing = context.get('pnus', [])
        captured = {}
        analysis = transaction_analysis(db, sources, districts, scope, args, filters, pages['page'],
                                        missing=missing, parcel_regions=parcel_regions,
                                        include_area_breakdown=include_area_breakdown, capture_rows=captured, include_chart_sample=include_chart_sample)
        if filters['scope'] == 'district':
            analysis.update(geographic_basis='district', fallback_used=False,
                            effective_scope='district', effective_radius_m=None, fallback_reason=None)
        elif _is_eligible_market_analysis(analysis):
            analysis.update(geographic_basis='radius', fallback_used=False,
                            effective_scope='radius', effective_radius_m=filters['radius_m'], fallback_reason=None)
        elif not filters['include'] and not filters['exclude']:
            p1_state = analysis.get('state') or 'insufficient_radius_evidence'
            project_districts = _verified_project_districts(context, regions, district_names)
            if project_districts:
                district_filters = {**filters, 'scope': 'district', 'radius_m': None}
                district_analysis = transaction_analysis(
                    db, sources, project_districts, '', (), district_filters, pages['page'],
                    missing=[], parcel_regions={}, include_area_breakdown=include_area_breakdown,
                    prefetched=captured if captured else None, include_chart_sample=include_chart_sample,
                )
                if _is_eligible_market_analysis(district_analysis):
                    analysis = district_analysis
                    districts = project_districts
                    analysis.update(geographic_basis='district_fallback', fallback_used=True,
                                    effective_scope='district', effective_radius_m=None,
                                    fallback_reason=p1_state)
                else:
                    d_state = district_analysis.get('state')
                    fb_reason = ('district_transactions_unavailable'
                                 if d_state in ('unsupported', 'unavailable') else 'insufficient_district_evidence')
                    analysis.update(geographic_basis='unavailable', fallback_used=False,
                                    effective_scope='radius', effective_radius_m=filters['radius_m'],
                                    fallback_reason=fb_reason)
            else:
                analysis.update(geographic_basis='unavailable', fallback_used=False,
                                effective_scope='radius', effective_radius_m=filters['radius_m'],
                                fallback_reason='district_identity_unavailable')
        else:
            analysis.update(geographic_basis='radius', fallback_used=False,
                            effective_scope='radius', effective_radius_m=filters['radius_m'], fallback_reason=None)
        if include_regional:
            supply, occupancy = regional_observations(db, sources, regions, pages)
            if scope and filters['radius_m'] is not None and not missing:
                annotate_regional(db, supply['rows'] + occupancy['rows'], scope, args, parcel_regions)
        else:
            supply = occupancy = None
    analysis['sample_version'] = digest([context, filters, districts, sources, analysis['period'],
                                         parcel_hashes if scope else None])
    return dict(context=context, filters=filters, pages=pages, page_size=PAGE_SIZE, transaction_page_size=TRANSACTION_PAGE_SIZE, analysis=analysis,
                districts=districts, regions=regions, missing_pnus=missing, sources=sources,
                parcel_editions=parcel_hashes if scope else {}, supply=supply, occupancy=occupancy)


def dispatch(handler, query_string):
    from services.x1_consumer.sessions import SessionError

    try:
        handler.check_origin()
        result = query(*parse(query_string))
        return handler.respond_atlas_display(200, result)
    except SessionError as exc:
        return handler.respond(exc.status, {'error': exc.code})
    except InvalidComparableSelection:
        return handler.respond(400, {'error': 'market_comparable_selection_out_of_scope'})
    except ValueError:
        return handler.respond(400, {'error': 'invalid_market_query'})
    except InventoryUnavailable:
        return handler.respond(503, {'error': 'market_geographic_unavailable'})
    except ConnectionError:
        return None
