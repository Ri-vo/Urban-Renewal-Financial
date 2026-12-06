"""Candidate evidence from a single PF record or a versioned public crosswalk."""

from collections import defaultdict
import json
import re
import unicodedata

from services.source_geo.pf_ingest import compact
from services.source_geo.site_identity import JURISDICTION_ALIASES

_UNUSABLE = {'blocked_fail_closed', 'mismatch_or_missing'}
_ASSOCIATION = re.compile(
    r'([가-힣a-z0-9-]+?)(도시환경정비|(?:주택)?(?:재개발|재건축)(?:정비)?)사업조합'
)
_ZONE = re.compile(
    r'(?<![가-힣0-9])([가-힣]{2,16}\s*제?\s*[0-9]+(?:[-의][0-9]+)*)'
    r'\s*(?:재정비촉진)?\s*구역(?![0-9a-z]|\s*제?\d+\s*(?:지구|단계|주구))'
)


def _text(value):
    value = re.sub(r'\s+', '', unicodedata.normalize('NFKC', value or '').casefold())
    value = re.sub(r'(?<=[0-9])\.(?=[0-9])', ',', value)
    value = re.sub(r'(?<=[가-힣])제(?=[0-9])', '', value)
    value = re.sub(r'(?<=[0-9])의(?=[0-9])', '-', value)
    value = re.sub(r'(?<=[가-힣])[·ㆍᆞ,](?=[가-힣])', '', value)
    return value


def _stem(value):
    stem = re.sub(r'(?:도시정비형재개발구역|주택재개발정비사업|재건축정비사업|재정비촉진(?:구역)?|촉진구역|촉진|정비구역|구역|재개발|재건축)$', '', _text(value))
    return re.sub(r'(?<=공구)비(?=블럭$)', 'b', stem)


def _catalog_stem(value):
    # Old names and type annotations are metadata; a phase/subdistrict is part of identity.
    name = re.sub(r'\s*\([^()]*\)\s*$', '', value or '')
    stem = _stem(name)
    if len(stem) >= 5 and re.search(r'[가-힣]a$', stem):
        stem = stem[:-1]
    return stem


def _type_matches(kind, catalog_type):
    if '재건축' in kind:
        return '재건축' in catalog_type
    if kind == '도시환경정비':
        return '도시정비' in catalog_type
    return '재개발' in catalog_type


def _jurisdiction(value, provinces):
    tokens = value.split(maxsplit=2)
    if not tokens:
        return None, None
    province = tokens[0]
    province = JURISDICTION_ALIASES.get(province, province)
    if province not in provinces:
        return None, None
    district = tokens[1] if len(tokens) > 1 else ''
    return province, district if district.endswith(('시', '군', '구')) else None


def _same_jurisdiction(explicit, catalog):
    province, district = explicit
    c_province, c_district = catalog
    if province and province != c_province:
        return False
    if not district or district == c_district or _text(district) == _text(c_district):
        return True
    return district.endswith('구') and bool(c_district) and _text(c_district).endswith(_text(district))


def eligible_pf_priors(payload, case, borrower_cases, links):
    """A receipt/line can cover several borrowers. Retain only row-applicable evidence."""
    source_values = {compact(v) for v in (payload.get('source_site'), payload.get('borrower')) if v}
    possible = [case] if case else borrower_cases.get(compact(payload.get('borrower')), ())
    reviewed_evidence = {(item['reference'], item['name'] or payload.get('borrower')) for item in possible}
    candidates, ambiguous = [], False
    for link in links:
        if link['status'] not in ('candidate', 'ambiguous', 'verified'):
            continue
        sources = [item for item in link['evidence'].get('sources', ()) if isinstance(item, dict)]
        applicable = []
        for item in sources:
            source, project = item.get('source'), item.get('source_project')
            if (link['status'] == 'verified' or (source, project) in reviewed_evidence
                    or (source == 'retained_observation' and compact(project) in source_values)):
                applicable.append(item)
        candidates.extend(applicable)
        ambiguous |= link['status'] == 'ambiguous' and bool(applicable) and applicable == sources
    return candidates, ambiguous


class ProjectLabelIndex:
    def __init__(self, catalog):
        self.by_stem = defaultdict(list)
        self.provinces = set()
        for row in catalog:
            if not row.get('project_type'):
                continue
            province, _ = row['jurisdiction']
            self.provinces.add(province)
            pname = row['project_name'] or ''
            if key := _catalog_stem(pname):
                self.by_stem[key].append(row)
                if key.endswith('아파트'):
                    self.by_stem[key.removesuffix('아파트')].append(row)
            for alias in re.findall(r'\(([^()]+)\)', pname):
                if re.search(r'[가-힣]{2,}', alias) and not alias.startswith('舊'):
                    if akey := _stem(alias):
                        self.by_stem[akey].append(row)

    def candidates(self, observation):
        if observation.get('source_status') in _UNUSABLE:
            return ()
        payload = observation.get('observation') or {}
        case = (observation.get('provenance') or {}).get('case') or {}
        projects = [('source_site', payload.get('source_site')), ('retained_case', case.get('name'))]
        jurisdictions = {self._explicit(value) for _, value in projects if value} - {(None, None)}
        borrower = payload.get('borrower')
        result = []
        association = _ASSOCIATION.fullmatch(_text(borrower))
        if association and '소규모' not in association[1]:
            head, kind = association.groups()
            key = _stem(head)
            # Numeric-only catalog names need the district present in the legal association name.
            numeric = re.fullmatch(r'([가-힣]{2,4})([0-9]+-[0-9]+)', key)
            options = list(self.by_stem.get(key, ()))
            if numeric:
                options.extend(row for row in self.by_stem.get(numeric[2], ())
                               if numeric[1] in (row['jurisdiction'][1] or ''))
            if not options:
                options.extend(self._association_variants(key))
            for row in options:
                if _type_matches(kind, row['project_type']) and all(
                    _same_jurisdiction(j, row['jurisdiction']) for j in jurisdictions
                ):
                    result.append((row, 'association_project_label', {'field': 'borrower', 'value': borrower}))
        for field, value in projects:
            if not value or '+' in value:
                continue
            location = self._explicit(value)
            if not all(location):
                continue
            zones = {_stem(token) for token in _ZONE.findall(value)}
            if len(zones) == 1:
                for row in self.by_stem.get(zones.pop(), ()):
                    if _same_jurisdiction(location, row['jurisdiction']):
                        result.append((row, 'jurisdiction_zone_label', {'field': field, 'value': value}))
            elif not result and observation.get('dataset', '').startswith(('opendart:', 'kind:')):
                # Fallback for trust/public-developer contracts where borrower is not a 조합.
                head_raw = value.split(maxsplit=2)[-1] if len(value.split()) >= 3 else value
                head = re.sub(r'(?:장기전세주택|공공임대주택|공공)?(?:주택)?(?:재개발|재건축|도시환경정비|도시정비형)?(?:정비)?사업.*$', '', _text(head_raw))
                head = re.sub(r'재정비촉진지구(?=촉진)', '재정비', head)
                for cand_key in dict.fromkeys(k for k in (_stem(head), _stem(head.removesuffix('아파트'))) if k and len(k) >= 3):
                    for row in self.by_stem.get(cand_key, ()):
                        if _same_jurisdiction(location, row['jurisdiction']):
                            result.append((row, 'jurisdiction_project_label', {'field': field, 'value': value}))
                    if result:
                        break
        return result

    def _association_variants(self, key):
        # Keep numbered phases intact. Try a display-label variant only when the formal stem is absent.
        if key.endswith(('아파트지구', '맨숀아파트', '아파트', '장기전세주택', '공공임대주택')):
            for suffix in ('아파트지구', '맨숀아파트', '장기전세주택', '공공임대주택', '아파트'):
                if key.endswith(suffix):
                    hits = self.by_stem.get(key.removesuffix(suffix), ())
                    if hits:
                        return hits
        if locality := re.fullmatch(r'([가-힣]{2,8})동([0-9]+[a-z]?)', key):
            return self.by_stem.get(''.join(locality.groups()), ())
        if municipal := re.fullmatch(r'([가-힣]{2,8})(주공[0-9,]+단지|원평[0-9]+동)', key):
            return [row for row in self.by_stem.get(municipal[2], ())
                    if municipal[1] in (row['jurisdiction'][1] or '')]
        for prefix in ('광명', '대전', '대구', '부산', '인천', '광주', '울산'):
            if key.startswith(prefix) and len(key) > len(prefix) + 2:
                hits = self.by_stem.get(key.removeprefix(prefix), ())
                if hits:
                    return hits
        return ()

    def _explicit(self, value):
        return _jurisdiction(value, self.provinces)


def workbook_refs(manifest, source_hashes, edition):
    """Reuse the Package F edition-checked OA-22856 row crosswalk."""
    from services.review_ui.atlas_parcels import InventoryUnavailable
    from services.review_ui.atlas_projects import ADDRESS_SOURCE, address_projection
    catalog = next(source for source in manifest if source['file'] == 'molit.csv')
    workbook = next((source for source in manifest if source['file'] == ADDRESS_SOURCE), None)
    if not workbook or source_hashes.get(ADDRESS_SOURCE) != workbook['sha256']:
        return {}
    try:
        projection = address_projection(catalog, workbook)
    except (InventoryUnavailable, OSError):
        return {}
    codes = defaultdict(list)
    for ordinal, (_, code, sheet, workbook_row) in projection.items():
        codes[code].append((f'{edition}:{ordinal}', {
            'source_edition': f"r6:source:{ADDRESS_SOURCE}:{workbook['sha256']}",
            'source_record': f'{sheet}:{workbook_row}', 'source_url': workbook['url'],
            'reference_date': workbook['reference_date'], 'provider_code': code,
        }))
    return {code: entries[0] for code, entries in codes.items() if len(entries) == 1}


def sale_title_ref(catalog):
    """Retain the reviewed dossier's explicit brand-to-project bridge for discovery."""
    from services.source_geo.redevelopment_seed import CATALOG_EDITION, REVIEWED_SEEDS, SALE, retained

    cid = f'{CATALOG_EDITION}:806'
    seed = REVIEWED_SEEDS[cid]
    if not any(r['snapshot_id'] == CATALOG_EDITION and r['source_row'] == 806
               and r['project_name'] == seed[1] and r['jurisdiction'] == ('서울특별시', seed[2])
               and '재개발' in (r.get('project_type') or '') for r in catalog):
        return {}
    path = 'services/review_ui/data/gocheok4_initial_sale_dataset.json'
    try:
        document = json.loads(retained(path, SALE))
    except (ValueError, OSError):
        return {}
    primary = next(item for item in document['sources'] if item['source_id'] == document['site']['source_id'])
    title = primary['title'].removesuffix(' 최초 입주자모집공고')
    return {compact(title + '사업'): (cid, {
        'source_record': primary['source_id'], 'source_path': path, 'source_sha256': SALE,
        'source_url': primary['url'], 'reference_date': primary['reference_date'],
        'project_name': document['site']['name'],
    })}


def _source_location(row):
    return (row.get('provenance') or {}).get('source_location')


def _borrower(row):
    value = (row.get('observation') or {}).get('borrower') or ''
    value = unicodedata.normalize('NFKC', value).strip()
    marker = r'(?:\(주\)|주식회사)'
    return compact(re.sub(rf'^{marker}|{marker}$', '', value))


def _has_project_description(row):
    return bool((row.get('observation') or {}).get('source_site')
                or ((row.get('provenance') or {}).get('case') or {}).get('name'))


def share_reviewed_facility_candidates(results):
    """Share explicit location evidence only within a reviewed facility and the same borrower."""
    facilities = defaultdict(list)
    for row in results:
        if row['dataset'].startswith('pf:') and (row.get('facility_id') or '').startswith('reviewed:'):
            facilities[row['facility_id']].append(row)
    for group in facilities.values():
        if any(row['status'] in ('ambiguous', 'conflicting')
               or (row['status'] == 'missing' and (row['lookup_ref'] or _has_project_description(row))) for row in group):
            continue
        ids = {candidate['catalog_id'] for row in group for candidate in row['candidates']}
        if len(ids) != 1:
            continue
        donors = {}
        for row in sorted(group, key=lambda r: (r['dataset'], r['edition'], r['record_id'])):
            borrower = _borrower(row)
            if row['status'] != 'candidate' or not borrower or not _source_location(row):
                continue
            candidate, = row['candidates']
            if candidate['method'] == 'jurisdiction_zone_label' and any(
                item['field'] == 'source_site' for item in candidate.get('candidate_evidence', ())
            ):
                donors.setdefault(borrower, row)
        for row in group:
            donor = donors.get(_borrower(row))
            if (not donor or row['status'] != 'missing' or row['source_status'] in _UNUSABLE
                    or row['lookup_ref'] or not _source_location(row)):
                continue
            candidate, = donor['candidates']
            row['candidates'] = [dict(candidate, method='reviewed_facility_candidate',
                candidate_evidence=[{
                    'facility_id': row['facility_id'], 'dataset': donor['dataset'],
                    'edition': donor['edition'], 'record_id': donor['record_id'],
                    'source_location': _source_location(donor),
                    'candidate_evidence': candidate['candidate_evidence'],
                }])]
            row['status'] = 'candidate'



def retained_zone_actors(catalog, cases, case_hashes):
    """Read the two independently described Jayang 5 borrowers from the pinned R10-C1 table."""
    from services.source_geo.redevelopment_seed import CATALOG_EDITION

    path = 'experiments/r10-c1/case_matrix.csv'
    digest = '519e9334ee40e4ac167249083126237b8623230e0abaff42aa148ebc4c2a2ff3'
    if case_hashes.get(path) != digest or not any(
        row['snapshot_id'] == CATALOG_EDITION and row['source_row'] == 805
        and row['project_name'] == '자양5재정비촉진' and row['jurisdiction'] == ('서울특별시', '광진구')
        for row in catalog
    ):
        return {}
    candidates = {}
    for case_id in ('C1-C10', 'C1-C10adj'):
        case = cases[case_id]
        borrower = _borrower({'observation': case})
        candidates[borrower] = {
            'catalog_id': f'{CATALOG_EDITION}:805', 'name': '자양5재정비촉진',
            'same_address': False, 'method': 'retained_zone_actor',
            'candidate_evidence': [{'case_id': case_id, 'case': case, 'case_sha256': digest}],
        }
    return candidates


def match_retained_zone_actors(results, actors):
    for row in results:
        if (row['status'] != 'missing' or not row['dataset'].startswith('pf:')
                or row['source_status'] in _UNUSABLE or not _source_location(row)
                or row['lookup_ref'] or _has_project_description(row)):
            continue
        if candidate := actors.get(_borrower(row)):
            row['candidates'] = [candidate]
            row['status'] = 'candidate'
