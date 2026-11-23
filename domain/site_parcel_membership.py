
"""Site–parcel evidence contracts shared by file and future database repositories."""
from collections import Counter
from dataclasses import asdict, dataclass
from typing import Literal, Protocol

from services.data_adapter._r3.processing.normalize import pnu

Status = Literal['success', 'failure', 'blocked', 'untested', 'unavailable']
Availability = Literal['available', 'missing', 'incomplete', 'invalid', 'unavailable']


def valid_pnu(value):
    return pnu(value) if isinstance(value, str) and value.isascii() else None


def compare_parcel_sets(inferred, official, *, boundary_version=None, schedule_version=None):
    """Independent schedule is required; a spatial join cannot certify itself."""
    if official is None or not boundary_version or boundary_version != schedule_version:
        return {'state': 'blocked', 'complete': None, 'reason': 'missing_or_mismatched_official_schedule_version'}
    if any(not valid_pnu(v) for v in [*inferred, *official]):
        return {'state': 'invalid', 'complete': None, 'reason': 'invalid_pnu'}
    duplicates = sorted(v for v, n in Counter(official).items() if n > 1)
    actual, expected = set(inferred), set(official)
    missing, extra = sorted(expected - actual), sorted(actual - expected)
    return {'state': 'compared', 'complete': not (duplicates or missing or extra),
            'missing': missing, 'extra': extra, 'official_duplicates': duplicates,
            'boundary_version': boundary_version,
            'limitation': 'set comparison only; partial inclusion and schedule authenticity require independent review'}


@dataclass(frozen=True)
class Fact:
    status: Status
    reason: str


@dataclass(frozen=True)
class Source:
    kind: str
    sha256: str
    version: str
    url: str | None = None


@dataclass(frozen=True)
class Evidence:
    site_id: str
    site_name: str
    pnu: str
    source_version: str
    pnu_identity: Fact
    reference_overlap: Fact
    official_schedule: Fact
    official_boundary: Fact
    provenance: tuple[Source, ...]
    parcel_edition: str | None = None
    schedule_version: str | None = None
    boundary_version: str | None = None
    legacy_candidate: bool = False


@dataclass(frozen=True)
class ParcelSet:
    site_id: str
    source_version: str
    assessment: Fact
    boundary_version: str | None = None
    schedule_version: str | None = None
    inferred: tuple[str, ...] = ()
    official: tuple[str, ...] | None = None


class MembershipRepository(Protocol):
    """Every lookup is read-only. Omitted filters match all evidence editions."""

    mode: Literal['recorded', 'synthetic']

    def evidence(self, *, site_id: str | None = None, pnu: str | None = None,
                 source_version: str | None = None) -> tuple[Evidence, ...]: ...

    def parcel_set(self, site_id: str, source_version: str) -> ParcelSet | None: ...


def _official_membership(row, parcel_edition, versions):
    boundary = row.official_boundary
    if boundary.status != 'success':
        return boundary
    if len(versions) != 1:
        return Fact('blocked', 'conflicting_source_versions')
    if not row.boundary_version or row.boundary_version != row.schedule_version or row.boundary_version != row.source_version:
        return Fact('blocked', 'missing_or_mismatched_official_schedule_version')
    if not parcel_edition or row.parcel_edition != parcel_edition:
        return Fact('blocked', 'parcel_edition_unverified_or_stale')
    if row.pnu_identity.status != 'success' or row.official_schedule.status != 'success':
        return Fact('blocked', 'requires_verified_identity_and_schedule_listing')
    return Fact('success', 'independent_boundary_and_schedule_agree')


class MembershipService:
    def __init__(self, repository: MembershipRepository | None, state: Availability = 'unavailable'):
        self.repository = repository
        self.state = 'available' if repository is not None else state

    def legacy_candidates(self):
        if self.repository is None:
            return {}
        return {row.pnu: row.site_id for row in self.repository.evidence() if row.legacy_candidate}

    def lookup(self, *, site_id=None, pnu=None, source_version=None, parcel_edition=None):
        if self.repository is None:
            return {'state': self.state, 'mode': None, 'relationships': []}
        rows = self.repository.evidence(site_id=site_id, pnu=pnu, source_version=source_version)
        site_rows = {key: self.repository.evidence(site_id=key) for key in {row.site_id for row in rows}}
        versions = {key: {row.source_version for row in records} for key, records in site_rows.items()}
        relationships = []
        for row in rows:
            current_versions = versions[row.site_id]
            official = _official_membership(row, parcel_edition, current_versions)
            parcel_set = self.repository.parcel_set(row.site_id, row.source_version)
            complete = self._complete(parcel_set, site_rows[row.site_id], current_versions)
            item = asdict(row)
            item.update(official_membership=asdict(official), complete_parcel_set=asdict(complete))
            relationships.append(item)
        complete = relationships and all(
            row['complete_parcel_set']['status'] == 'success' for row in relationships
        )
        state = ('available' if complete else 'incomplete') if rows else 'missing'
        return {'state': state, 'mode': self.repository.mode, 'relationships': relationships}

    @staticmethod
    def _complete(parcel_set, rows, versions):
        if parcel_set is None:
            return Fact('untested', 'no_complete_set_assessment')
        if parcel_set.assessment.status != 'success':
            return parcel_set.assessment
        if len(versions) != 1:
            return Fact('blocked', 'conflicting_source_versions')
        if parcel_set.boundary_version != parcel_set.source_version:
            return Fact('blocked', 'missing_or_mismatched_official_schedule_version')
        result = compare_parcel_sets(parcel_set.inferred, parcel_set.official,
                                     boundary_version=parcel_set.boundary_version,
                                     schedule_version=parcel_set.schedule_version)
        if result['state'] == 'blocked':
            return Fact('blocked', result['reason'])
        if result['complete'] is not True:
            return Fact('failure', result.get('reason', 'parcel_sets_differ'))
        if not parcel_set.official:
            return Fact('blocked', 'empty_official_schedule')
        verified = {row.pnu for row in rows
                    if _official_membership(row, row.parcel_edition, versions).status == 'success'}
        if set(parcel_set.official) != verified:
            return Fact('blocked', 'set_requires_independent_parcel_verification')
        return Fact('success', 'complete_same_version_set_verified')
