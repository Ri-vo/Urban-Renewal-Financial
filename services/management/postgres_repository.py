"""Opt-in PostgreSQL storage for the existing management transaction contract."""
from contextlib import contextmanager
from copy import deepcopy
from decimal import Decimal
from json import dumps, loads
import os
import re


_TAG = "$peak_value"


def _encode(value):
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Non-finite management decimal")
        return {_TAG: ["decimal", str(value)]}
    if isinstance(value, dict):
        mapped = {key: _encode(item) for key, item in value.items()}
        # Keep a user-provided key distinct from a storage type marker.
        if _TAG in value:
            return {_TAG: ["object", list(mapped.items())]}
        return mapped
    if isinstance(value, (list, tuple)):
        return [_encode(item) for item in value]
    return value


def _object_hook(value):
    if len(value) == 1 and _TAG in value:
        kind, payload = value[_TAG]
        if kind == "decimal":
            return Decimal(payload)
        if kind == "object":
            return dict(payload)
        raise ValueError("Unknown management storage type")
    return value


def _json(value):
    return dumps(_encode(value), ensure_ascii=False, allow_nan=False)


def _from_json(value):
    return loads(value, object_hook=_object_hook)


class PostgresRepository:
    """Serialize complete-state transactions across all app processes.

    A database table lock is intentionally coarse for this first adapter.
    All writers must use this protocol. No migration runs on connection.
    """

    def __init__(self, connect, *, workspace='', mirror_business_tables=False, read_business_tables=False):
        self._connect = connect
        if workspace and not re.fullmatch(r'[0-9a-f]{64}', workspace):
            raise ValueError('Invalid workspace scope')
        self._workspace = workspace
        self._read_business_tables = read_business_tables
        self._mirror_business_tables = mirror_business_tables or read_business_tables

    def for_workspace(self, workspace):
        if not re.fullmatch(r'[0-9a-f]{64}', workspace):
            raise ValueError('Invalid workspace scope')
        return PostgresRepository(self._connect, workspace=workspace,
                                  mirror_business_tables=self._mirror_business_tables,
                                  read_business_tables=self._read_business_tables)

    @classmethod
    def from_dsn(cls, dsn):
        import psycopg

        return cls(lambda: psycopg.connect(dsn, connect_timeout=5),
                   mirror_business_tables=os.environ.get('URF_MANAGEMENT_MIRROR_BUSINESS_TABLES') == '1',
                   read_business_tables=os.environ.get('URF_MANAGEMENT_READ_BUSINESS_TABLES') == '1')

    @contextmanager
    def transaction(self):
        with self._connect() as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            conn.execute("SET LOCAL lock_timeout = '2s'")
            conn.execute("SET LOCAL statement_timeout = '15s'")
            conn.execute("SELECT set_config('peak.workspace_scope', %s, true)", ('scope:' + self._workspace,))
            conn.execute("LOCK TABLE management.projects IN SHARE ROW EXCLUSIVE MODE")
            state = self._load(conn)
            if self._mirror_business_tables:
                from .backfill_business_tables import read_verified_business_tables
                read_verified_business_tables(conn, state)
            before = deepcopy(state)
            yield state
            self._save(conn, before, state)
            if self._mirror_business_tables and before != state:
                from .backfill_business_tables import sync_changed_projects
                sync_changed_projects(conn, before, state)

    @contextmanager
    def read(self, project_id=None, *, history=False, proposal_id=None):
        with self._connect() as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            conn.execute("SET LOCAL lock_timeout = '2s'")
            conn.execute("SET LOCAL statement_timeout = '15s'")
            conn.execute("SELECT set_config('peak.workspace_scope', %s, true)", ('scope:' + self._workspace,))
            state = self._load(conn, project_id=project_id,
                               history=history or self._read_business_tables, proposal_id=proposal_id)
            if self._read_business_tables:
                from .backfill_business_tables import read_verified_business_tables
                read_verified_business_tables(conn, state)
                if not history:
                    for project in state['projects'].values():
                        project['changes'] = []
            yield state

    def _load(self, conn, *, project_id=None, history=True, proposal_id=None):
        projects, proposals = {}, {}
        clause, params = "workspace_id=%s", [self._workspace]
        if project_id is not None:
            clause += " AND project_id=%s"
            params.append(project_id)
        if proposal_id is not None:
            clause += " AND proposal_id=%s"
            params.append(proposal_id)
        for pid, proposal, baseline, forecast, payload in conn.execute(
            "SELECT project_id, proposal_id, baseline_version, forecast_version, payload::text "
            f"FROM management.projects WHERE {clause} ORDER BY registration_order",
            params,
        ):
            projects[pid] = dict(_from_json(payload), id=pid, baseline_version=baseline,
                                 forecast_version=forecast, baselines=[], changes=[])
            proposals[proposal] = pid
        if not projects:
            return {"projects": projects, "proposals": proposals}
        ids = list(projects)
        tables = [("baselines", "baselines", "version")]
        if history:
            tables.append(("change_events", "changes", "position"))
        for table, field, order in tables:
            for pid, payload in conn.execute(
                f"SELECT h.project_id, h.payload::text FROM management.{table} h "
                f"JOIN management.projects p ON p.project_id=h.project_id "
                f"WHERE p.workspace_id=%s AND p.project_id=ANY(%s) ORDER BY h.project_id, h.{order}",
                (self._workspace, ids),
            ):
                projects[pid][field].append(_from_json(payload))
        for pid, snapshot in conn.execute(
            "SELECT p.project_id, f.snapshot::text FROM management.projects p "
            "JOIN management.forecasts f ON f.project_id = p.project_id "
            "AND f.version = p.forecast_version WHERE p.workspace_id=%s AND p.project_id=ANY(%s)",
            (self._workspace, ids),
        ):
            projects[pid]["forecast"] = _from_json(snapshot)
        if any("forecast" not in p or len(p["baselines"]) != p["baseline_version"] for p in projects.values()):
            raise ValueError("Missing management version data")
        return {"projects": projects, "proposals": proposals}

    def _save(self, conn, before, state):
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
            updated = conn.execute(
                "INSERT INTO management.projects AS target "
                "(project_id, workspace_id, proposal_id, baseline_version, forecast_version, payload) "
                "VALUES (%s, %s, %s, %s, %s, %s::json) ON CONFLICT (project_id) DO UPDATE SET "
                "baseline_version = EXCLUDED.baseline_version, "
                "forecast_version = EXCLUDED.forecast_version, payload = EXCLUDED.payload "
                "WHERE target.workspace_id = EXCLUDED.workspace_id",
                (pid, self._workspace, p["registration"]["proposal_id"], baseline, forecast, _json(payload)),
            )
            if updated.rowcount != 1:
                raise ValueError("Project ownership conflict")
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
