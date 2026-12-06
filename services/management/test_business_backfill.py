"""Validate and copy current Business state without changing the live read path."""
from contextlib import contextmanager
from copy import deepcopy
from datetime import date
from decimal import Decimal
import os
from pathlib import Path
import unittest
from unittest.mock import Mock

from services.management.backfill_business_tables import _rows, copy_and_verify, read_verified_business_tables
from services.management.postgres_repository import PostgresRepository
from services.management.repository import MemoryRepository
from services.management.service import ManagementService
from services.management.test_service import milestone
from services.management.test_store import registration


def populate(repository, proposal="p1"):
    service = ManagementService(repository)
    pid = service.register(registration(proposal))[0]["id"]
    first = service.milestone(pid, milestone("Funding", 1))["milestone"]["id"]
    second = service.milestone(pid, milestone("Start", 2, [first]))["milestone"]["id"]
    service.revise(pid, {
        "expected_version": 1, "snapshot": {}, "milestone_dates": {first: "2026-11-30"},
        "reason": "approved baseline",
    }, baseline=True)
    service.risk(pid, {
        "expected_version": 3, "cause": "Delay", "impact": "Review", "status": "open",
        "milestone_id": second, "change_id": None, "finance_ref": None, "owner": None,
        "due_date": None, "mitigation_action": None, "action_status": "open",
        "resolution_evidence": None, "reason": "test",
    })
    for version, values in (
        (4, {"removed": {"status": "confirmed", "value": 7}}),
        (5, {"zero": {"status": "confirmed", "value": 0},
             "missing": {"status": "missing", "value": None}}),
    ):
        service.actual(pid, {
            "expected_version": version, "month": "2026-11", "values": values, "reason": "test",
        })
    return pid, first, second


class BusinessProjectionTests(unittest.TestCase):
    def test_verified_read_preserves_business_state_and_rejects_missing_rows(self):
        repository = MemoryRepository()
        populate(repository)
        with repository.transaction() as stored:
            state = deepcopy(stored)

        expected_rows = _rows(state)
        connection = Mock()
        connection.execute.side_effect = [list(reversed(rows)) for rows in expected_rows.values()]
        result = deepcopy(state)
        read_verified_business_tables(connection, result)
        self.assertEqual(result, state)

        connection.execute.side_effect = [[]]
        with self.assertRaisesRegex(ValueError, "milestones"):
            read_verified_business_tables(connection, result)
        self.assertEqual(result, state)

    def test_current_values_and_historical_boundaries(self):
        repository = MemoryRepository()
        pid, first, second = populate(repository)
        with repository.transaction() as state:
            rows = _rows(state)
            self.assertEqual(rows["milestone_dependencies"], [(pid, second, first, 1)])
            self.assertIn((pid, first, 2, date(2026, 11, 30)), rows["milestone_baselines"])
            self.assertEqual(
                {(row[2], row[3], row[4], row[5]) for row in rows["actual_entries"]},
                {(6, "zero", "confirmed", Decimal(0)), (6, "missing", "missing", None)},
            )
            broken = deepcopy(state)
            broken["projects"][pid]["milestones"][first]["predecessors"] = [second]
            with self.assertRaisesRegex(ValueError, "dependency"):
                _rows(broken)


@unittest.skipUnless(os.environ.get("PEAK_TEST_BACKFILL_DSN"), "Requires a second disposable PostgreSQL database")
class PostgresBackfillTests(unittest.TestCase):
    def test_exact_copy_retry_and_rollback(self):
        import psycopg

        dsn = os.environ["PEAK_TEST_BACKFILL_DSN"]

        def connect():
            return psycopg.connect(dsn)

        with connect() as conn:
            migrations = Path(__file__).with_name("migrations")
            for file in ("0001_business.sql", "0002_app_access.sql", "0003_workspace_ownership.sql", "0004_schedule_risk_actual.sql"):
                conn.execute((migrations / file).read_text(encoding="utf-8-sig"))
        with connect() as conn:
            conn.execute((migrations / 'verify_0004.sql').read_text(encoding='utf-8-sig'))
        repo = PostgresRepository(connect)
        pid, _, _ = populate(repo)
        before = ManagementService(repo).get(pid), ManagementService(repo).history(pid)

        counts = {"milestones": 2, "milestone_baselines": 2, "milestone_dependencies": 1,
                  "risks": 1, "actual_entries": 2}
        self.assertEqual(copy_and_verify(connect), counts)
        self.assertEqual(copy_and_verify(connect), counts)
        self.assertEqual((ManagementService(repo).get(pid), ManagementService(repo).history(pid)), before)
        mirror = ManagementService(PostgresRepository(connect, read_business_tables=True))
        self.assertEqual((mirror.get(pid), mirror.history(pid)), before)
        mirror.actual(pid, {
            "expected_version": 6, "month": "2026-11", "reason": "amended",
            "values": {"zero": {"status": "confirmed", "value": 0}},
        })
        after = ManagementService(PostgresRepository(connect)).get(pid)
        reopened = ManagementService(PostgresRepository(connect, read_business_tables=True))
        self.assertEqual(reopened.get(pid), after)
        self.assertEqual(after["actuals"]["2026-11"]["values"], {"zero": {"status": "confirmed", "value": 0}})
        with connect() as conn:
            self.assertEqual(conn.execute(
                "SELECT revision, account_key, amount_krw FROM management.actual_entries"
            ).fetchall(), [(7, "zero", Decimal(0))])
        _verify_workspace_cutover(self, connect)
        _verify_preserved_finance_decision(self, connect)
        with connect() as conn:
            conn.execute("DELETE FROM management.milestones")
            conn.execute("UPDATE management.actual_entries SET amount_krw = 1 WHERE account_key = 'zero'")
        with self.assertRaisesRegex(ValueError, "actual_entries"):
            copy_and_verify(connect)
        with self.assertRaisesRegex(ValueError, "milestones"):
            mirror.actual(pid, {
                "expected_version": 7, "month": "2026-11", "reason": "must roll back",
                "values": {"zero": {"status": "confirmed", "value": 3}},
            })
        self.assertEqual(ManagementService(PostgresRepository(connect)).get(pid), after)
        with connect() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM management.milestones").fetchone(), (0,))


def _verify_workspace_cutover(test, connect):
    """Real app grants/RLS, selected-project reads and post-save failure atomicity."""
    import psycopg
    from psycopg import sql
    from secrets import token_urlsafe
    import multiprocessing
    from urllib.request import urlopen
    from threading import Thread
    from unittest.mock import patch
    import json
    from services.management.service import ManagementError
    from services.review_ui.runtime import business_security_acceptance
    from services.management.postgres_server import create_server

    password = token_urlsafe(32)
    with connect() as conn:
        conn.execute(sql.SQL("CREATE ROLE peak_test_split_app LOGIN PASSWORD {}").format(sql.Literal(password)))
        conn.execute("GRANT peak_management_app TO peak_test_split_app")
        app_dsn = psycopg.conninfo.make_conninfo(conn.info.dsn, user='peak_test_split_app', password=password)
    def app_connect():
        return psycopg.connect(app_dsn)
    base = PostgresRepository(app_connect)
    a, _, _ = populate(base.for_workspace('a' * 64))
    b, _, _ = populate(base.for_workspace('b' * 64))
    test.assertNotEqual(a, b)
    expected_a = ManagementService(base.for_workspace('a' * 64)).get(a)
    expected_b = ManagementService(base.for_workspace('b' * 64)).get(b)
    expected_counts = dict(milestones=2, milestone_baselines=2, milestone_dependencies=1, risks=1, actual_entries=2)
    test.assertEqual(copy_and_verify(app_connect, workspace='a' * 64), expected_counts)
    test.assertEqual(copy_and_verify(app_connect, workspace='a' * 64), expected_counts)
    # B's unbackfilled rows must not make A's selected project read fail.
    split_base = PostgresRepository(app_connect, read_business_tables=True)
    split_a = ManagementService(split_base.for_workspace('a' * 64))
    test.assertEqual(split_a.get(a), expected_a)
    test.assertEqual(copy_and_verify(app_connect, workspace='b' * 64), expected_counts)
    split_b = ManagementService(split_base.for_workspace('b' * 64))
    test.assertEqual(split_b.get(b), expected_b)
    test.assertTrue(split_base.for_workspace('a' * 64)._mirror_business_tables)
    test.assertTrue(split_base.for_workspace('a' * 64)._read_business_tables)
    with app_connect() as conn:
        test.assertEqual(conn.execute('SELECT count(*) FROM management.milestones').fetchone(), (0,))
        conn.execute("SELECT set_config('peak.workspace_scope', %s, true)", ('scope:' + 'a' * 64,))
        test.assertEqual({r[0] for r in conn.execute('SELECT project_id FROM management.milestones')}, {a})
        test.assertEqual(conn.execute('DELETE FROM management.milestones WHERE project_id=%s', (b,)).rowcount, 0)
    with test.assertRaises(psycopg.errors.InsufficientPrivilege):
        with app_connect() as conn:
            conn.execute("SELECT set_config('peak.workspace_scope', %s, true)", ('scope:' + 'a' * 64,))
            conn.execute("INSERT INTO management.milestones(project_id,milestone_id,name,category,status) "
                         "VALUES (%s,'foreign','bad','finance','planned')", (b,))
    with patch.dict(os.environ, {'URF_MANAGEMENT_READ_BUSINESS_TABLES': '1'}):
        business_security_acceptance(app_dsn)
        with connect() as conn:
            conn.execute('ALTER TABLE management.risks DISABLE ROW LEVEL SECURITY')
        try:
            with test.assertRaises(ValueError):
                business_security_acceptance(app_dsn)
        finally:
            with connect() as conn:
                conn.execute('ALTER TABLE management.risks ENABLE ROW LEVEL SECURITY')
        business_security_acceptance(app_dsn)
        # Same real HTTP JSON in legacy and normalized modes for the reserved local scope.
        legacy = ManagementService(base).listing()[0]
        with create_server(0, app_dsn) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with urlopen(f'http://127.0.0.1:{server.server_port}/api/management/projects/{legacy["id"]}', timeout=5) as response:
                    normalized_http = json.load(response)
            finally:
                server.shutdown(); thread.join(2)
        test.assertEqual(normalized_http, ManagementService(base).get(legacy['id']))
    # Race through the normalized writer retains CAS and does not lose an event.
    version = split_a.get(a)['forecast_version']
    other, _, _ = populate(split_base.for_workspace('a' * 64), 'independent-proposal')
    test.assertNotEqual(other, a)
    test.assertEqual(split_a.get(a), expected_a)
    context = multiprocessing.get_context('spawn')
    ready, results = context.Event(), context.Queue()
    workers = [context.Process(target=_split_revise_worker,
        args=(app_dsn, 'a' * 64, a, version, ready, results)) for _ in range(2)]
    try:
        for worker in workers:
            worker.start()
        ready.set()
        test.assertCountEqual([results.get(timeout=25) for _ in workers], ['updated', 409])
    finally:
        for worker in workers:
            if worker.pid is not None:
                worker.join(3)
                if worker.is_alive():
                    worker.terminate(); worker.join()
    current = split_a.get(a)
    history = split_a.history(a)
    # Force a normalized INSERT failure after the original JSON/event writes.
    with connect() as conn:
        conn.execute('ALTER TABLE management.actual_entries ADD CONSTRAINT test_reject_three '
                     'CHECK (amount_krw IS NULL OR amount_krw <> 3) NOT VALID')
    try:
        with test.assertRaises(psycopg.errors.CheckViolation):
            split_a.actual(a, dict(expected_version=current['forecast_version'], month='2026-11',
                reason='must rollback', values={'zero': {'status': 'confirmed', 'value': 3}}))
    finally:
        with connect() as conn:
            conn.execute('ALTER TABLE management.actual_entries DROP CONSTRAINT test_reject_three')
    test.assertEqual(split_a.get(a), current)
    test.assertEqual(split_a.history(a), history)
    test.assertEqual(ManagementService(base.for_workspace('a' * 64)).get(a), current)
    reopened = ManagementService(PostgresRepository(app_connect, read_business_tables=True).for_workspace('a' * 64))
    test.assertEqual(reopened.get(a), current)
    test.assertEqual(reopened.get(a)['actuals']['2026-11']['values'],
                     {'zero': {'status': 'confirmed', 'value': 0}, 'missing': {'status': 'missing', 'value': None}})
    # Another workspace's inconsistent projection is outside A's read boundary.
    with connect() as conn:
        conn.execute('UPDATE management.actual_entries SET amount_krw=1 WHERE project_id=%s AND account_key=%s', (b, 'zero'))
    test.assertEqual(reopened.get(a), current)
    with test.assertRaisesRegex(ValueError, 'actual_entries'):
        split_b.get(b)
    with connect() as conn:
        conn.execute('UPDATE management.actual_entries SET amount_krw=0 WHERE project_id=%s AND account_key=%s', (b, 'zero'))


def _split_revise_worker(dsn, workspace, project_id, version, ready, results):
    import psycopg
    from services.management.service import ManagementError
    repository = PostgresRepository(lambda: psycopg.connect(dsn), read_business_tables=True).for_workspace(workspace)
    ready.wait(10)
    try:
        ManagementService(repository).revise(project_id, dict(expected_version=version, snapshot={}, reason='parallel'))
        results.put('updated')
    except ManagementError as error:
        results.put(error.status)


def _verify_preserved_finance_decision(test, connect):
    from services.x1_consumer.factory import build_pipeline
    from services.x1_consumer.sessions import SessionStore
    from services.management.test_service import MODEL_VERSION
    store = SessionStore(build_pipeline)
    session = store.create()
    view = session['view']
    binding = view['result']['binding']
    body = registration('decision-proposal')
    body.update(site={'id': binding['site_id']}, plan_ref=binding['plan_id'], scenario_ref=binding['scenario_id'],
        source_snapshot={'source_version': view['source']['source_version'], 'snapshot_id': view['snapshot_id']},
        baseline={'finance_input': view['request'], 'decision': 'hold', 'note': 'Review funding'},
        decision_reference=dict(decision='hold', note='Review funding', session_id=session['session_id'],
            event_version=session['event_version'], input_hash=binding['input_hash']))
    repository = PostgresRepository(connect, read_business_tables=True).for_workspace('c' * 64)
    service = ManagementService(repository)
    project, created = service.register(body, resolve_session=store.get)
    test.assertTrue(created)
    captured = service.registration_decision(project['id'])
    test.assertEqual(captured['snapshot']['result']['economics']['scoped_margin_after_finance'], 412)
    request = deepcopy(view['request'])
    request['finance']['schedule'][0]['fees_paid']['value'] = 33
    service.revise(project['id'], dict(expected_version=1, snapshot={'finance_input': request}, reason='fees'))
    result = service.calculate(project['id'], dict(baseline_version=1, forecast_version=2,
        model=MODEL_VERSION, input=request))
    test.assertEqual(result['result']['economics']['scoped_margin_after_finance'], 382)
    reopened = ManagementService(PostgresRepository(connect, read_business_tables=True).for_workspace('c' * 64))
    test.assertEqual(reopened.calculation(project['id'], result['id']), result)
    service.revise(project['id'], dict(expected_version=1, snapshot={'finance_input': request},
        reason='new baseline'), baseline=True)
    store.delete(session['session_id'])
    test.assertEqual(reopened.registration_decision(project['id']), captured)
    test.assertEqual(captured['snapshot']['source_snapshot'], body['source_snapshot'])
    retry, created = reopened.register(body)
    test.assertFalse(created)
    test.assertEqual(retry['id'], project['id'])
