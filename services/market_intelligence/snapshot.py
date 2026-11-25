"""Publish a normalized snapshot atomically. Request handlers only read snapshots."""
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


def read_snapshot(path):
    try:
        with Path(path).open(encoding='utf8') as stream:
            snapshot = json.load(stream)
        if not isinstance(snapshot, dict) or snapshot.get('schema_version') != SCHEMA_VERSION:
            return None
        sites = snapshot.get('sites')
        return sites if isinstance(sites, dict) else None
    except (OSError, ValueError, RecursionError):
        return None
