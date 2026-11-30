"""Startup configuration and dependency probes for the integrated Review UI."""
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

FILE_SECRETS = (
    'URF_SOURCE_GEO_POSTGRES_DSN', 'URF_MANAGEMENT_POSTGRES_DSN',
    'URF_ALPHA_PROXY_TOKEN', 'URF_ALPHA_WORKSPACE_SECRET',
    'ATLAS_POSTGIS_DSN', 'DATA_GO_KR_SERVICE_KEY', 'VWORLD_API_KEY',
    'v_world_api', 'road_add_search_api', 'ATLAS_JUSO_SEARCH_KEY', 'DART_API_KEY',
)


def load_secrets():
    for name in FILE_SECRETS:
        filename = os.environ.get(f'{name}_FILE')
        if filename is None:
            continue
        if name in os.environ:
            raise ValueError(f'Configure only one of {name} and {name}_FILE')
        try:
            with Path(filename).open(encoding='utf-8') as stream:
                value = stream.read(16385).rstrip('\r\n')
            if not value or len(value) > 16384 or any(c in value for c in '\r\n\0'):
                raise ValueError()
        except (OSError, ValueError):
            raise ValueError(f'Cannot load {name}_FILE') from None
        os.environ[name] = value


def allowed_origins(value):
    if value is None:
        return None
    origins = set()
    for origin in value.split(','):
        origin = origin.strip()
        try:
            parts = urlsplit(origin)
            port = parts.port
            if (not origin.isascii() or any(c.isspace() or ord(c) < 32 for c in origin)
                    or parts.scheme not in ('http', 'https') or not parts.hostname
                    or parts.username is not None or '*' in parts.netloc or '\\' in parts.netloc
                    or (port is not None and port == 0)
                    or origin != f'{parts.scheme}://{parts.netloc}' or parts.netloc.endswith(':')):
                raise ValueError()
        except ValueError:
            raise ValueError('URF_ALLOWED_ORIGINS requires explicit HTTP(S) origins') from None
        origins.add(origin)
    return frozenset(origins)


def source_geo_ready():
    from .source_geo_postgres import connection, database_mode

    if database_mode():
        with connection() as db:
            db.execute("SET LOCAL statement_timeout = '2s'")
            db.execute('SELECT postgis_version()')
            db.execute('SELECT source_sha256 FROM geo.parcel_editions LIMIT 0')
            db.execute('SELECT source_sha256 FROM geo.building_editions LIMIT 0')
            db.execute('SELECT 1 FROM catalog.redevelopment_projects LIMIT 0')
            db.execute('SELECT 1 FROM evidence.source_snapshots LIMIT 0')
            db.execute('SELECT 1 FROM evidence.source_records LIMIT 0')


def business_ready(dsn):
    import psycopg

    with psycopg.connect(dsn, connect_timeout=4, options='-c default_transaction_read_only=on') as db:
        db.execute("SET LOCAL statement_timeout = '2s'")
        db.execute('SELECT workspace_id FROM management.projects LIMIT 0')
        db.execute('SELECT 1 FROM management.baselines LIMIT 0')
        db.execute('SELECT 1 FROM management.forecasts LIMIT 0')
        db.execute('SELECT 1 FROM management.change_events LIMIT 0')


def probe():
    host = os.environ.get('URF_BIND_HOST', '127.0.0.1')
    if host == '0.0.0.0':
        host = '127.0.0.1'
    port = int(os.environ.get('URF_PORT', '8767'))
    try:
        with build_opener(ProxyHandler({})).open(f'http://{host}:{port}/ready', timeout=13) as response:
            return 0 if response.status == 200 else 1
    except OSError:
        return 1


if __name__ == '__main__':
    sys.exit(probe() if sys.argv[1:] == ['probe'] else 2)
