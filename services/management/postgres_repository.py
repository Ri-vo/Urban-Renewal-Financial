"""Opt-in PostgreSQL storage for the existing management transaction contract."""
from contextlib import contextmanager
from copy import deepcopy
from json import dumps
from pathlib import Path


def _json(value):
    return dumps(value, ensure_ascii=False, allow_nan=False)


class PostgresRepository:
    """Serialize complete-state transactions across all app processes.

    A database table lock is intentionally coarse for this first adapter.
    All writers must use this protocol. No migration runs on connection.
    """

    def __init__(self, connect):
        self._connect = connect

    @classmethod
    def from_dsn(cls, dsn):
        import psycopg

        return cls(lambda: psycopg.connect(dsn, connect_timeout=5))

    @contextmanager
    def transaction(self):
        with self._connect() as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            conn.execute("LOCK TABLE management.projects IN SHARE ROW EXCLUSIVE MODE")
            state = self._load(conn)
            before = deepcopy(state)
            yield state
            self._save(conn, before, state)

    @staticmethod
    def _load(conn):
        projects, proposals = {}, {}
        for pid, proposal, baseline, forecast, payload in conn.execute(
            "SELECT project_id, proposal_id, baseline_version, forecast_version, payload "
            "FROM management.projects ORDER BY registration_order"
        ):
            projects[pid] = dict(payload, id=pid, baseline_version=baseline,
                                 forecast_version=forecast, baselines=[], changes=[])
            proposals[proposal] = pid
        for table, field, order in (
            ("baselines", "baselines", "version"),
            ("change_events", "changes", "position"),
        ):
            for pid, payload in conn.execute(
                f"SELECT project_id, payload FROM management.{table} ORDER BY project_id, {order}"
            ):
                projects[pid][field].append(payload)
        for pid, snapshot in conn.execute(
            "SELECT p.project_id, f.snapshot FROM management.projects p "
            "JOIN management.forecasts f ON f.project_id = p.project_id "
            "AND f.version = p.forecast_version"
        ):
            projects[pid]["forecast"] = snapshot
        if any("forecast" not in p or len(p["baselines"]) != p["baseline_version"] for p in projects.values()):
            raise ValueError("Missing management version data")
        return {"projects": projects, "proposals": proposals}

    @staticmethod
    def _save(conn, before, state):
        projects, previous = state["projects"], before["projects"]
        proposals = {p["registration"]["proposal_id"]: pid for pid, p in projects.items()}
        if (not previous.keys() <= projects.keys() or len(proposals) != len(projects)
                or proposals != state["proposals"]):
            raise ValueError("Invalid project or proposal index")
        for pid, p in projects.items():
            old = previous.get(pid)
            if old == p:
                continue
            if p["id"] != pid or (old and old["registration"] != p["registration"]):
                raise ValueError("Project registration is immutable")
            baseline, forecast = p["baseline_version"], p["forecast_version"]
            payload = {k: v for k, v in p.items() if k not in (
                "id", "baseline_version", "forecast_version", "baselines", "forecast", "changes"
            )}
            conn.execute(
                "INSERT INTO management.projects "
                "(project_id, proposal_id, baseline_version, forecast_version, payload) "
                "VALUES (%s, %s, %s, %s, %s::json) ON CONFLICT (project_id) DO UPDATE SET "
                "baseline_version = EXCLUDED.baseline_version, "
                "forecast_version = EXCLUDED.forecast_version, payload = EXCLUDED.payload",
                (pid, p["registration"]["proposal_id"], baseline, forecast, _json(payload)),
            )
            old_baselines = old["baselines"] if old else []
            old_changes = old["changes"] if old else []
            if p["baselines"][:len(old_baselines)] != old_baselines or p["changes"][:len(old_changes)] != old_changes:
                raise ValueError("Historical records are immutable")
            if [b["version"] for b in p["baselines"]] != list(range(1, baseline + 1)):
                raise ValueError("Invalid baseline revision sequence")
            for item in p["baselines"][len(old_baselines):]:
                conn.execute("INSERT INTO management.baselines VALUES (%s, %s, %s::json)",
                             (pid, item["version"], _json(item)))
            old_version = old["forecast_version"] if old else 0
            if forecast == old_version and old and p["forecast"] == old["forecast"]:
                pass
            elif forecast == old_version + 1:
                conn.execute("INSERT INTO management.forecasts VALUES (%s, %s, %s::json)",
                             (pid, forecast, _json(p["forecast"])))
            else:
                raise ValueError("Invalid forecast revision sequence")
            for position, event in enumerate(p["changes"][len(old_changes):], len(old_changes) + 1):
                if event["project_id"] != pid:
                    raise ValueError("Event belongs to another project")
                conn.execute("INSERT INTO management.change_events VALUES (%s, %s, %s, %s::json)",
                             (pid, position, event["id"], _json(event)))
