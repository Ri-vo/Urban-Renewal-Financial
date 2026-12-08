"""Startup configuration and dependency probes for the integrated Review UI."""
import os
from ipaddress import ip_address
import re
from secrets import token_hex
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


def atlas_read_cancel_peers(value=None):
    """Explicit private IPs only; no inferred Docker network or wildcard trust."""
    peers = {'127.0.0.1', '::1'}
    if value is not None:
        for part in value.split(','):
            try:
                address = ip_address(part.strip())
                if not address.is_private:
                    raise ValueError()
            except ValueError:
                raise ValueError('Invalid URF_ATLAS_READ_CANCEL_PEERS: explicit private IPs required') from None
            peers.add(str(address))
    return frozenset(peers)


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


def business_security_acceptance(dsn):
    """Read-only startup gate using the actual Business login, not the migration owner.

    Keep the frequent readiness probe lightweight. Re-run on every public
    process start and after any operational role/schema change.
    """
    import psycopg

    tables = {
        'projects': 'projects_workspace',
        'baselines': 'baselines_workspace',
        'forecasts': 'forecasts_workspace',
        'change_events': 'changes_workspace',
    }

    if (os.environ.get('URF_MANAGEMENT_MIRROR_BUSINESS_TABLES') == '1'
            or os.environ.get('URF_MANAGEMENT_READ_BUSINESS_TABLES') == '1'):
        from services.management.backfill_business_tables import _COLUMNS
        tables.update({name: name + '_workspace' for name in _COLUMNS})

    def require(condition):
        if not condition:
            raise ValueError('Business workspace security contract unavailable')

    def normalized(expression):
        # pg_get_expr emits redundant grouping and implicit text casts.
        return re.sub(r'\s+|[()]|::text', '', expression or '')

    try:
        with psycopg.connect(dsn, connect_timeout=4, options='-c default_transaction_read_only=on') as db:
            db.execute("SET LOCAL statement_timeout = '5s'")
            db.execute("SET LOCAL search_path = pg_catalog")
            require(db.execute("SELECT current_user = session_user AND "
                               "pg_has_role(current_user, 'peak_management_app', 'USAGE') "
                               "AND NOT EXISTS (SELECT 1 FROM pg_roles r WHERE "
                               "(r.rolsuper OR r.rolbypassrls) AND "
                               "pg_has_role(current_user, r.oid, 'MEMBER'))").fetchone()[0])
            rows = db.execute(
                """SELECT c.relname, c.relrowsecurity, row_security_active(c.oid),
                          pg_has_role(current_user, c.relowner, 'MEMBER')
                     FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                    WHERE n.nspname='management' AND c.relname=ANY(%s)
                      AND c.relkind='r'""", (list(tables),)).fetchall()
            require(len(rows) == len(tables) and
                    all(enabled and active and not owner for _, enabled, active, owner in rows))
            policies = db.execute(
                """SELECT c.relname, p.polname, p.polcmd, p.polpermissive,
                          p.polroles=ARRAY[(SELECT oid FROM pg_roles WHERE rolname='peak_management_app')],
                          pg_get_expr(p.polqual,p.polrelid), pg_get_expr(p.polwithcheck,p.polrelid)
                     FROM pg_policy p JOIN pg_class c ON c.oid=p.polrelid
                     JOIN pg_namespace n ON n.oid=c.relnamespace
                    WHERE n.nspname='management' AND c.relname=ANY(%s)""",
                (list(tables),)).fetchall()
            require(len(policies) == len(tables))
            for table, name, cmd, permissive, roles, using, check in policies:
                expected = ("current_setting('peak.workspace_scope', true) = 'scope:' || workspace_id"
                            if table == 'projects' else
                            f'EXISTS (SELECT 1 FROM management.projects p WHERE p.project_id = {table}.project_id)')
                require(name == tables[table] and cmd == '*' and permissive and roles
                        and normalized(using) == normalized(expected)
                        and normalized(check) == normalized(expected))
            require(db.execute(
                """SELECT EXISTS (SELECT 1 FROM pg_attribute
                       WHERE attrelid='management.projects'::regclass
                         AND attname='workspace_id' AND attnotnull AND NOT attisdropped
                         AND atttypid='text'::regtype)
                   AND EXISTS (SELECT 1 FROM pg_constraint
                       WHERE conrelid='management.projects'::regclass
                         AND conname='projects_workspace_proposal_key' AND contype='u'
                         AND convalidated AND pg_get_constraintdef(oid)='UNIQUE (workspace_id, proposal_id)')
                   AND EXISTS (SELECT 1 FROM pg_trigger
                       WHERE tgrelid='management.projects'::regclass
                         AND tgname='project_workspace_immutable' AND tgenabled IN ('O','A')
                         AND tgfoid='management.prevent_workspace_change()'::regprocedure
                         AND NOT tgisinternal AND tgtype=19)""").fetchone()[0])
            # The identifiers in these queries come only from the fixed table list.
            for scope in ('', 'scope:' + token_hex(32)):
                db.execute("SELECT set_config('peak.workspace_scope', %s, true)", (scope,))
                for table in tables:
                    require(db.execute(f'SELECT 1 FROM management.{table} LIMIT 1').fetchone() is None)
    except (psycopg.Error, ValueError, TypeError, KeyError):
        # Avoid exposing connection settings or driver details to public clients/logs.
        raise ValueError('Business workspace security contract unavailable') from None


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
