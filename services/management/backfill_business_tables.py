"""Copy legacy business state into 0003 tables and verify the copy atomically."""
from datetime import date, datetime
from decimal import Decimal
import os

from services.management.postgres_repository import PostgresRepository


_COLUMNS = {
    "milestones": ("project_id milestone_id name category status forecast_date actual_date owner evidence"),
    "milestone_baselines": "project_id milestone_id baseline_version baseline_date",
    "milestone_dependencies": "project_id milestone_id predecessor_id position",
    "risks": (
        "project_id risk_id cause impact status action_status milestone_id change_id finance_ref "
        "owner due_date mitigation_action resolution_evidence created_at updated_at"
    ),
    "actual_entries": (
        "project_id month revision account_key status amount_krw baseline_version comparison_basis evidence"
    ),
}


def _date(value):
    return date.fromisoformat(value) if value is not None else None


def _rows(state):
    rows = {name: [] for name in _COLUMNS}
    for pid, project in state["projects"].items():
        milestones = project["milestones"]
        events = {item["id"] for item in project["changes"]}
        baseline_versions = {item["version"] for item in project["baselines"]}

        visiting, checked = set(), set()

        def validate_dependencies(mid):
            if mid in visiting or mid not in milestones:
                raise ValueError("Invalid milestone dependency")
            if mid in checked:
                return
            visiting.add(mid)
            for predecessor in milestones[mid]["predecessors"]:
                validate_dependencies(predecessor)
            visiting.remove(mid)
            checked.add(mid)

        for mid, item in milestones.items():
            validate_dependencies(mid)
            rows["milestones"].append((
                pid, mid, item["name"], item["category"], item["status"],
                _date(item["forecast_date"]), _date(item["actual_date"]), item["owner"], item["evidence"],
            ))
            history = item["baseline_history"]
            versions = [entry["version"] for entry in history]
            if versions != sorted(set(versions)) or not set(versions) <= baseline_versions:
                raise ValueError("Invalid milestone baseline history")
            latest = history[-1] if history else {"version": None, "date": None}
            if latest != {"version": item["baseline_version"], "date": item["baseline_date"]}:
                raise ValueError("Milestone current baseline does not match history")
            rows["milestone_baselines"].extend(
                (pid, mid, entry["version"], _date(entry["date"])) for entry in history
            )
            rows["milestone_dependencies"].extend(
                (pid, mid, predecessor, position)
                for position, predecessor in enumerate(item["predecessors"], 1)
            )

        for rid, item in project["risks"].items():
            for field, allowed in (
                ("milestone_id", milestones), ("change_id", events), ("finance_ref", project["calculations"]),
            ):
                if item[field] is not None and item[field] not in allowed:
                    raise ValueError("Risk reference is outside this project or missing")
            rows["risks"].append((
                pid, rid, item["cause"], item["impact"], item["status"], item["action_status"],
                item["milestone_id"], item["change_id"], item["finance_ref"], item["owner"],
                _date(item["due_date"]), item["mitigation_action"], item["resolution_evidence"],
                datetime.fromisoformat(item["created_at"]), datetime.fromisoformat(item["updated_at"]),
            ))

        actual_events = {
            event["entity"]: event for event in project["changes"]
            if event["entity"].startswith("actual:") and event["field"] == "record"
        }
        for month, report in project["actuals"].items():
            comparison = project.get("actual_comparison", {}).get(month)
            event = actual_events.get(f"actual:{month}")
            if (not comparison or comparison["baseline_version"] not in baseline_versions
                    or not event or event["new"] != report or not report["values"]):
                raise ValueError("Actual report has missing or inconsistent version data")
            for key, item in report["values"].items():
                amount = None if item["value"] is None else Decimal(item["value"])
                rows["actual_entries"].append((
                    pid, _date(f"{month}-01"), event["forecast_version"], key, item["status"],
                    amount, comparison["baseline_version"], comparison["basis"].get(key), report["evidence"],
                ))
    return rows


def copy_and_verify(connect):
    """Return copied totals. Any mismatch rolls back the whole copy."""
    from psycopg.types.json import Jsonb

    with connect() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
        conn.execute("SET LOCAL lock_timeout = '2s'")
        conn.execute("SET LOCAL statement_timeout = '15s'")
        conn.execute("LOCK TABLE management.projects IN SHARE ROW EXCLUSIVE MODE")
        tables = ", ".join(f"management.{table}" for table in _COLUMNS)
        conn.execute(f"LOCK TABLE {tables} IN SHARE ROW EXCLUSIVE MODE")
        expected = _rows(PostgresRepository._load(conn))
        for table, columns in _COLUMNS.items():
            names = columns.split()
            fields = ", ".join(names)
            placeholders = ", ".join(["%s"] * len(names))
            values = expected[table]
            if values:
                args = values
                if table == "actual_entries":
                    args = [
                        (*row[:7], Jsonb(row[7]) if row[7] is not None else None, row[8])
                        for row in values
                    ]
                with conn.cursor() as cur:
                    cur.executemany(
                        f"INSERT INTO management.{table} ({fields}) VALUES ({placeholders}) "
                        "ON CONFLICT DO NOTHING", args,
                    )
            observed = list(conn.execute(f"SELECT {fields} FROM management.{table}"))
            # The first two columns may not uniquely identify a row. Use a
            # sortable, complete identity derived from the declared table key.
            width = {"milestone_baselines": 3, "milestone_dependencies": 3, "actual_entries": 4}.get(table, 2)
            def key(row):
                return row[:width]
            if sorted(observed, key=key) != sorted(values, key=key):
                raise ValueError(f"Backfill parity failed for {table}")
        return {table: len(values) for table, values in expected.items()}


def main():
    dsn = os.environ.get("PEAK_MANAGEMENT_BACKFILL_DSN")
    if not dsn:
        raise SystemExit("Configure PEAK_MANAGEMENT_BACKFILL_DSN for the approved target")
    import psycopg

    totals = copy_and_verify(lambda: psycopg.connect(dsn, connect_timeout=5))
    for table, count in totals.items():
        print(f"{table}: {count}")


if __name__ == "__main__":
    main()
