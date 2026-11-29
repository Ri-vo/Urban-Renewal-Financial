"""Replay local, hashed MOLIT/REB/cadastre observations for the five P32 sites."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date, datetime
from zoneinfo import ZoneInfo
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
from math import isclose
import os
from pathlib import Path
import re
import sys
from xml.etree import ElementTree

from pyproj import Geod
from shapely.geometry import shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from services.market_intelligence.market import (
    candidate_index, distribution, evaluate, match_complex, normalize_transaction, reb_address_lot,
)
from services.market_intelligence.analysis import OBS_FIELDS
from services.market_intelligence.official import exact_json
from services.market_intelligence.housing_price import housing_evidence
from services.market_intelligence.selection import distance_m
from services.market_intelligence.snapshot import write_snapshot
from services.market_intelligence.supply import anchor_lot, canonical_name
from services.review_ui.atlas_address import normalize
from services.review_ui.atlas_indexed_parcels import IndexedParcelInventory
from tools.r3_validation.acquisition.http import capture
from tools.r3_validation.config.env import load_credentials

REFERENCE = ROOT / 'experiments/p32-v-b/reference_cases.json'
CENTERS = {
    'gocheok4': ('1153010600101480001', ('11530', '11545', '11470', '11560', '41210')),
    'sindang10': ('1114016200102360100', ('11140', '11170', '11200', '11110')),
    'cheolsan10_11': ('4121010200101050000', ('41210', '11530', '11545')),
    'yeouido_sibeom': ('1156011000100500000', ('11560', '11590', '11170', '11440')),
    'choryang3': ('2617010100106590000', ('26170', '26110', '26140', '26230')),
}
GEOD = Geod(ellps='WGS84')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cadastral_address(value):
    value = re.sub(r'(?<=\d)-0$', '', normalize(value))
    # Atlas' interactive search also accepts short queries and its lot parser
    # does not recognize legal localities ending in 가. Here the PNU is already exact.
    return anchor_lot(value) or value or None


def xml_rows(path):
    return [{field.tag: (field.text or '').strip() for field in item}
            for item in ElementTree.parse(path).iter('item')]


def reb_name_history(path):
    aliases = defaultdict(set)
    if path:
        with path.open(encoding='cp949', newline='') as stream:
            for row in csv.DictReader(stream):
                year = row['변경년도'].strip()
                before = canonical_name(row['변경전단지명'])
                after = canonical_name(row['변경후단지명'])
                if year.isascii() and year.isdigit() and len(year) == 4 and before and after:
                    aliases[row['단지고유번호'].strip()].add((int(year), before, after))
    return aliases


def reb_complexes(file, districts, *, recover_address_sublot=True, history=None):
    by_id = defaultdict(set)
    records = set()
    history = reb_name_history(history)
    with file.open(encoding='cp949', newline='') as stream:
        for raw in csv.DictReader(stream):
            pnu, identifier = raw['필지고유번호'].strip(), raw['단지고유번호'].strip()
            if (len(pnu) != 19 or not pnu.isascii() or not pnu.isdigit() or
                    pnu[:5] not in districts or not identifier or raw['단지종류'] != '1'):
                continue
            names = tuple(sorted({canonical_name(raw['단지명_' + field])
                                  for field in ('공시가격', '건축물대장', '도로명주소')} - {''}))
            address = raw['주소']
            resolved = reb_address_lot(pnu, address) if recover_address_sublot else pnu
            records.add((resolved, pnu, identifier, names, raw['도로명주소'].strip(),
                         raw['사용승인일'][:4], address))
            by_id[identifier].add(resolved)
    return candidate_index({'pnu': pnu, 'reb_source_pnu': source_pnu, 'reb_id': identifier,
                            'names': names, 'roads': [road], 'name_history': sorted(history[identifier]),
                            'approval_year': int(year) if year.isdigit() else None, 'address': address}
                           for pnu, source_pnu, identifier, names, road, year, address in sorted(records)), by_id


def vworld_features(pnu, folder, live):
    path = folder / f'{pnu}.json'
    if not path.exists() and live:
        key = os.environ.get('VWORLD_API_KEY')
        if key:
            params = {'service': 'data', 'request': 'GetFeature', 'version': '2.0',
                      'data': 'LP_PA_CBND_BUBUN', 'format': 'json', 'crs': 'EPSG:4326',
                      'attrFilter': f'pnu:=:{pnu}', 'size': '10', 'page': '1',
                      'domain': 'http://localhost', 'key': key}
            entry = capture('vworld_cadastral', 'https://api.vworld.kr/req/data', params,
                            'features', path, (key,))
            path.with_suffix('.manifest').write_text(json.dumps(entry), encoding='utf8')
    if not path.exists():
        return []
    try:
        response = json.loads(path.read_text(encoding='utf8')).get('response', {})
    except (ValueError, AttributeError):
        return []
    features = response.get('result', {}).get('featureCollection', {}).get('features', [])
    if response.get('status') != 'OK' or len(features) != 1:
        return []
    feature, = features
    if feature['properties'].get('pnu') != pnu:
        return []
    feature['properties']['source_edition'] = None  # The API does not return a cadastral edition.
    feature['properties']['response_sha256'] = digest(path)
    feature['properties']['source'] = 'vworld_cadastral'
    feature['properties']['address'] = feature['properties'].get('addr')
    return features


def geometries(index, pnus, vworld, live):
    result = {}
    local = sorted(pnu for pnu in pnus if pnu[:2] in ('11', '41'))
    for offset in range(0, len(local), 450):
        batch = local[offset:offset + 450]
        for feature in index.find_parcels(pnus=batch, limit=len(batch)):
            info = feature['properties']
            info['source'] = 'atlas_AL_D002'
            info['response_sha256'] = index.files[info['region']][2]
            result[info['pnu']] = feature
    remote = sorted(pnus - set(local))
    with ThreadPoolExecutor(max_workers=6 if live else 1) as executor:
        captures = executor.map(lambda pnu: vworld_features(pnu, vworld, live), remote)
        for pnu, features in zip(remote, captures):
            if features:
                result[pnu], = features
    return result


def point(geom):
    p = geom.representative_point()
    return p.y, p.x


def spatial(pnus, features):
    if pnus - features.keys():
        return None
    selected = [features[pnu] for pnu in sorted(pnus)]
    shapes = [shape(feature['geometry']) for feature in selected]
    if any(not geom.is_valid or geom.is_empty or geom.geom_type not in ('Polygon', 'MultiPolygon')
           for geom in shapes):
        return None
    merged = unary_union(shapes)
    representative = point(merged)
    return {
        'point_lat_lon': representative,
        'parcels': [{name: f['properties'].get(name) for name in
                     ('pnu', 'address', 'source', 'source_edition', 'response_sha256')} for f in selected],
        'max_parcel_point_offset_m': round(max(distance_m(representative, point(geom)) for geom in shapes)),
        'point_to_boundary_max_m': round(max(distance_m(representative, (lat, lon))
                                            for lon in (merged.bounds[0], merged.bounds[2])
                                            for lat in (merged.bounds[1], merged.bounds[3]))),
    }


def ingest(folder, by_lot):
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf8'))
    received = {}
    for group in manifest['groups']:
        if not group['complete']:
            continue
        key = (group['district'], group['month'])
        if key in received or not group['pages']:
            raise ValueError('MOLIT complete district-month manifest is duplicated or empty')
        received[key] = []
        total = group['pages'][0]['total_count']
        for page_number, page in enumerate(group['pages'], 1):
            params = page['params']
            if (params['LAWD_CD'], params['DEAL_YMD'], int(params['pageNo'])) != (*key, page_number):
                raise ValueError('MOLIT manifest page scope mismatch')
            if page['total_count'] != total:
                raise ValueError('MOLIT district-month total changed across pages')
            path = folder / page['saved_path']
            if digest(path) != page['saved_sha256']:
                raise ValueError('MOLIT saved response digest mismatch')
            items = xml_rows(path)
            if len(items) != page['record_count']:
                raise ValueError('MOLIT row count mismatch')
            received[key].extend(items)
        if len(received[key]) != total:
            raise ValueError('MOLIT district-month capture is incomplete')
    rows = []
    by_identity = defaultdict(set)
    diagnostics = Counter()
    for (district, month), items in received.items():
        # Exact repeated public rows may represent distinct contracts. Preserve counts,
        # but exclude every member of an indistinguishable group from calculated prices.
        duplicates = Counter(tuple(sorted(raw.items())) for raw in items)
        for raw in items:
            row = normalize_transaction(raw)
            if row is None:
                diagnostics['invalid'] += 1
                continue
            if row['district'] != district or f'{row["date"]:%Y%m}' != month:
                raise ValueError('MOLIT scope mismatch')
            if row['cancelled']:
                diagnostics['cancelled'] += 1
                continue
            if duplicates[tuple(sorted(raw.items()))] > 1:
                diagnostics['indistinguishable'] += 1
                continue
            status, reb_id = match_complex(row, by_lot)
            row.update(reb_id=reb_id, match_state=status, raw=raw)
            if reb_id:
                by_identity[row['transaction_complex_id']].add(reb_id)
            rows.append(row)
    reverse = defaultdict(set)
    for identity, ids in by_identity.items():
        for reb_id in ids:
            reverse[reb_id].add(identity)
    for row in rows:
        reb_id = row['reb_id']
        if reb_id and (len(by_identity[row['transaction_complex_id']]) != 1 or len(reverse[reb_id]) != 1):
            row.update(reb_id=None, match_state='many_to_many_identity')
    return rows, received, diagnostics, manifest


def transaction_key(raw):
    return tuple(raw.get(field) for field in (
        'sggCd', 'umdNm', 'jibun', 'aptNm', 'buildYear', 'dealYear', 'dealMonth',
        'dealDay', 'dealAmount', 'excluUseAr', 'floor'))


def reconcile(basic_sources, rows):
    matched = Counter()
    for basic in basic_sources:
        for entry in json.loads((basic / 'manifest.json').read_text(encoding='utf8')):
            path = basic / entry['saved_path']
            if digest(path) != entry['saved_sha256']:
                raise ValueError('basic transaction replay digest mismatch')
            matched.update(transaction_key(raw) for raw in xml_rows(path)
                           if raw.get('cdealType', '') in ('', '-') and raw.get('cdealDay', '') in ('', '-'))
    candidates = Counter(transaction_key(row['raw']) for row in rows)
    audit = []
    for row in sorted(rows, key=lambda r: (r['district'], -r['date'].toordinal(), r['name'])):
        key = transaction_key(row['raw'])
        if (row.get('coordinates') and candidates[key] == matched[key] == 1
                and sum(x['district'] == row['district'] for x in audit) < 10):
            expected = Fraction(int(row['raw']['dealAmount'].replace(',', '')) * 10_000, 1)
            expected /= Fraction(row['raw']['excluUseAr'])
            if not isclose(float(row['price_per_m2']), float(expected), rel_tol=1e-15):
                raise ValueError('independent price arithmetic disagreement')
            audit.append({'district': row['district'], 'attributes': key, 'pnu': row['pnu'],
                          'molit_apt_seq': row['transaction_complex_id'], 'reb_id': row['reb_id'],
                          'arithmetic_krw_per_m2': str(expected)})
    return audit


def eligible_market_rows(rows, anchor, expected, complex_geometry):
    return [row for row in rows if row['district'] in expected and row['pnu'] != anchor
                and not (row['reb_id'] and anchor in {p['pnu'] for p in
                         complex_geometry.get(row['reb_id'], {}).get('parcels', [])})]


def normalized_capture(rows, received, *, anchor, expected, site, scope, complex_geometry):
    district = anchor[:5]
    center = site['point_lat_lon'] if site else None
    eligible = eligible_market_rows(rows, anchor, expected, complex_geometry)
    records, names = [], {}
    for row in eligible:
        distance = distance_m(center, row['coordinates']) if center and row.get('coordinates') else None
        if distance is None and row['district'] != district and not center:
            continue
        for key in (row['reb_id'], row['transaction_complex_id']):
            if key and row['name']:
                names.setdefault(key, row['name'])
        records.append([row['date'].isoformat(), row['district'], str(row['area']),
                        str(row['price_per_m2']), row['year'], row['reb_id'],
                        row['transaction_complex_id'], distance])
    coverage = {key: sorted(month for code, month in received if code == key) for key in expected}
    return {'fields': OBS_FIELDS, 'rows': records, 'complex_names': names,
            'district': district, 'contract_end': '2026-10-31', 'has_anchor': bool(center),
            'districts_by_radius': scope['required_districts_by_radius_m'] if scope else {},
            'district_months': coverage}


def site_market(label, district, expected, site, rows, received, observed, complex_geometry,
                *, scope=None, anchor=None):
    center = site['point_lat_lon'] if site else None
    # The parcel used to locate the development is withheld from the comparison set.
    anchor = anchor or CENTERS[label][0]
    eligible = eligible_market_rows(rows, anchor, expected, complex_geometry)
    if center:
        for row in eligible:
            if row.get('coordinates'):
                s = distance_m(center, row['coordinates'])
                lat, lon = row['coordinates']
                _, _, geodesic = GEOD.inv(center[1], center[0], lon, lat)
                if not isclose(s, geodesic, abs_tol=1, rel_tol=.006):
                    raise ValueError('independent geodesic distance disagreement')
    windows = []
    end = date(2026, 10, 31)
    for months, start in [(6, date(2026, 5, 1)), (12, date(2025, 11, 1)), (24, date(2024, 11, 1))]:
        for name, criteria in [('all', (0, 10000, 1800, 2100)), ('59_to_85_from_2000', (59, 85, 2000, 2100))]:
            for radius, mode in [(None, 'district'), (500, 'radius'), (1000, 'radius'), (1500, 'radius')]:
                if mode == 'radius' and center is None:
                    continue
                required = ((district,) if mode == 'district' else
                            scope['required_districts_by_radius_m'][str(radius)] if scope else expected)
                coverage = {code: sum(code == code2 and f'{start:%Y%m}' <= month <= '202610'
                                      for code2, month in received) for code in required}
                window_rows = [row for row in eligible if row['district'] in required]
                result = evaluate(window_rows, district=district, center=center, radius=radius, start=start,
                                  end=end, snapshot_date=observed, filters=criteria, mode=mode)
                if mode == 'radius':
                    result['cross_district_transactions'] = sum(
                        row['district'] != district and row.get('coordinates') is not None
                        and distance_m(center, row['coordinates']) <= radius and start <= row['date'] <= end
                        and criteria[0] <= row['area'] <= criteria[1] and criteria[2] <= row['year'] <= criteria[3]
                        for row in window_rows)
                    result['geometry_sensitive_complexes'] = sorted({row['reb_id'] for row in window_rows
                        if row.get('coordinates') and start <= row['date'] <= end
                        and criteria[0] <= row['area'] <= criteria[1] and criteria[2] <= row['year'] <= criteria[3]
                        and abs(distance_m(center, row['coordinates']) - radius) <=
                        site['point_to_boundary_max_m'] + complex_geometry[row['reb_id']]['point_to_boundary_max_m']})
                full_month_coverage = all(value == months for value in coverage.values())
                unmatched = sum(row.get('coordinates') is None and start <= row['date'] <= end
                                and criteria[0] <= row['area'] <= criteria[1]
                                and criteria[2] <= row['year'] <= criteria[3] for row in window_rows)
                state = ('insufficient' if result['complex_count'] < 3 else
                         'partial_coverage' if not full_month_coverage or (mode == 'radius' and unmatched)
                         else 'observed')
                windows.append({'months': months, 'start': start.isoformat(), 'end': end.isoformat(),
                                'spatial_scope': mode, 'radius_m': radius, 'filter': name, 'state': state,
                                'included_district_months': coverage,
                                'district_month_coverage': 'complete' if full_month_coverage else 'partial',
                                'unlocated_transactions_in_required_districts': unmatched if radius else None,
                                **result})
    comparable_ids = {entry['id'] for window in windows if window['spatial_scope'] == 'radius'
                      for entry in window['complexes']}
    composition = []
    for window in windows:
        if window['months'] == 24:
            continue
        baseline = next(other for other in windows if other['months'] == 24
                        and other['radius_m'] == window['radius_m'] and other['filter'] == window['filter'])
        short = {entry['id'] for entry in window['complexes']}
        long = {entry['id'] for entry in baseline['complexes']}
        composition.append({'months': window['months'], 'filter': window['filter'],
                            'spatial_scope': window['spatial_scope'], 'radius_m': window['radius_m'],
                            'jaccard_with_24_months': round(len(short & long) / len(short | long), 4)
                            if short or long else None})
    comparables = {}
    for row in eligible:
        key = row['reb_id']
        if key in comparable_ids and row.get('coordinates'):
            entry = comparables.setdefault(key, {
                **complex_geometry[key], 'molit_apt_seq': row['transaction_complex_id'],
                'names_observed': set(), 'reb_source_pnus': set(), 'construction_year': row['year'],
                'distance_m': round(distance_m(center, row['coordinates']), 2),
            })
            entry['names_observed'].add(row['name'])
            entry['reb_source_pnus'].update(row['reb_source_pnus'])
    for entry in comparables.values():
        for field in ('names_observed', 'reb_source_pnus'):
            entry[field] = sorted(entry[field])
    return {'state': 'partial_coverage' if center else 'spatial_unavailable',
            'policy': 'exploratory_explicit_filters', 'site_anchor': site,
            'observed_date': observed.isoformat(), 'historical_availability': 'unknown',
            'transaction_identity': 'public_attributes_no_unique_contract_id',
            'correction_lineage': 'unavailable', 'deduplication': 'indistinguishable_rows_excluded',
            'windows': windows, 'composition': composition, 'comparable_locations': comparables}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--detail', type=Path, required=True)
    parser.add_argument('--reb', type=Path, required=True)
    parser.add_argument('--reb-history', type=Path)
    parser.add_argument('--atlas', type=Path, required=True)
    parser.add_argument('--vworld', type=Path, required=True)
    parser.add_argument('--basic', type=Path, required=True, action='append')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--env-file', type=Path)
    parser.add_argument('--scope', type=Path, help='reviewed anchor district plan')
    parser.add_argument('--housing', type=Path, help='write exploratory site results and offline holdouts')
    parser.add_argument('--housing-review-only', action='store_true', help='skip completed holdout comparisons')
    parser.add_argument('--strict-source-pnu', action='store_true', help='replay the pre-recovery join')
    args = parser.parse_args()
    if args.housing_review_only and not args.housing:
        parser.error('--housing-review-only requires --housing')
    args.vworld.mkdir(parents=True, exist_ok=True)
    if args.env_file:
        load_credentials(args.env_file)
    references = json.loads(REFERENCE.read_text(encoding='utf8'))['sites']
    scope_record = json.loads(args.scope.read_text(encoding='utf8')) if args.scope else {}
    scopes = scope_record.get('sites', {})
    centers = dict(CENTERS)
    if args.housing:
        if not args.housing_review_only:
            from housing_holdout import evaluate_holdouts

        centers.update({label: (scope['anchor_pnu'], scope['required_districts_by_radius_m']['1500'])
                        for label, scope in scopes.items() if label not in centers})
        area_reviews = json.loads(Path(__file__).with_name('site_validation.json').read_text(encoding='utf8'))
    expected_by_site = {
        label: scopes[label]['required_districts_by_radius_m']['1500'] if label in scopes else prior
        for label, (_, prior) in centers.items()
    }
    districts = {district for expected in expected_by_site.values() for district in expected}
    by_lot, by_id = reb_complexes(args.reb, districts, recover_address_sublot=not args.strict_source_pnu,
                                  history=args.reb_history)
    rows, received, diagnostics, manifest = ingest(args.detail, by_lot)
    identifiers = {row['reb_id'] for row in rows if row['reb_id']}
    pnus = {pnu for identity in identifiers for pnu in by_id[identity]}
    pnus.update(pnu for pnu, _ in centers.values())
    features = geometries(IndexedParcelInventory(args.atlas), pnus, args.vworld, bool(args.env_file))
    locations = {identifier: place for identifier in sorted(identifiers)
                 if (place := spatial(by_id[identifier], features))}
    for row in rows:
        if place := locations.get(row['reb_id']):
            lot = next(parcel for parcel in place['parcels'] if parcel['pnu'] == row['pnu'])
            official = {cadastral_address(record['address']) for record in by_lot[row['pnu']]
                        if record['reb_id'] == row['reb_id']}
            if cadastral_address(lot['address']) in official - {None}:
                row['coordinates'] = place['point_lat_lon']
                row['reb_source_pnus'] = sorted({
                    record['reb_source_pnu'] for record in by_lot[row['pnu']]
                    if record['reb_id'] == row['reb_id'] and cadastral_address(record['address']) ==
                    cadastral_address(lot['address'])
                })
                continue
            row['match_state'] = 'cadastral_address_conflict'
        elif row['reb_id']:
            row['match_state'] = 'geometry_unavailable'
    results, normalized = {}, {}
    observed = max(datetime.fromisoformat(page['retrieved_at']).astimezone(ZoneInfo('Asia/Seoul')).date() for group in manifest['groups']
                   if group['complete'] for page in group['pages'])
    validation = {}
    for label, (pnu, _) in centers.items():
        site = spatial({pnu}, features)
        scope = scopes.get(label)
        if site:
            site['basis'] = 'official_notice_lot_anchor_only'
            site['official_site_sources'] = references.get(label, {}).get('urls', [])
            if scope and scope.get('anchor_source_url'):
                site['official_site_sources'] = [*site['official_site_sources'], scope['anchor_source_url']]
            if scope and scope.get('verified_address') and cadastral_address(
                    site['parcels'][0]['address']) != cadastral_address(scope['verified_address']):
                raise ValueError('cadastral address conflicts with the official Site anchor')
            if scope and (pnu != scope['anchor_pnu'] or distance_m(
                    site['point_lat_lon'], scope['center_lat_lon']) > 1):
                raise ValueError('district scope does not match the captured Site anchor')
        results[label] = site_market(label, pnu[:5], expected_by_site[label], site, rows,
                                     received, observed, locations, scope=scope, anchor=pnu)
        if scope:
            results[label]['district_scope_provenance'] = {
                'url': scope_record['source_url'], 'layer': scope_record['layer'],
                'observed_date': scope_record['observed_date'], 'scope_sha256': digest(args.scope),
                'basis': scope_record['basis'],
            }
        results[label]['source'] = {'molit': '15126468', 'capture_manifest_sha256': digest(args.detail / 'manifest.json'),
                                    'reb': '15106861', 'reb_edition': '2026-08-31',
                                    'reb_sha256': digest(args.reb)}
        if args.reb_history:
            results[label]['source']['reb_name_history'] = {
                'dataset': '15106867', 'edition': '2026-08-31',
                'sha256': digest(args.reb_history),
            }
        if args.housing:
            area_evidence = area_reviews[label]['target_areas']
            scope_rows = [row for row in rows if row['district'] in expected_by_site[label]]
            evidence, spatial_rows = housing_evidence(
                area_evidence['models'] or {}, area_evidence, scope_rows, results[label],
                site['point_lat_lon'] if site else None, pnu, date(2026, 10, 31),
            )
            results[label]['exploratory_housing_prices'] = evidence
            normalized[label] = normalized_capture(
                scope_rows, received, anchor=pnu, expected=expected_by_site[label],
                site=site, scope=scope, complex_geometry=locations,
            )
            if not args.housing_review_only:
                validation[label] = evaluate_holdouts(spatial_rows)
    if args.housing:
        for label in area_reviews.keys() - results.keys():
            area = area_reviews[label]['target_areas']
            unavailable, _ = housing_evidence(area['models'] or {}, area, [],
                                              {'windows': [], 'comparable_locations': {}},
                                              None, '', date(2026, 10, 31))
            results[label] = {'state': 'spatial_unavailable', 'windows': [],
                              'exploratory_housing_prices': unavailable}
    if args.housing and not args.housing_review_only:
        write_snapshot(args.housing, {'train_through': '2026-07-31', 'test_through': '2026-10-31',
                                     'sites': validation})
    reconciliation = reconcile(args.basic, rows)
    selection_bias = {}
    for district in sorted({row['district'] for row in rows}):
        district_rows = [row for row in rows if row['district'] == district]
        subsets = {
            'all': district_rows,
            '59_to_85_from_2000': [row for row in district_rows
                                   if 59 <= row['area'] <= 85 and row['year'] >= 2000],
        }
        selection_bias[district] = {}
        for label, subset in subsets.items():
            groups = {'all': subset, 'located': [row for row in subset if row.get('coordinates')],
                      'unlocated': [row for row in subset if not row.get('coordinates')]}
            selection_bias[district][label] = {
                name: {'count': len(group), 'prices': distribution([row['price_per_m2'] for row in group])}
                for name, group in groups.items()
            }
    report = {'sites': results, 'normalized_observations': normalized, 'selection_bias': selection_bias,
              'address_sublot_spatial_rows': sum(any(pnu != row['pnu'] for pnu in row.get('reb_source_pnus', []))
                                                 for row in rows), 'diagnostics': dict(diagnostics),
              'match_rows': dict(Counter(row['match_state'] for row in rows)),
              'spatially_linked_rows': sum('coordinates' in row for row in rows),
              'district_months': len(received), 'source_rows': sum(map(len, received.values())),
              'basic_reconciliation': reconciliation}
    write_snapshot(args.output, json.loads(json.dumps(report, default=exact_json)))
    print(json.dumps({key: value for key, value in report.items()
                      if key not in ('sites', 'basic_reconciliation', 'selection_bias')}, ensure_ascii=False))
    print('Unique public signatures across MOLIT editions + official spatial joins:', len(reconciliation))


if __name__ == '__main__':
    main()
