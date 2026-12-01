"""One-shot PF operational ingestion, executed by a transient systemd service."""
import argparse
import json
import os
import re
import signal
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from .pf_ingest import ROOT, ingest, retained_batches
from .pf_site_mapping import catalog_rows, prepare

VERSION = '0007_pf_evidence'
PREREQUISITES = {
    '0001_source_geo', '0002_market_planning_contract', '0003_market_ingestion',
    '0004_parcel_address_index', '0005_administrative_boundaries', '0006_planning_activation',
}
TABLES = ('disclosures', 'observations', 'facilities', 'site_links', 'events', 'relationships')


class Interrupted(Exception):
    pass


def interrupted(signum, _frame):
    raise Interrupted()


def now():
    return datetime.now(UTC).isoformat()


def atomic_json(path, data):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    temporary.replace(path)


def result_path(state, run_id):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{7,63}', run_id):
        raise ValueError('invalid_execution_id')
    return state / run_id / 'result.json'


def schema(db):
    installed = {r[0] for r in db.execute('SELECT version FROM evidence.schema_migrations')}
    exists = db.execute("SELECT to_regnamespace('pf') IS NOT NULL").fetchone()[0]
    if not PREREQUISITES <= installed or exists != (VERSION in installed):
        raise RuntimeError('schema_prerequisite_mismatch')
    if exists:
        return 'already_applied'
    file = Path(__file__).with_name('migrations') / f'{VERSION}.sql'
    sql = file.read_text(encoding='utf8').strip().removeprefix('BEGIN;').removesuffix('COMMIT;')
    db.execute(sql)
    return 'applied'


def accept(reader_dsn, writer_role, result):
    @contextmanager
    def reader():
        with psycopg.connect(reader_dsn, connect_timeout=10) as db:
            yield db

    with reader() as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        database, role = db.execute('SELECT current_database(), current_user').fetchone()
        if database != 'source_geo' or role != 'peak_source_geo_reader' or role == writer_role:
            raise RuntimeError('unexpected_reader_database_or_role')
        for table in TABLES:
            relation = f'pf.{table}'
            permissions = db.execute("""SELECT has_table_privilege(current_user,%s,'SELECT'),
                has_table_privilege(current_user,%s,'INSERT,UPDATE,DELETE,TRUNCATE')""",
                                     (relation, relation)).fetchone()
            if permissions != (True, False):
                raise RuntimeError('reader_permissions_mismatch')
        result['database_counts'] = {
            table: db.execute(f'SELECT count(*) FROM pf.{table}').fetchone()[0] for table in TABLES
        }
        unresolved, verified = db.execute("""SELECT count(*) FILTER (WHERE facility_id IS NULL),
            count(*) FILTER (WHERE EXISTS (SELECT 1 FROM pf.site_links l
                WHERE l.observation_id=o.observation_id AND l.status='verified'))
            FROM pf.observations o""").fetchone()
        result['database_counts'].update(unresolved_facilities=unresolved,
                                         verified_site_observations=verified,
                                         unresolved_site_observations=result['database_counts']['observations'] - verified)
        receipt = db.execute('SELECT min(receipt_no) FROM pf.observations').fetchone()[0]
        facility = db.execute('SELECT min(facility_id) FROM pf.observations').fetchone()[0]
        site = db.execute("SELECT min(site_id) FROM pf.site_links WHERE status='verified'").fetchone()[0]

    from services.review_ui.pf_evidence import query
    checked = []
    for kind, identifier in (('disclosures', receipt), ('facilities', facility), ('sites', site)):
        if identifier is None:
            if kind == 'sites':
                continue
            raise RuntimeError('representative_evidence_missing')
        status, payload = query(kind, identifier, limit=1, connect=reader)
        if status != 200 or payload['status'] != 'evidence_available' or not payload['items']:
            raise RuntimeError('representative_api_check_failed')
        checked.append(kind)
    result['acceptance'] = {'status': 'passed', 'api_contracts': checked,
                            'site_api': 'passed' if site else 'no_verified_site_available'}


def run(path, run_id):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=False)
    result = {'execution_id': run_id, 'status': 'running', 'started_at': now(),
              'migration': 'pending', 'acceptance': {'status': 'pending'},
              'result_path': str(path), 'log': f'journalctl -u peak-pf-{run_id}.service'}
    atomic_json(path, result)
    signal.signal(signal.SIGTERM, interrupted)
    exit_code = 1
    step = 'configuration'
    try:
        writer = os.environ['SOURCE_GEO_POSTGRES_DSN']
        reader = os.environ['URF_SOURCE_GEO_POSTGRES_DSN']
        expected_role = os.environ['SOURCE_GEO_EXPECTED_WRITER_ROLE']
        if expected_role == 'peak_source_geo_reader' or writer == reader:
            raise RuntimeError('invalid_role_separation')
        step = 'load_retained_inputs'
        batches = list(retained_batches(ROOT))
        step = 'target_and_schema'
        with psycopg.connect(writer, connect_timeout=10) as db, db.transaction():
            if db.execute('SELECT current_database(),current_user').fetchone() != ('source_geo', expected_role):
                raise RuntimeError('unexpected_maintenance_database_or_role')
            db.execute("SELECT pg_advisory_xact_lock(hashtext('source_geo:pf_ingest'))")
            migration = schema(db)
            step = 'site_mapping'
            mappings = prepare(ROOT, batches, catalog_rows(db))
            records = [{'receipt_no': key[0], 'source_location': key[1], **value}
                       for key, value in mappings.items()]
            atomic_json(path.with_name('site-mappings.json'), records)
            result['site_mapping_records'] = len(records)
            step = 'ingestion'
            ingested = ingest(db, batches, mappings)
        result.update(migration=migration, ingestion=ingested)
        atomic_json(path, result)
        step = 'acceptance'
        accept(reader, expected_role, result)
        result['status'] = 'succeeded'
        exit_code = 0
    except Interrupted:
        result['status'] = 'interrupted'
        result['error'] = {'step': step, 'type': 'termination_signal'}
        exit_code = 143
    except Exception as error:
        # Driver errors can include host names, paths and connection data.
        result['status'] = 'failed'
        result['error'] = {'step': step, 'type': type(error).__name__}
        if isinstance(error, psycopg.Error) and error.sqlstate:
            result['error']['sqlstate'] = error.sqlstate
    if result['migration'] == 'pending':
        result['migration'] = 'unconfirmed' if step in ('ingestion', 'acceptance') else 'not_applied_by_job'
    if result['acceptance']['status'] == 'pending':
        result['acceptance']['status'] = 'failed' if step == 'acceptance' else 'not_run'
    atomic_json(path, {**result, 'finished_at': now(), 'exit_code': exit_code})
    return exit_code


def finalize(path, run_id):
    """Emit exactly one journal completion record, including forced-stop outcomes."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    result = json.loads(path.read_text(encoding='utf8')) if path.exists() else {}
    service_result = os.environ.get('SERVICE_RESULT')
    if result.get('status') in (None, 'running'):
        was_interrupted = service_result in ('signal', 'timeout', 'watchdog', 'oom-kill') or (
            os.environ.get('EXIT_CODE') == 'killed')
        result.update(execution_id=run_id, status='interrupted' if was_interrupted else 'failed',
                      finished_at=now(), exit_code=os.environ.get('EXIT_STATUS'),
                      error={'type': 'worker_stopped_before_final_report', 'service_result': service_result},
                      migration=(result['migration'] if result.get('migration') not in (None, 'pending') else 'unconfirmed'),
                      acceptance={'status': 'unconfirmed'}, result_path=str(path),
                      log=f'journalctl -u peak-pf-{run_id}.service')
        atomic_json(path, result)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('execution_id')
    parser.add_argument('--state', type=Path, default=Path('/var/lib/peak-pf'))
    parser.add_argument('--finalize', action='store_true')
    args = parser.parse_args()
    path = result_path(args.state, args.execution_id)
    if args.finalize:
        return finalize(path, args.execution_id)
    return run(path, args.execution_id)


if __name__ == '__main__':
    raise SystemExit(main())
