"""Prepare conservative PF site bindings from retained R10 cases and the official catalog."""
import csv
import json
import re
from collections import defaultdict

from services.data_adapter.service import digest
from .pf_ingest import TRACKS, compact

PARCEL = re.compile(r'([가-힣0-9]+(?:동|리|가)(?:[0-9]+가)?)\s*(산\s*)?(\d+)(?:\s*-\s*(\d+))?(?![\d-])')


def names(*values):
    return {compact(s) for value in values if value
            for s in (value, *re.split(r'[()]', value))
            if len(compact(s)) >= 6}


def zone_names(values, district=None):
    """Recognize numbered Korean statutory zone labels for candidate discovery."""
    keys = set()
    for value in values:
        if not value:
            continue
        for text in (value, *re.split(r'[()]', value)):
            text = compact(text)
            for pattern in (
                r'([가-힣]{2,16}[0-9]+구역)제?([0-9]+)지구',
                r'([가-힣]{2,16}?)(?:제)?([0-9]+[a-z]?)구역',
            ):
                match = re.search(pattern, text)
                if match:
                    label = ''.join(match.groups())
                    keys.add(label)
                    if district and district.endswith('구') and label.startswith(district[:-1]):
                        if not label[len(district) - 1:].startswith('로'):
                            keys.add(label[len(district) - 1:])
                    break
            if re.fullmatch(r'[가-힣]{2,16}제?[0-9]+[a-z]?', text):
                keys.add(re.sub(r'제(?=[0-9])', '', text))
    return keys


def parcels(*values):
    return {(compact(locality), bool(mountain), int(main), int(sub or 0))
            for value in values if value for locality, mountain, main, sub in PARCEL.findall(value)}


def retained_cases(root):
    result = {}
    borrowers = defaultdict(list)
    for track in TRACKS:
        with (root / track / 'case_matrix.csv').open(encoding='utf-8-sig', newline='') as file:
            for row in csv.DictReader(file):
                case = {
                    'name': row.get('site_name') or row.get('candidate'),
                    'borrower': row.get('borrower') or row.get('borrower_id'),
                    'reference': f"experiments/{track}/case_matrix.csv:{row.get('case_id') or row.get('slot')}",
                }
                if row.get('case_id'):
                    result[row['case_id']] = case
                if case['borrower'] and case['name']:
                    borrowers[compact(case['borrower'])].append(case)
    return result, borrowers


def catalog_rows(db):
    return db.execute("""SELECT p.snapshot_id,p.source_row,p.district,p.project_name,p.attributes,
        l.site_key,l.attributes FROM catalog.redevelopment_projects p
        JOIN evidence.source_snapshots s ON s.snapshot_id=p.snapshot_id
          AND s.source_id='molit:15160169' AND s.status='observed'
        LEFT JOIN catalog.site_identity_links l ON l.snapshot_id=p.snapshot_id
          AND l.source_key=p.snapshot_id || ':' || p.source_row::text
          AND l.relation_status='reviewed_project_identity'
        WHERE p.project_name IS NOT NULL""").fetchall()


def prepare(root, batches, catalog):
    cases, borrowers = retained_cases(root)
    by_name = defaultdict(list)
    by_zone = defaultdict(list)
    districts = set()
    for edition, ordinal, district, name, attrs, site, link in catalog:
        address = [v for k, v in attrs.items() if isinstance(v, str) and
                   (('주소' in k or '위치' in k or '소재지' in k) or k in ('address', 'lot_address'))]
        official = link.get('official_project_id') if link else None
        reviewed = bool(official and link.get('catalog_raw_digest') == digest(attrs))
        item = (f'{edition}:{ordinal}', district, name, address, site, official, reviewed)
        if district:
            districts.add(district)
        for normalized in names(name):
            by_name[normalized].append(item)
        for zone in zone_names((name,)):
            by_zone[zone].append(item)
    prepared = defaultdict(dict)
    for _, receipt, _, _, rows in batches:
        for row in rows:
            location = row.get('source_location')
            if not location or row.get('verification_status') in ('blocked_fail_closed', 'mismatch_or_missing'):
                continue
            case = cases.get(row.get('case_id'))
            possible = [case] if case else borrowers.get(compact(row.get('borrower')), ())
            if not possible:
                possible = ({'name': row.get('source_site'), 'borrower': row.get('borrower'),
                             'reference': 'retained_observation'},)
            for case in possible:
                source = case['name'] or row.get('borrower')
                if not source:
                    continue
                source_values = (source, row.get('source_site'), row.get('borrower'))
                source_names = names(*source_values)
                address = parcels(source, row.get('source_site'))
                mentioned_districts = {district for district in districts
                                       if any(district in value for value in source_values if value)}
                zone_keys = zone_names(source_values)
                for district in mentioned_districts:
                    zone_keys.update(zone_names(source_values, district))
                matches = [(entry, 'exact_name') for name in source_names for entry in by_name[name]]
                matches.extend((entry, 'numbered_zone') for zone in zone_keys for entry in by_zone[zone]
                               if not mentioned_districts or entry[1] in mentioned_districts)
                for entry, method in matches:
                    catalog_id, district, label, official_address, site, official, reviewed = entry
                    same_address = bool(address & parcels(*official_address))
                    same_district = district in mentioned_districts
                    corroborated = bool(reviewed and same_address and same_district and method == 'exact_name')
                    record = dict(catalog_id=catalog_id, site_id=site, official_project_id=official,
                                  catalog_name=label, source=case['reference'], match=method,
                                  source_project=source, same_parcel=same_address,
                                  source_mentions_district=same_district)
                    prepared[receipt, location][json.dumps(record, sort_keys=True)] = (record, corroborated)
    result = {}
    for location, entries in sorted(prepared.items()):
        records = [r for r, _ in sorted(entries.values(), key=lambda entry: json.dumps(entry[0], sort_keys=True))]
        matches = {(r['site_id'], r['official_project_id']) for r, supported in entries.values() if supported}
        candidates = {r['site_id'] or r['catalog_id'] for r in records}
        if len(matches) == 1:
            site, official = next(iter(matches))
            result[location] = {'official_project_id': official, 'evidence': {
                'method': 'exact_project_name_district_and_parcel', 'site_id': site, 'sources': records}}
        else:
            result[location] = {
                'status': 'ambiguous' if len(matches) > 1 or len(candidates) > 1 else 'candidate',
                'evidence': {'method': 'catalog_candidate', 'sources': records,
                             'candidates': sorted(candidates)},
            }
    return result
