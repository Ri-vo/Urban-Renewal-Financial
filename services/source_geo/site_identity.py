"""Read site identity relationships using a caller-owned Source & Geo connection.

Candidate name signals are retrieval hints and never establish identity.
"""
from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from domain.korean_identifiers import jurisdiction_key, project_name_keys
from services.data_adapter.service import digest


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
    results = []
    for ref in refs:
        links = []
        for edition, site, source, status, attrs, raw in rows:
            if not isinstance(attrs, dict):
                raise ValueError('invalid_identity_attributes')
            matched = (ref.namespace == 'catalog' and source == ref.value or
                       ref.namespace == 'internal' and site == ref.value or
                       ref.namespace == 'official' and attrs.get('official_project_id') == ref.value
                       and attrs.get('official_authority') in (None, ref.authority))
            if not matched:
                continue
            links.append(dict(edition=edition, site_id=site, catalog_id=source,
                              relation_status=status, evidence=attrs, catalog_raw=raw))
        verified = [link for link in links if link['relation_status'] == 'reviewed_project_identity']
        authority_unknown = ref.namespace == 'official' and any(
            not link['evidence'].get('official_authority') for link in verified)
        if any(link['catalog_raw'] is None or not link['evidence'].get('catalog_raw_digest') or
               digest(link['catalog_raw']) != link['evidence']['catalog_raw_digest'] for link in verified):
            raise ValueError('identity_integrity_mismatch')
        pairs = {(link['site_id'], link['evidence'].get('official_project_id')) for link in verified}
        per_edition = defaultdict(set)
        for link in verified:
            per_edition[link['edition']].add((link['site_id'], link['catalog_id'], link['evidence'].get('official_project_id')))
        if any(len(items) > 1 for items in per_edition.values()) or len(pairs) > 1:
            status, reason = 'conflicting', 'reviewed_links_disagree'
        elif len({link['site_id'] for link in links}) > 1:
            status, reason = 'ambiguous', 'multiple_sites'
        elif verified and not authority_unknown and verified[0]['evidence'].get('official_project_id'):
            status, reason = 'verified', None
        elif links:
            status, reason = 'candidate', 'unreviewed_or_incomplete'
        else:
            status, reason = 'missing', None
        results.append(SiteResolution(ref, status, tuple(links), reason))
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


def find_candidates(index, signals, *, limit):
    if not isinstance(signals, CandidateSignals) or type(limit) is not int or limit < 1:
        raise ValueError('invalid_candidate_query')
    found, seen = [], set()
    keys = dict.fromkeys(signal.key for name in signals.names for signal in project_name_keys(name))
    expected = jurisdiction_key(signals.jurisdiction, aliases={}) if signals.jurisdiction else None
    for key in keys:
        for row in index.get(key, ()):
            identity = (row.get('snapshot_id'), row.get('source_row'))
            if identity == (None, None):
                identity = id(row)
            if identity in seen:
                continue
            actual = jurisdiction_key(row.get('jurisdiction', ()), aliases={})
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


def reviewed_bindings(db):
    return db.execute("""SELECT site_key,source_key FROM catalog.site_identity_links
        WHERE relation_status='reviewed_project_identity'""").fetchall()


def pf_site_ids(db, identifier):
    return db.execute("""SELECT DISTINCT l.site_key FROM catalog.site_identity_links l
        JOIN catalog.redevelopment_projects p ON p.snapshot_id=l.snapshot_id
          AND l.source_key=p.snapshot_id || ':' || p.source_row::text
        WHERE l.relation_status='reviewed_project_identity' AND
          (l.site_key=%s OR l.source_key=%s OR l.attributes->>'official_project_id'=%s)""",
        (identifier, identifier, identifier)).fetchall()


def pf_official_links(db, sites):
    return db.execute("""SELECT DISTINCT l.site_key, l.attributes->>'official_project_id'
        FROM catalog.site_identity_links l JOIN catalog.redevelopment_projects p
          ON p.snapshot_id=l.snapshot_id AND l.source_key=p.snapshot_id || ':' || p.source_row::text
        WHERE l.relation_status='reviewed_project_identity' AND l.site_key=ANY(%s) ORDER BY 1, 2""",
        (sites,)).fetchall()


def pf_official_sites(db, official):
    return db.execute("""SELECT DISTINCT l.site_key FROM catalog.site_identity_links l
        JOIN catalog.redevelopment_projects p ON p.snapshot_id=l.snapshot_id
          AND l.source_key=p.snapshot_id || ':' || p.source_row::text
        WHERE l.relation_status='reviewed_project_identity'
          AND l.attributes->>'official_project_id'=%s ORDER BY l.site_key""", (official,)).fetchall()
