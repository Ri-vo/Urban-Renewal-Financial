"""Publish a normalized snapshot atomically. Request handlers only read snapshots."""
from functools import lru_cache
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


SCHEMA_VERSION = 1


def write_snapshot(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False, mode='w', encoding='utf8') as stream:
            temporary = Path(stream.name)
            json.dump(payload, stream, ensure_ascii=False, allow_nan=False)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@lru_cache(maxsize=2)
def _published(path, signature):
    with path.open(encoding='utf8') as stream:
        snapshot = json.load(stream)
    if not isinstance(snapshot, dict) or snapshot.get('schema_version') != SCHEMA_VERSION:
        return None
    sites = snapshot.get('sites')
    return sites if isinstance(sites, dict) else None


def read_snapshot(path):
    try:
        path = Path(path).resolve()
        stamp = path.stat()
        return _published(path, (stamp.st_ino, stamp.st_ctime_ns, stamp.st_mtime_ns, stamp.st_size))
    except (OSError, ValueError, RecursionError):
        return None
