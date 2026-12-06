"""Copy legacy business state into 0004 tables and verify the copy atomically."""
from datetime import date, datetime, timezone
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
_KEY_WIDTHS = {"milestone_baselines": 3, "milestone_dependencies": 3, "actual_entries": 4}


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


def _insert_rows(conn, table, rows, *, ignore_conflicts=False):
    if not rows:
        return
    from psycopg.types.json import Jsonb

    names = _COLUMNS[table].split()
    fields = ", ".join(names)
    placeholders = ", ".join(["%s"] * len(names))
    if table == "actual_entries":
        rows = [(*row[:7], Jsonb(row[7]) if row[7] is not None else None, row[8]) for row in rows]
    conflict = " ON CONFLICT DO NOTHING" if ignore_conflicts else ""
    with conn.cursor() as cur:
        cur.executemany(f"INSERT INTO management.{table} ({fields}) VALUES ({placeholders}){conflict}", rows)


def _verify_rows(conn, expected, project_ids):
    verified = {}
    if not project_ids:
        return {table: [] for table in _COLUMNS}
    for table, columns in _COLUMNS.items():
        fields = ", ".join(columns.split())
        query = f"SELECT {fields} FROM management.{table}"
        observed = list(conn.execute(query + " WHERE project_id = ANY(%s)", (list(project_ids),)))
        if _ordered(table, observed) != _ordered(table, expected[table]):
            raise ValueError(f"Backfill parity failed for {table}")
        verified[table] = observed
    return verified


def _ordered(table, rows):
    width = _KEY_WIDTHS.get(table, 2)
    return sorted(rows, key=lambda row: row[:width])


def _iso(value):
    return value.isoformat() if value is not None else None


def read_verified_business_tables(conn, state):
    """Read the five projections after verifying parity with the rollback copy."""
    rows = _verify_rows(conn, _rows(state), state["projects"])
    projects = state["projects"]
    for pid, mid, name, category, status, forecast, actual, owner, evidence in rows["milestones"]:
        projects[pid]["milestones"][mid] = dict(
            id=mid, name=name, category=category, status=status, forecast_date=_iso(forecast),
            actual_date=_iso(actual), owner=owner, evidence=evidence, baseline_version=None,
            baseline_date=None, baseline_history=[], predecessors=[],
        )
    for pid, mid, version, day in sorted(rows["milestone_baselines"], key=lambda row: row[:3]):
        milestone = projects[pid]["milestones"][mid]
        milestone.update(baseline_version=version, baseline_date=_iso(day))
        milestone["baseline_history"].append(dict(version=version, date=_iso(day)))
    for pid, mid, predecessor, _ in sorted(rows["milestone_dependencies"], key=lambda row: (row[0], row[1], row[3])):
        projects[pid]["milestones"][mid]["predecessors"].append(predecessor)
    for pid, rid, *values in rows["risks"]:
        keys = _COLUMNS["risks"].split()[2:]
        risk = dict(zip(keys, values), id=rid)
        risk["due_date"] = _iso(risk["due_date"])
        for field in ("created_at", "updated_at"):
            risk[field] = risk[field].astimezone(timezone.utc).isoformat()
        projects[pid]["risks"][rid] = risk
    for pid, month, _, account, status, amount, version, basis, evidence in rows["actual_entries"]:
        project = projects[pid]
        month_key = month.isoformat()[:7]
        report = project["actuals"][month_key]
        report["evidence"] = evidence
        report["values"][account] = dict(status=status, value=int(amount) if amount is not None else None)
        comparison = project["actual_comparison"][month_key]
        comparison["baseline_version"] = version
        if basis is not None:
            comparison["basis"][account] = basis


def sync_changed_projects(conn, before, state):
    """Mirror changed projections within the repository's existing transaction and lock."""
    for pid, project in state["projects"].items():
        previous = before["projects"].get(pid)
        if previous == project:
            continue
        old_rows = _rows({"projects": {pid: previous} if previous else {}})
        new_rows = _rows({"projects": {pid: project}})
        _verify_rows(conn, old_rows, [pid])
        for table, rows in new_rows.items():
            if _ordered(table, rows) == _ordered(table, old_rows[table]):
                continue
            conn.execute(f"DELETE FROM management.{table} WHERE project_id = %s", (pid,))
            _insert_rows(conn, table, rows)


def copy_and_verify(connect, *, workspace=""):
    """Return copied totals. Any mismatch rolls back the whole copy."""
    repository = PostgresRepository(connect, workspace=workspace)
    with connect() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
        conn.execute("SET LOCAL lock_timeout = '2s'")
        conn.execute("SET LOCAL statement_timeout = '15s'")
        conn.execute("SELECT set_config('peak.workspace_scope', %s, true)", ('scope:' + workspace,))
        conn.execute("LOCK TABLE management.projects IN SHARE ROW EXCLUSIVE MODE")
        tables = ", ".join(f"management.{table}" for table in _COLUMNS)
        conn.execute(f"LOCK TABLE {tables} IN SHARE ROW EXCLUSIVE MODE")
        state = repository._load(conn)
        expected = _rows(state)
        for table, values in expected.items():
            _insert_rows(conn, table, values, ignore_conflicts=True)
        _verify_rows(conn, expected, state["projects"])
        return {table: len(values) for table, values in expected.items()}


def main():
    dsn = os.environ.get("PEAK_MANAGEMENT_BACKFILL_DSN")
    if not dsn:
        raise SystemExit("Configure PEAK_MANAGEMENT_BACKFILL_DSN for the approved target")
    import psycopg

    totals = copy_and_verify(lambda: psycopg.connect(dsn, connect_timeout=5),
                             workspace=os.environ.get("PEAK_MANAGEMENT_BACKFILL_WORKSPACE", ""))
    for table, count in totals.items():
        print(f"{table}: {count}")


if __name__ == "__main__":
    main()
