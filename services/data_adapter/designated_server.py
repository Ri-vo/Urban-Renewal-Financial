"""Explicit B1 designated evidence backend on the loopback Review server."""
import argparse
from datetime import date
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from services.review_ui.server import Handler as ReviewHandler

from .designated import TABLES
from .designated_snapshot import DesignatedSourceUnavailable, SnapshotValidationError
from .service import DataService


class BackendUnavailable(RuntimeError):
    pass


class Backend:
    def __init__(self, mode, snapshot_root=None):
        self.service = DataService()
        if mode not in ('json', 'postgres'):
            raise ValueError('invalid backend')
        if (mode == 'json') != bool(snapshot_root):
            raise ValueError('snapshot root required only for JSON')
        self.mode = mode
        self.root = Path(snapshot_root).resolve() if snapshot_root else None

    def lookup(self, kind, keys):
        if len(keys) != TABLES[kind][1]:
            raise ValueError('incorrect number of lookup keys')
        if self.mode == 'json':
            return self.service.designated_record_from_snapshot(self.root, kind, keys)
        url = os.environ.get('DATABASE_URL')
        if not url:
            raise BackendUnavailable('database unavailable')
        import psycopg
        try:
            with psycopg.connect(url, connect_timeout=5) as connection:
                return self.service.designated_record(connection, kind, keys)
        except psycopg.Error:
            raise BackendUnavailable('database unavailable') from None


class Handler(ReviewHandler):
    def do_GET(self):
        parsed = urlsplit(self.path)
        if parsed.path != '/api/b1/designated':
            return super().do_GET()
        try:
            query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
            if set(query) != {'kind', 'key'} or len(query['kind']) != 1:
                raise ValueError('expected kind and ordered keys')
            row = self.server.designated_backend.lookup(query['kind'][0], query['key'])
        except KeyError:
            return self.respond(400, {'error': 'unsupported_kind'})
        except SnapshotValidationError:
            return self.respond(503, {'error': 'invalid_snapshot'})
        except DesignatedSourceUnavailable:
            return self.respond(503, {'error': 'source_unavailable'})
        except BackendUnavailable:
            return self.respond(503, {'error': 'backend_unavailable'})
        except ValueError:
            return self.respond(400, {'error': 'invalid_query'})
        if row is None:
            return self.respond(404, {'error': 'record_not_found'})
        self.respond(200, {k: v.isoformat() if isinstance(v, date) else v for k, v in row.items()})


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', required=True, choices=('json', 'postgres'))
    parser.add_argument('--snapshot-root')
    parser.add_argument('--port', type=int, default=8767)
    args = parser.parse_args(argv)
    try:
        backend = Backend(args.backend, args.snapshot_root)
    except ValueError as exc:
        parser.error(str(exc))
    with ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as server:
        server.designated_backend = backend
        print(f'http://127.0.0.1:{server.server_port}', flush=True)
        server.serve_forever()
