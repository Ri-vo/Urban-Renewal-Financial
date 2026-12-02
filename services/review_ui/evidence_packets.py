"""Pinned reviewed evidence packets for DB-L5-A; no live acquisition."""
import json

from services.source_geo.edition_refs import (EditionError, read_verified_document, verified_document_row)

from .atlas_parcels import InventoryUnavailable
from .source_geo_postgres import connection

R6_MANIFEST = ('r6:manifest', 'b455331897003d17a100360d7bb417cee976725b139df14a808c777255375a2d')
R6_REVIEW = ('r6:review', 'f441c4d32bf964f06a4a678eb8639aeb3bb19262082495799ccb83b14013e4b4')
HUB_BASELINE = ('buildinghub:baseline', 'a8a1c85697662ebd952908d4b489e5eeceedd8a174846d761f61c3ffb4870f19')
HUB_CURRENT = ('buildinghub:gocheok4', '7cfb6f919c161bf02a19072e8661ae3845fa834638a8d6698c1d920599d29d59')
R3_MANIFEST = ('building-registry:r3-manifest', '0f1b4230a33808b942cf36e36e5ad2e032fa3fb249b43dcdbdb3fba63d48d53b')
R3_BODY = ('building-registry:r3-body', '879da34cd3730ac32354702656481452b524c49f2931079e6e497d06e7798497')


def packet_text(db, identity):
    try:
        return read_verified_document(db, source_id=identity[0], sha256=identity[1]).decode('utf8')
    except EditionError as error:
        raise InventoryUnavailable(str(error)) from None


def _checked_packet_text(row, identity):
    try:
        return verified_document_row(row, source_id=identity[0], sha256=identity[1]).decode('utf8')
    except EditionError as error:
        raise InventoryUnavailable(str(error)) from None


def packet(db, identity):
    try:
        return json.loads(packet_text(db, identity))
    except (ValueError, TypeError):
        raise InventoryUnavailable('source_geo_evidence_mismatch') from None


def packet_batch(db, identities):
    expected = {f'{source}:{digest}': (source, digest) for source, digest in identities}
    rows = db.execute('''SELECT s.snapshot_id,s.sha256,r.payload,s.status,r.source_identifier,r.status,s.source_id
        FROM evidence.source_snapshots s JOIN evidence.source_records r ON r.snapshot_id=s.snapshot_id
        WHERE s.snapshot_id=ANY(%s) AND r.record_key='document' ''', (list(expected),)).fetchall()
    documents = {}
    for sid, *row in rows:
        identity = expected[sid]
        if identity in documents:
            raise InventoryUnavailable('source_geo_evidence_mismatch')
        try:
            documents[identity] = json.loads(_checked_packet_text(tuple(row), identity))
        except (ValueError, TypeError):
            raise InventoryUnavailable('source_geo_evidence_mismatch') from None
    if len(documents) != len(expected):
        raise InventoryUnavailable('source_geo_evidence_missing')
    return documents


def r6_packets(db):
    manifest, registry = packet(db, R6_MANIFEST), packet(db, R6_REVIEW)
    names = {'molit.csv'} | {entry['evidence']['source_file'] for entry in registry['reviews']}
    selected = []
    for source in manifest:
        name = source['file']
        if name in names:
            source_id = 'molit:15160169' if name == 'molit.csv' else 'r6:source:' + name
            selected.append((name, source_id, source['sha256']))
    ids = [f'{source_id}:{digest}' for _, source_id, digest in selected]
    rows = db.execute('SELECT snapshot_id,source_id,sha256 FROM evidence.source_snapshots WHERE snapshot_id=ANY(%s)',
                      (ids,)).fetchall()
    indexed = {(sid, source_id): sha for sid, source_id, sha in rows}
    source_hashes = {}
    for name, source_id, expected in selected:
        actual = indexed.get((f'{source_id}:{expected}', source_id))
        if actual != expected:
            raise InventoryUnavailable('source_geo_evidence_missing')
        source_hashes[name] = actual
    if set(source_hashes) != names:
        raise InventoryUnavailable('source_geo_evidence_missing')
    return manifest, registry, source_hashes


def buildinghub_captures():
    """Return the original page packets only when current rows agree with them."""
    with connection() as db:
        baseline, current = packet(db, HUB_BASELINE), packet(db, HUB_CURRENT)
        sid = ':'.join(HUB_CURRENT)
        rows = db.execute('''SELECT operation,record_id,pnu,status,attributes
                             FROM evidence.building_registry WHERE snapshot_id=%s''', (sid,)).fetchall()
    actual = {(op, rid): (pnu, status, attrs) for op, rid, pnu, status, attrs in rows}
    expected = {}
    for page in current['pages']:
        for record in page['records']:
            key = (record['operation'], record['record_id'])
            if key in expected:
                raise InventoryUnavailable('building_registry_mismatch')
            expected[key] = (record.get('pnu'), 'observed', {'record': record,
                'page_response_sha256': page['response_sha256'], 'retrieved_at': page['retrieved_at']})
    if actual != expected:
        raise InventoryUnavailable('building_registry_mismatch')
    return baseline, current


def recorded_building_capture():
    with connection() as db:
        manifest = packet(db, R3_MANIFEST)
        body = packet_text(db, R3_BODY).encode('utf8')
    matches = [e for e in manifest if e.get('source') == 'building-gocheok-dong' and e.get('kind') == 'rest']
    if len(matches) != 1 or matches[0].get('saved_sha256') != R3_BODY[1]:
        raise InventoryUnavailable('building_registry_mismatch')
    return matches[0], body


R3_LOCAL_MANIFEST = ('r3:localhost-manifest', 'dbd3ba96e0921dcd9c7f70d34165d64b6fd7161e04972267e43bfcc8b27d7f44')
R3_PLANNING = {
    'zones': ('zone', ('r3:planning-zone', '4dab3ac00e0189190765c61f34bdc6816fbfa1f087089c0078995b8fdb460a91')),
    'land_use': ('land-use', ('r3:planning-land-use', '91f187f302989e5e5e544bccc8796b63e665296f30d0b56bebdf272915598d53')),
}


def recorded_planning_capture(source):
    name, identity = R3_PLANNING[source]
    with connection() as db:
        manifest = packet(db, R3_LOCAL_MANIFEST)
        body = packet_text(db, identity).encode('utf8')
    matches = [e for e in manifest if e.get('source') == name and e.get('kind') == 'features']
    if len(matches) != 1 or matches[0].get('saved_sha256') != identity[1]:
        raise InventoryUnavailable('source_geo_evidence_mismatch')
    return matches[0], body
