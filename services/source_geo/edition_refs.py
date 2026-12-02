"""Dataset-specific edition references and immutable document verification.

Callers own connections and transaction isolation. Active pointers are never cached.
"""
from dataclasses import dataclass
from datetime import date, datetime
import hashlib
import re


class EditionError(Exception):
    """A selection or provenance failure, independent of database failures."""


class EditionMissing(EditionError):
    pass


class EditionInvalid(EditionError):
    pass


class IntegrityFailure(EditionError):
    pass


@dataclass(frozen=True)
class EditionRef:
    dataset: str
    scope: str
    edition_id: str
    source_snapshot_id: str | None = None
    sha256: str | None = None
    reference_date: date | None = None
    acquired_at: datetime | None = None
    boundary_edition: str | None = None


@dataclass(frozen=True)
class Active:
    """The approved active planning edition."""


@dataclass(frozen=True)
class Exact:
    edition_id: str


def resolve_planning_edition(db, *, selection):
    if isinstance(selection, Active):
        row = db.execute("""SELECT a.snapshot_id,s.acquired_at,s.metadata->>'boundary_edition'
            FROM geo.planning_active_edition a
            JOIN geo.planning_validated_editions v ON v.snapshot_id=a.snapshot_id
            JOIN evidence.source_snapshots s ON s.snapshot_id=a.snapshot_id WHERE a.singleton""").fetchone()
        if row is None:
            raise EditionMissing('planning_edition_unavailable')
        edition, acquired, boundary = row
    elif isinstance(selection, Exact):
        if not isinstance(selection.edition_id, str) or not selection.edition_id:
            raise EditionInvalid('invalid_planning_edition')
        row = db.execute("""SELECT s.snapshot_id,s.acquired_at,s.metadata->>'boundary_edition',
                v.snapshot_id IS NOT NULL
            FROM evidence.source_snapshots s LEFT JOIN geo.planning_validated_editions v
              ON v.snapshot_id=s.snapshot_id WHERE s.snapshot_id=%s""", (selection.edition_id,)).fetchone()
        if row is None:
            raise EditionMissing('planning_edition_missing')
        edition, acquired, boundary, validated = row
        if not validated:
            raise EditionInvalid('planning_edition_not_validated')
    else:
        raise EditionInvalid('invalid_planning_selection')
    return EditionRef('planning', 'dataset', edition, edition, acquired_at=acquired, boundary_edition=boundary)


def verified_document_row(row, *, source_id, sha256):
    """Validate an already-fetched document row and return its original bytes."""
    if not isinstance(source_id, str) or not source_id or not isinstance(sha256, str) or not re.fullmatch(r'[0-9a-f]{64}', sha256):
        raise EditionInvalid('invalid_document_identity')
    if row is None:
        raise EditionMissing('source_geo_evidence_missing')
    if row[0] != sha256 or not isinstance(row[1], dict) or row[2:] != ('observed', source_id, 'observed', source_id):
        raise IntegrityFailure('source_geo_evidence_mismatch')
    text = row[1].get('text')
    if not isinstance(text, str):
        raise IntegrityFailure('source_geo_evidence_mismatch')
    try:
        raw = text.encode('utf8')
    except UnicodeError:
        raise IntegrityFailure('source_geo_evidence_mismatch') from None
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise IntegrityFailure('source_geo_evidence_mismatch')
    return raw


def read_verified_document(db, *, source_id, sha256):
    row = db.execute('''SELECT s.sha256,r.payload,s.status,r.source_identifier,r.status,s.source_id
        FROM evidence.source_snapshots s JOIN evidence.source_records r ON r.snapshot_id=s.snapshot_id
        WHERE s.snapshot_id=%s AND r.record_key='document' ''', (f'{source_id}:{sha256}',)).fetchone()
    return verified_document_row(row, source_id=source_id, sha256=sha256)


def check_pinned_geo_editions(db, *, layer, expected):
    tables = {'parcel': 'parcel_editions', 'building': 'building_editions'}
    if layer not in tables:
        raise EditionInvalid('invalid_geo_layer')
    rows = db.execute(f'SELECT edition,source_sha256 FROM geo.{tables[layer]} WHERE edition = ANY(%s)',
                      (list(expected),)).fetchall()
    if dict(rows) != expected:
        raise IntegrityFailure('source_geo_edition_mismatch')
