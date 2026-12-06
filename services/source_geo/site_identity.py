"""Read site identity relationships using a caller-owned Source & Geo connection.

Candidate name signals are retrieval hints and never establish identity.
"""
from collections import defaultdict
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, urlsplit

from domain.korean_identifiers import jurisdiction_key, project_name_keys
from services.data_adapter.service import digest


def project_authority(evidence):
    """Canonical registry namespace, including the retained Seoul crosswalk."""
    authority = evidence.get('official_authority') or evidence.get('authority')
    if authority:
        key = authority.strip().casefold()
        return 'seoul' if key in ('seoul', 'seoul_cleanup', 'seoul-cleanup', 'seoul cleanup municipal project registry') else key
    url = urlsplit(evidence.get('identity_url') or '')
    official = evidence.get('official_project_id')
    if (official and url.scheme == 'https' and url.hostname == 'cleanup.seoul.go.kr'
            and parse_qs(url.query).get('cafeId') == [official]):
        return 'seoul'
    return None


def project_identifiers_conflict(*evidence):
    identifiers = defaultdict(set)
    for item in evidence:
        authority = project_authority(item)
        identifier = item.get('official_project_id')
        if authority and identifier:
            identifiers[authority].add(identifier)
    return any(len(values) > 1 for values in identifiers.values())


# Common province abbreviations retain the administrative hierarchy.
JURISDICTION_ALIASES = {
    '광주특별시': '전남광주통합특별시', '전남광주통합특별시': '전남광주통합특별시',
    '서울': '서울특별시', '서울시': '서울특별시',
    '부산': '부산광역시', '부산시': '부산광역시',
    '대구': '대구광역시', '대구시': '대구광역시',
    '인천': '인천광역시', '인천시': '인천광역시',
    '광주': '광주광역시', '광주시': '광주광역시',
    '대전': '대전광역시', '대전시': '대전광역시',
    '울산': '울산광역시', '울산시': '울산광역시',
    '세종': '세종특별자치시', '세종시': '세종특별자치시',
    '경기': '경기도', '강원': '강원특별자치도', '강원도': '강원특별자치도',
    '충북': '충청북도', '충남': '충청남도',
    '전북': '전북특별자치도', '전라북도': '전북특별자치도',
    '전남': '전라남도', '경북': '경상북도', '경남': '경상남도',
    '제주': '제주특별자치도', '제주도': '제주특별자치도',
}

LEGAL_PROVINCE_CODES = {
    '전남광주통합특별시': '12',
    '서울특별시': '11', '부산광역시': '26', '대구광역시': '27', '인천광역시': '28',
    '광주광역시': '29', '대전광역시': '30', '울산광역시': '31', '세종특별자치시': '36',
    '경기도': '41', '충청북도': '43', '충청남도': '44', '전라남도': '46',
    '경상북도': '47', '경상남도': '48', '제주특별자치도': '50',
    '강원특별자치도': '51', '전북특별자치도': '52',
}


@dataclass(frozen=True)
class SiteRef:
    namespace: Literal['catalog', 'internal', 'official']
    value: str
    authority: str | None = None

    def __post_init__(self):
        if self.namespace not in ('catalog', 'internal', 'official') or not isinstance(self.value, str) or not self.value:
            raise ValueError('invalid_site_ref')
        if self.namespace == 'official' and not self.authority:
            raise ValueError('official_authority_required')
        if self.namespace != 'official' and self.authority is not None:
            raise ValueError('unexpected_authority')


@dataclass(frozen=True)
class CatalogScope:
    editions: tuple[str, ...]

    def __post_init__(self):
        if not self.editions or any(not isinstance(item, str) or not item for item in self.editions):
            raise ValueError('catalog_editions_required')


@dataclass(frozen=True)
class SiteResolution:
    ref: SiteRef
    status: Literal['missing', 'candidate', 'ambiguous', 'conflicting', 'verified']
    links: tuple[dict, ...]
    reason: str | None = None


def resolve_site(db, ref, *, scope):
    return resolve_sites(db, [ref], scope=scope)[0]


def resolve_sites(db, refs, *, scope):
    """Resolve all refs in one query. DB errors propagate to the caller."""
    refs = tuple(refs)
    if not isinstance(scope, CatalogScope) or any(not isinstance(ref, SiteRef) for ref in refs):
        raise ValueError('invalid_identity_query')
    if not refs:
        return ()
    for ref in refs:
        if ref.namespace == 'catalog' and ref.value.rpartition(':')[0] not in scope.editions:
            raise ValueError('catalog_edition_out_of_scope')
    catalog = [ref.value for ref in refs if ref.namespace == 'catalog']
    internal = [ref.value for ref in refs if ref.namespace == 'internal']
    official = [ref.value for ref in refs if ref.namespace == 'official']
    rows = db.execute("""SELECT l.snapshot_id,l.site_key,l.source_key,l.relation_status,
        l.attributes,p.attributes FROM catalog.site_identity_links l
        LEFT JOIN catalog.redevelopment_projects p ON p.snapshot_id=l.snapshot_id
          AND l.source_key=p.snapshot_id || ':' || p.source_row::text
        WHERE l.snapshot_id=ANY(%s) AND (l.source_key=ANY(%s) OR l.site_key=ANY(%s)
          OR l.attributes->>'official_project_id'=ANY(%s))
        ORDER BY l.snapshot_id,l.site_key,l.source_key""",
        (list(scope.editions), catalog, internal, official)).fetchall()
    by_catalog, by_site, by_official = defaultdict(list), defaultdict(list), defaultdict(list)
    for edition, site, source, status, attrs, raw in rows:
        if not isinstance(attrs, dict):
            raise ValueError('invalid_identity_attributes')
        link = dict(edition=edition, site_id=site, catalog_id=source,
                    relation_status=status, evidence=attrs, catalog_raw=raw)
        by_catalog[source].append(link)
        by_site[site].append(link)
        official_id = attrs.get('official_project_id')
        if official_id:
            by_official[official_id].append(link)
    results = []
    resolved = {}
    for ref in refs:
        if ref in resolved:
            results.append(resolved[ref])
            continue
        if ref.namespace == 'catalog':
            links = by_catalog.get(ref.value, ())
        elif ref.namespace == 'internal':
            links = by_site.get(ref.value, ())
        else:
            links = [link for link in by_official.get(ref.value, ())
                     if project_authority(link['evidence']) in (None, ref.authority)]
        verified = [link for link in links if link['relation_status'] == 'reviewed_project_identity']
        authority_unknown = ref.namespace == 'official' and any(
            not project_authority(link['evidence']) for link in verified)
        if any(link['catalog_raw'] is None or not link['evidence'].get('catalog_raw_digest') or
               digest(link['catalog_raw']) != link['evidence']['catalog_raw_digest'] for link in verified):
            raise ValueError('identity_integrity_mismatch')
        # A project may have several IDs, including IDs from one authority.
        # Different reviewed sites for the same lookup require resolution.
        sites = {link['site_id'] for link in verified}
        if len(sites) > 1:
            status, reason = 'conflicting', 'reviewed_links_disagree'
        elif len({link['site_id'] for link in links}) > 1:
            status, reason = 'ambiguous', 'multiple_sites'
        elif verified and not authority_unknown and verified[0]['evidence'].get('official_project_id'):
            status, reason = 'verified', None
        elif links:
            status, reason = 'candidate', 'unreviewed_or_incomplete'
        else:
            status, reason = 'missing', None
        resolved[ref] = SiteResolution(ref, status, tuple(links), reason)
        results.append(resolved[ref])
    return tuple(results)


@dataclass(frozen=True)
class CandidateSignals:
    names: tuple[str, ...]
    jurisdiction: tuple[str | None, ...] | None = None


@dataclass(frozen=True)
class CandidateSet:
    rows: tuple[dict, ...]
    truncated: bool


def build_candidate_index(rows):
    index = defaultdict(list)
    for row in rows:
        for key in {signal.key for signal in project_name_keys(row.get('project_name'))}:
            index[key].append(row)
    return dict(index)


def _jurisdiction(parts):
    if not parts:
        return None
    province = jurisdiction_key(parts[:1], aliases=JURISDICTION_ALIASES)
    lower_levels = jurisdiction_key(parts[1:], aliases={})
    return (province or (None,)) + (lower_levels or (None,) * (len(parts) - 1))


def find_candidates(index, signals, *, limit):
    if not isinstance(signals, CandidateSignals) or type(limit) is not int or limit < 1:
        raise ValueError('invalid_candidate_query')
    found, seen = [], set()
    keys = dict.fromkeys(signal.key for name in signals.names for signal in project_name_keys(name))
    expected = _jurisdiction(signals.jurisdiction)
    for key in keys:
        for row in index.get(key, ()):
            identity = (row.get('snapshot_id'), row.get('source_row'))
            if identity == (None, None):
                identity = id(row)
            if identity in seen:
                continue
            actual = _jurisdiction(row.get('jurisdiction', ()))
            if expected and actual and any(a and b and a != b for a, b in zip(expected, actual)):
                continue
            seen.add(identity)
            found.append(row)
            if len(found) > limit:
                return CandidateSet(tuple(found[:limit]), True)
    return CandidateSet(tuple(found), False)


def candidate_sites(rows, *, signals, limit):
    return find_candidates(build_candidate_index(rows), signals, limit=limit)


def reviewed_catalog_links(db, catalog_id, snapshot):
    """Compatibility lookup for the existing strict project evidence reader."""
    return db.execute("""SELECT site_key,attributes FROM catalog.site_identity_links
        WHERE snapshot_id=%s AND source_key=%s AND relation_status='reviewed_project_identity'""",
        (snapshot, catalog_id)).fetchall()


def reviewed_site_backlinks(db, site_id):
    return db.execute("""SELECT DISTINCT source_key FROM catalog.site_identity_links
        WHERE site_key=%s AND relation_status='reviewed_project_identity'""", (site_id,)).fetchall()


def reviewed_bindings(db, edition):
    return db.execute("""SELECT site_key,source_key FROM catalog.site_identity_links
        WHERE snapshot_id=%s AND relation_status='reviewed_project_identity'""", (edition,)).fetchall()


def pf_site_ids(db, identifier):
    return db.execute("""SELECT DISTINCT l.site_key FROM catalog.site_identity_links l
        JOIN catalog.redevelopment_projects p ON p.snapshot_id=l.snapshot_id
          AND l.source_key=p.snapshot_id || ':' || p.source_row::text
        WHERE l.relation_status='reviewed_project_identity' AND
          (l.site_key=%s OR l.source_key=%s OR l.attributes->>'official_project_id'=%s)""",
        (identifier, identifier, identifier)).fetchall()


def pf_official_links(db, sites):
    rows = db.execute("""SELECT l.site_key,l.attributes->>'official_project_id',l.source_key,
            l.attributes->>'evidence_snapshot',l.attributes->>'catalog_raw_digest',p.attributes,l.attributes,
            ARRAY(SELECT other.attributes FROM catalog.site_identity_links other
                  WHERE other.snapshot_id=l.snapshot_id AND other.site_key<>l.site_key
                    AND other.relation_status='reviewed_project_identity'
                    AND other.attributes->>'official_project_id'=l.attributes->>'official_project_id')
        FROM catalog.site_identity_links l JOIN catalog.redevelopment_projects p
          ON p.snapshot_id=l.snapshot_id AND l.source_key=p.snapshot_id || ':' || p.source_row::text
        JOIN evidence.source_snapshots s ON s.snapshot_id=l.snapshot_id
        WHERE l.relation_status='reviewed_project_identity' AND l.site_key=ANY(%s)
          AND s.status='observed' AND s.source_id='molit:15160169'
          AND NOT EXISTS (
            SELECT 1 FROM catalog.site_identity_links other
            WHERE other.snapshot_id=l.snapshot_id AND other.source_key=l.source_key
              AND other.relation_status='reviewed_project_identity' AND other.site_key<>l.site_key
          )
        ORDER BY l.site_key,l.source_key""", (sites,)).fetchall()
    result = []
    for site, official, catalog, snapshot, raw_digest, raw, attrs, peers in rows:
        authority = project_authority(attrs)
        if raw_digest and digest(raw) == raw_digest and not any(
                project_authority(peer) == authority for peer in peers):
            result.append((site, official, catalog, snapshot, raw_digest))
    return result


def pf_official_sites(db, official):
    return db.execute("""SELECT DISTINCT l.site_key FROM catalog.site_identity_links l
        JOIN catalog.redevelopment_projects p ON p.snapshot_id=l.snapshot_id
          AND l.source_key=p.snapshot_id || ':' || p.source_row::text
        WHERE l.relation_status='reviewed_project_identity'
          AND l.attributes->>'official_project_id'=%s ORDER BY l.site_key""", (official,)).fetchall()
