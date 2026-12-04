"""Run only against an empty, disposable PostgreSQL database."""
from decimal import Decimal
import multiprocessing
from secrets import token_urlsafe
import os
from pathlib import Path
import unittest
from threading import Thread
from urllib.error import HTTPError
from urllib.request import urlopen

from services.management.postgres_repository import PostgresRepository, _from_json, _json
from services.management.service import ManagementService
from services.management.test_service import ledger
from services.management.test_store import registration


def register_worker(dsn, start, results):
    start.wait()
    service = ManagementService(PostgresRepository.from_dsn(dsn))
    item, created = service.register(registration())
    results.put((item["id"], created))


class StorageJsonTest(unittest.TestCase):
    def test_exact_decimal_and_user_marker_round_trip(self):
        value = {
            "amount": Decimal("9007199254740993.1200"),
            "source": {"$peak_value": ["decimal", "1.23"]},
            "nested": [34, 0.5, {"amount": Decimal("-0.00000000000100")}],
        }
        decoded = _from_json(_json(value))
        self.assertEqual(decoded, value)
        self.assertEqual(decoded["amount"].as_tuple(), value["amount"].as_tuple())
        self.assertIsInstance(decoded["nested"][1], float)
        with self.assertRaises(ValueError):
            _json({"amount": Decimal("NaN")})


@unittest.skipUnless(os.environ.get("PEAK_TEST_POSTGRES_DSN"), "Requires disposable PostgreSQL")
class PostgresIntegrationTest(unittest.TestCase):
    def test_migration_concurrent_registration_revision_and_rollback(self):
        import psycopg

        dsn = os.environ["PEAK_TEST_POSTGRES_DSN"]
        migration = Path(__file__).with_name("migrations") / "0001_business.sql"
        with psycopg.connect(dsn) as conn:
            conn.execute(migration.read_text(encoding="utf-8-sig"))
            conn.execute(migration.with_name("0002_app_access.sql").read_text(encoding="utf-8-sig"))
            # Existing data predates ownership: the migration must not adopt it.
            legacy_id = '1' * 32
            conn.execute("""INSERT INTO management.projects
                (project_id, proposal_id, baseline_version, forecast_version, payload)
                VALUES (%s,%s,1,1,%s::json)""",
                (legacy_id, 'legacy-before-0003', _json(dict(registration={'proposal_id': 'legacy-before-0003'},
                    calculations={}, milestones={}, risks={}, actuals={}))))
            conn.execute("INSERT INTO management.baselines VALUES (%s,1,%s::json)",
                         (legacy_id, _json({'version': 1})))
            conn.execute("INSERT INTO management.forecasts VALUES (%s,1,%s::json)", (legacy_id, '{}'))
            conn.execute(migration.with_name("0003_workspace_ownership.sql").read_text(encoding="utf-8-sig"))
            self.assertEqual(conn.execute("SELECT workspace_id FROM management.projects WHERE project_id=%s",
                                          (legacy_id,)).fetchone(), ('',))

        ctx = multiprocessing.get_context("spawn")
        start, results = ctx.Event(), ctx.Queue()
        workers = [ctx.Process(target=register_worker, args=(dsn, start, results)) for _ in range(2)]
        try:
            for worker in workers:
                worker.start()
            start.set()
            first, second = (results.get(timeout=20) for _ in workers)
            self.assertEqual(first[0], second[0])
            self.assertEqual({first[1], second[1]}, {True, False})
        finally:
            for worker in workers:
                if worker.pid is not None:
                    worker.join(timeout=3)
                    if worker.is_alive():
                        worker.terminate()
                        worker.join()

        pid = first[0]
        repo = PostgresRepository.from_dsn(dsn)
        service = ManagementService(repo)
        service.revise(pid, {"expected_version": 1, "snapshot": {}, "reason": "test"}, baseline=True)
        service.revise(pid, {"expected_version": 1, "snapshot": {}, "reason": "test forecast"})
        with self.assertRaises(RuntimeError):
            with repo.transaction() as state:
                state["projects"][pid]["forecast_version"] = 99
                raise RuntimeError("rollback")
        reopened = PostgresRepository.from_dsn(dsn)
        with reopened.transaction() as state:
            project = state["projects"][pid]
            self.assertEqual([row["version"] for row in project["baselines"]], [1, 2])
            self.assertEqual(project["forecast_version"], 2)
            self.assertEqual(len(project["changes"]), 3)

        finance = registration("finance")
        finance.update(site={"id": "synthetic"}, plan_ref="AB",
                       scenario_ref="DEV1-synthetic-benchmark",
                       source_snapshot={"source_version": "synthetic-AB-v1"})
        finance_id = service.register(finance)[0]["id"]
        request = ledger()
        service.revise(finance_id, {"expected_version": 1, "reason": "test",
                                    "snapshot": {"finance_input": request}})
        result = service.calculate(finance_id, {
            "baseline_version": 1, "forecast_version": 2,
            "model": "dev1-monthly-1.0", "input": request,
        })
        self.assertEqual(
            ManagementService(reopened).calculation(finance_id, result["id"]), result
        )

        password = token_urlsafe(32)
        from psycopg import sql
        with psycopg.connect(dsn) as conn:
            conn.execute(sql.SQL("CREATE ROLE peak_test_app LOGIN PASSWORD {}").format(sql.Literal(password)))
            conn.execute("GRANT peak_management_app TO peak_test_app")

        app_dsn = psycopg.conninfo.make_conninfo(dsn, user="peak_test_app", password=password)
        from services.review_ui.runtime import business_security_acceptance
        business_security_acceptance(app_dsn)
        with self.assertRaises(ValueError):
            business_security_acceptance(dsn)
        with psycopg.connect(dsn) as conn:
            conn.execute("ALTER ROLE peak_test_app BYPASSRLS")
        try:
            with self.assertRaises(ValueError):
                business_security_acceptance(app_dsn)
        finally:
            with psycopg.connect(dsn) as conn:
                conn.execute("ALTER ROLE peak_test_app NOBYPASSRLS")
        with psycopg.connect(dsn) as conn:
            conn.execute("ALTER TABLE management.forecasts DISABLE ROW LEVEL SECURITY")
        try:
            with self.assertRaises(ValueError):
                business_security_acceptance(app_dsn)
        finally:
            with psycopg.connect(dsn) as conn:
                conn.execute("ALTER TABLE management.forecasts ENABLE ROW LEVEL SECURITY")
        business_security_acceptance(app_dsn)
        app_repository = PostgresRepository.from_dsn(app_dsn)
        app_service = ManagementService(app_repository)
        from services.management.service import ManagementError
        alice = ManagementService(app_repository.for_workspace('a' * 64))
        bob = ManagementService(app_repository.for_workspace('b' * 64))
        self.assertEqual(alice.listing(), [])
        self.assertEqual(bob.listing(), [])
        a, _ = alice.register(registration())
        b, _ = bob.register(registration())
        self.assertNotEqual(a['id'], b['id'])
        self.assertEqual(alice.listing(), [a])
        self.assertEqual(bob.listing(), [b])
        for foreign, service in ((a['id'], bob), (b['id'], alice), (pid, alice), (legacy_id, alice)):
            with self.assertRaises(ManagementError):
                service.get(foreign)
            with self.assertRaises(ManagementError):
                service.revise(foreign, {"expected_version": 1, "snapshot": {}, "reason": "foreign"})
        self.assertEqual(ManagementService(PostgresRepository.from_dsn(app_dsn).for_workspace('a' * 64)).get(a['id']), a)
        with self.assertRaises(ManagementError):
            app_service.get(a['id'])
        # A missing context (including a pre-0003 application) sees no rows.
        with psycopg.connect(app_dsn) as conn:
            for table in ("projects", "baselines", "forecasts", "change_events"):
                self.assertEqual(conn.execute(f"SELECT count(*) FROM management.{table}").fetchone()[0], 0)
            conn.execute("SELECT set_config('peak.workspace_scope', %s, true)", ('scope:' + 'a' * 64,))
            for table in ("projects", "baselines", "forecasts", "change_events"):
                self.assertEqual(conn.execute(f"SELECT DISTINCT project_id FROM management.{table}").fetchall(), [(a['id'],)])
            conn.execute("SELECT set_config('peak.workspace_scope', %s, true)", ('scope:' + 'b' * 64,))
            for table in ("projects", "baselines", "forecasts", "change_events"):
                self.assertEqual(conn.execute(f"SELECT DISTINCT project_id FROM management.{table}").fetchall(), [(b['id'],)])
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            with psycopg.connect(app_dsn) as conn:
                conn.execute("SELECT set_config('peak.workspace_scope', %s, true)", ('scope:' + 'a' * 64,))
                conn.execute("UPDATE management.projects SET workspace_id=%s WHERE project_id=%s", ('b' * 64, a['id']))
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            with psycopg.connect(app_dsn) as conn:
                conn.execute("DELETE FROM management.change_events")

        with psycopg.connect(dsn) as blocker:
            blocker.execute("LOCK TABLE management.projects IN SHARE ROW EXCLUSIVE MODE")
            # Reads use MVCC, while writes still honor the writer protocol.
            self.assertEqual(app_service.get(pid)['forecast_version'], 2)
            with self.assertRaises(psycopg.errors.LockNotAvailable):
                app_service.revise(pid, {"expected_version": 2, "snapshot": {}, "reason": "blocked"})
        with app_repository.read(pid) as snapshot:
            self.assertEqual(list(snapshot['projects']), [pid])
            self.assertEqual(snapshot['projects'][pid]['changes'], [])
            app_service.revise(pid, {"expected_version": 2, "snapshot": {}, "reason": "concurrent write"})
            self.assertEqual(snapshot['projects'][pid]['forecast_version'], 2)
        self.assertEqual(app_service.get(pid)['forecast_version'], 3)
        from concurrent.futures import ThreadPoolExecutor
        def revise_once():
            try:
                app_service.revise(pid, {"expected_version": 3, "snapshot": {}, "reason": "race"})
                return 'updated'
            except ManagementError as error:
                return error.status
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(list(pool.map(lambda _: revise_once(), range(2))), ['updated', 409])
        with app_repository.for_workspace('a' * 64).read(b['id']) as snapshot:
            self.assertEqual(snapshot['projects'], {})
        # Other-project growth must not broaden project/history read SQL.
        for index in range(20):
            unrelated = registration()
            unrelated['proposal_id'] = f'unrelated-{index}'
            bob.register(unrelated)
        queries = []
        class TracedConnection(psycopg.Connection):
            def execute(self, query, params=None, **kwargs):
                queries.append((str(query), params))
                return super().execute(query, params, **kwargs)
        traced = PostgresRepository(lambda: TracedConnection.connect(app_dsn))
        with traced.read(pid) as snapshot:
            self.assertEqual(list(snapshot['projects']), [pid])
            self.assertEqual(snapshot['projects'][pid]['changes'], [])
        selects = [(query, params) for query, params in queries if query.startswith('SELECT') and 'management.' in query]
        self.assertEqual(len(selects), 3)
        self.assertIn('AND project_id=%s', selects[0][0])
        self.assertEqual(selects[0][1], ['', pid])
        self.assertTrue(all('ANY(%s)' in query and params[1] == [pid] for query, params in selects[1:]))
        self.assertFalse(any('LOCK TABLE' in query or 'change_events' in query for query, _ in queries))
        app_service.revise(pid, {"expected_version": 4, "snapshot": {}, "reason": "app write"})

        from services.management.postgres_server import create_server

        for configured, status in ((None, 503), (app_dsn, 200)):
            with create_server(0, configured) as server:
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    url = f"http://127.0.0.1:{server.server_port}/api/management/projects/{pid}"
                    if status == 503:
                        with self.assertRaises(HTTPError) as error:
                            urlopen(url, timeout=5)
                        self.assertEqual(error.exception.code, 503)
                        error.exception.close()
                    else:
                        with urlopen(url, timeout=5) as response:
                            self.assertEqual(response.status, 200)
                finally:
                    server.shutdown()
                    thread.join()
