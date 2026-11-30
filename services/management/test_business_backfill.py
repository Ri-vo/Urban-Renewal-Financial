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


def populate(repository):
    service = ManagementService(repository)
    pid = service.register(registration())[0]["id"]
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
            for file in ("0001_business.sql", "0003_schedule_risk_actual.sql"):
                conn.execute((migrations / file).read_text(encoding="utf-8-sig"))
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
