"""Run only against an empty, disposable PostgreSQL database."""
import multiprocessing
import os
from pathlib import Path
import unittest

from services.management.postgres_repository import PostgresRepository
from services.management.service import ManagementService
from services.management.test_store import registration


def register_worker(dsn, start, results):
    start.wait()
    service = ManagementService(PostgresRepository.from_dsn(dsn))
    item, created = service.register(registration())
    results.put((item["id"], created))


@unittest.skipUnless(os.environ.get("PEAK_TEST_POSTGRES_DSN"), "Requires disposable PostgreSQL")
class PostgresIntegrationTest(unittest.TestCase):
    def test_migration_concurrent_registration_revision_and_rollback(self):
        import psycopg

        dsn = os.environ["PEAK_TEST_POSTGRES_DSN"]
        migration = Path(__file__).with_name("migrations") / "0001_business.sql"
        with psycopg.connect(dsn) as conn:
            conn.execute(migration.read_text(encoding="utf-8-sig"))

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
