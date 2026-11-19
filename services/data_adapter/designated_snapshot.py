"""Version 1 designated evidence snapshots. Publishing requires a local POSIX filesystem."""
import argparse
from contextlib import contextmanager
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
from uuid import uuid4
from xml.etree import ElementTree

from . import designated as api

FILES = {'law': 'legal.json', 'pf': 'pf_auxiliary.json'}
URL = {'law': api.LAW, 'pf': api.PF}
OPTIONAL = {'house_name': 'HOUSE_NM', 'supply_address': 'HSSPLY_ADRES',
            'announcement_date': 'RCRIT_PBLANC_DE'}
TARGET = json.loads((api.HERE / 'designated_targets.json').read_text(encoding='utf8'))
HEX = r'[0-9a-f]{64}'


class SnapshotValidationError(ValueError):
    pass


class DesignatedSourceUnavailable(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise SnapshotValidationError(message)


def pairs(items):
    obj = dict(items)
    require(len(obj) == len(items), 'duplicate JSON property')
    return obj


def decode(raw):
    return json.loads(raw.decode('utf8'), object_pairs_hook=pairs)


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()


def stamp(value):
    require(isinstance(value, datetime) and value.utcoffset() is not None, 'aware datetime required')
    return value.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def instant(value):
    require(isinstance(value, str) and re.fullmatch(
        r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z', value), 'invalid UTC')
    return datetime.fromisoformat(value[:-1] + '+00:00')


def batch(kind, rows, origin, observed, outcome, reason=None, missing=None, provenance=None):
    records = []
    for values in rows:
        row = dict(zip(api.TABLES[kind][2], values, strict=True))
        for key, value in row.items():
            if isinstance(value, datetime):
                row[key] = stamp(value)
            elif isinstance(value, date):
                row[key] = value.isoformat()
        if origin == 'mock':
            row['data_status'] = 'mock'
        records.append(row)
    meta = dict(source_type=origin, source_url=URL[kind], outcome=outcome, reason=reason,
                retrieved_at=stamp(observed) if observed else None, missing_fields=missing or {})
    if provenance is not None:
        meta['provenance'] = provenance
    return records, meta


def archived_law(raw, provenance):
    require(sha256(raw).hexdigest() == provenance['excerpt_sha256'], 'archive checksum')
    observed = datetime.fromisoformat(provenance['retrieved_at'].replace('Z', '+00:00'))
    rows = api.law_rows(raw, TARGET['law'][0], observed)
    return batch('law', rows, 'archive', observed, 'records', provenance=dict(
        scope=provenance['coverage'], excerpt_sha256=provenance['excerpt_sha256'],
        original_sha256=provenance.get('raw_response_sha256')))


def pf_response(payload, observed, *, origin='live'):
    require(origin in ('live', 'mock'), 'invalid response origin')
    require(isinstance(payload, dict) and type(payload.get('matchCount')) is int
            and isinstance(payload.get('data'), list), 'invalid PF envelope')
    if payload['matchCount'] == 0 and payload['data'] == []:
        return batch('pf', [], origin, observed, 'empty', 'no_match')
    row = api.pf_row(payload, TARGET['pf'][0], observed)
    item = payload['data'][0]
    missing = {}
    for name, key in OPTIONAL.items():
        if key not in item:
            missing[name] = 'source_field_absent'
        elif item[key] is None:
            missing[name] = 'source_null'
        elif name == 'announcement_date':
            require(item[key] == row[4].isoformat() if row[4] else False, 'invalid source date')
    return batch('pf', [row], origin, observed, 'records', missing=missing)


def live(kind):
    spec = TARGET[kind][0]
    response, observed = api.fetch_response(kind, spec)
    if kind == 'pf':
        return pf_response(response.json(), observed)
    return batch(kind, api.law_rows(response.content, spec, observed), 'live', observed, 'records')


def unavailable_pf():
    return batch('pf', [], 'unverified', None, 'unavailable', 'source_not_acquired')


def valid_id(value):
    require(isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', value),
            'invalid snapshot id')
    return value


def validate_entry(kind, rows, entry, generated, allow_mock):
    origin, outcome = entry['source_type'], entry['outcome']
    fields = {'source_type','source_url','outcome','reason','retrieved_at','missing_fields',
              'path','byte_length','sha256','record_count'}
    if origin == 'archive':
        fields.add('provenance')
        prov = entry['provenance']
        require(set(prov) == {'scope','excerpt_sha256','original_sha256'} and
                isinstance(prov['scope'], str) and prov['scope'].strip() and
                re.fullmatch(HEX, prov['excerpt_sha256']) and
                (prov['original_sha256'] is None or re.fullmatch(HEX, prov['original_sha256'])),
                'invalid archive provenance')
    require(set(entry) == fields and entry['source_url'] == URL[kind], 'invalid manifest fields')
    require(isinstance(rows, list) and type(entry['record_count']) is int
            and entry['record_count'] == len(rows), 'invalid count')
    require(origin in ('live','archive','unverified') or (allow_mock and origin == 'mock'), 'invalid origin')
    missing = entry['missing_fields']
    require(isinstance(missing, dict), 'invalid missing fields')
    if outcome == 'unavailable':
        require(kind == 'pf' and origin == 'unverified' and not rows and not missing and
                entry['retrieved_at'] is None and entry['reason'] == 'source_not_acquired', 'invalid unavailable')
        return {}
    observed = instant(entry['retrieved_at'])
    require(observed <= generated, 'future observation')
    if outcome == 'empty':
        require(kind == 'pf' and origin in ('live','mock') and not rows and not missing
                and entry['reason'] == 'no_match', 'invalid empty')
        return {}
    require(outcome == 'records' and origin != 'unverified' and rows and entry['reason'] is None,
            'invalid records')
    _, n, cols = api.TABLES[kind]
    spec = TARGET[kind][0]
    expected = ((spec['document_id'], spec['version_id'], spec['articles'][0]) if kind == 'law'
                else (spec['house_manage_no'], spec['pblanc_no']))
    index = {}
    for row in rows:
        require(isinstance(row, dict) and set(row) == set(cols), 'invalid row fields')
        key = tuple(row[c] for c in cols[:n])
        require(key == expected and key not in index, 'unexpected or duplicate key')
        require(row['source_url'] == URL[kind] and row['retrieved_at'] == entry['retrieved_at']
                and row['data_status'] == ('mock' if origin == 'mock' else 'observed'), 'metadata mismatch')
        optional = OPTIONAL if kind == 'pf' else {}
        require(set(missing) == {c for c in optional if row[c] is None}
                and all(v in ('source_null','source_field_absent','fixture_omitted') for v in missing.values()),
                'missing field mismatch')
        require(all(isinstance(row[c], str) or (c in optional and row[c] is None) for c in cols), 'field type')
        if kind == 'law':
            require(row['effective_date'] == spec['effective_date'], 'effective date mismatch')
            ElementTree.fromstring(row['body_xml'])
        day = 'effective_date' if kind == 'law' else 'announcement_date'
        result = {c: row[c] for c in cols}
        if row[day] is not None:
            parsed = date.fromisoformat(row[day])
            require(parsed.isoformat() == row[day], 'invalid date')
            result[day] = parsed
        result['retrieved_at'] = observed
        index[key] = result
    return index


def read_generation(folder, generation, *, allow_mock=False):
    try:
        require(not folder.is_symlink() and folder.is_dir(), 'missing generation')
        def read(name):
            path = folder / name
            require(not path.is_symlink() and path.is_file(), 'invalid snapshot file')
            return path.read_bytes()
        manifest = decode(read('manifest.json'))
        require(set(manifest) == {'schema_version','snapshot_id','generated_at','files'}
                and manifest['schema_version'] == '1.0' and manifest['snapshot_id'] == generation,
                'invalid manifest')
        generated = instant(manifest['generated_at'])
        entries = manifest['files']
        require(isinstance(entries, list) and len(entries) == 2, 'expected two files')
        by_path = {e['path']: e for e in entries}
        require(set(by_path) == set(FILES.values()), 'unexpected data path')
        result = {}
        for kind, name in FILES.items():
            entry, raw = by_path[name], read(name)
            require(type(entry['byte_length']) is int and len(raw) == entry['byte_length']
                    and sha256(raw).hexdigest() == entry['sha256'], 'file integrity mismatch')
            index = validate_entry(kind, decode(raw), entry, generated, allow_mock)
            result[kind] = (entry, index)
        return result
    except (ValueError, OSError, KeyError, TypeError, AttributeError, ElementTree.ParseError) as exc:
        raise SnapshotValidationError('invalid snapshot: ' + type(exc).__name__) from exc


def pointer(root, name):
    path = root / name
    try:
        require(not path.is_symlink() and path.is_file(), 'missing or invalid pointer')
        return valid_id(path.read_text(encoding='ascii').strip())
    except (OSError, UnicodeError) as exc:
        raise SnapshotValidationError('invalid pointer') from exc


def lookup(root, kind, keys):
    _, n, _ = api.TABLES[kind]
    if len(keys) != n:
        raise ValueError('incorrect number of lookup keys')
    root = Path(root)
    generation = pointer(root, 'CURRENT')
    entry, index = read_generation(root / generation, generation)[kind]
    if entry['outcome'] == 'unavailable':
        raise DesignatedSourceUnavailable(entry['reason'])
    return index.get(tuple(keys))


def sync_dir(folder):
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write(path, raw):
    with path.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def switch(root, name, generation):
    with tempfile.TemporaryDirectory(dir=root) as temp:
        path = Path(temp) / name
        write(path, generation.encode('ascii'))
        os.replace(path, root / name)
        sync_dir(root)


@contextmanager
def locked(root):
    import fcntl
    root.mkdir(parents=True, exist_ok=True)
    with (root / '.lock').open('a+b') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def publish(root, law, pf, *, allow_mock=False):
    root = Path(root)
    generation = uuid4().hex
    with locked(root), tempfile.TemporaryDirectory(dir=root) as temp:
        folder = Path(temp) / 'stage'
        folder.mkdir()
        entries = []
        for kind, (rows, meta) in [('law', law), ('pf', pf)]:
            raw = encode(rows)
            name = FILES[kind]
            write(folder / name, raw)
            entries.append(dict(meta, path=name, byte_length=len(raw), record_count=len(rows),
                                sha256=sha256(raw).hexdigest()))
        manifest = dict(schema_version='1.0', snapshot_id=generation,
                        generated_at=stamp(datetime.now(timezone.utc)), files=entries)
        write(folder / 'manifest.json', encode(manifest))
        candidate = read_generation(folder, generation, allow_mock=allow_mock)
        current = root / 'CURRENT'
        if current.exists() or current.is_symlink():
            old = pointer(root, 'CURRENT')
            prior = read_generation(root / old, old, allow_mock=allow_mock)
            for kind in FILES:
                before = prior[kind][0]['retrieved_at']
                after = candidate[kind][0]['retrieved_at']
                require(before is None or (after and instant(after) >= instant(before)),
                        'older or unavailable replacement')
            write(folder / 'PARENT', old.encode('ascii'))
            switch(root, 'PREVIOUS', old)
        sync_dir(folder)
        folder.rename(root / generation)
        sync_dir(root)
        switch(root, 'CURRENT', generation)
    return generation


def recover(root):
    root = Path(root)
    with locked(root):
        try:
            current = pointer(root, 'CURRENT')
            folder = root / current
            require(not folder.is_symlink(), 'invalid generation')
            previous = pointer(folder, 'PARENT')
        except SnapshotValidationError:
            previous = pointer(root, 'PREVIOUS')
        read_generation(root / previous, previous)
        switch(root, 'CURRENT', previous)
        return previous


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['publish','verify','recover'])
    parser.add_argument('root', type=Path)
    parser.add_argument('--archive', type=Path, help='law XML with adjacent .provenance.json')
    parser.add_argument('--live-pf', action='store_true')
    args = parser.parse_args()
    if args.action == 'publish':
        if args.archive:
            evidence = decode(args.archive.with_suffix('.provenance.json').read_bytes())
            law = archived_law(args.archive.read_bytes(), evidence)
        else:
            law = live('law')
        print(publish(args.root, law, live('pf') if args.live_pf else unavailable_pf()))
    elif args.action == 'recover':
        print(recover(args.root))
    else:
        current = pointer(args.root, 'CURRENT')
        read_generation(args.root / current, current)
        print(current)


if __name__ == '__main__':
    main()
