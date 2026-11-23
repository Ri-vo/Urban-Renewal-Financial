"""Durable management records. Input is caller-supplied and unverified."""
import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _now():
    return datetime.now(timezone.utc).isoformat()


class ManagementError(Exception):
    def __init__(self, code, status=400):
        self.code, self.status = code, status
        super().__init__(code)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


class Store:
    def __init__(self, path):
        self.path = str(path)
        with self.connect() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS projects(
                id TEXT PRIMARY KEY, proposal_id TEXT UNIQUE NOT NULL, registration TEXT NOT NULL,
                baseline_version INTEGER NOT NULL, forecast_version INTEGER NOT NULL,
                forecast TEXT NOT NULL, created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS baselines(
                project_id TEXT NOT NULL REFERENCES projects(id), version INTEGER NOT NULL,
                snapshot TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL,
                PRIMARY KEY(project_id,version));
            CREATE TRIGGER IF NOT EXISTS baseline_no_update BEFORE UPDATE ON baselines BEGIN SELECT RAISE(ABORT,'immutable_baseline'); END;
            CREATE TRIGGER IF NOT EXISTS baseline_no_delete BEFORE DELETE ON baselines BEGIN SELECT RAISE(ABORT,'immutable_baseline'); END;
            CREATE TABLE IF NOT EXISTS changes(
                id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
                entity TEXT NOT NULL, field TEXT NOT NULL, previous TEXT NOT NULL, new TEXT NOT NULL,
                baseline_version INTEGER NOT NULL, forecast_version INTEGER NOT NULL,
                reason TEXT NOT NULL, evidence TEXT, impacts TEXT NOT NULL, created_at TEXT NOT NULL);
            ''')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:
                yield db
        finally:
            db.close()

    def _project(self, db, project_id):
        row = db.execute('SELECT * FROM projects WHERE id=?', (project_id,)).fetchone()
        if row is None:
            raise ManagementError('not_found', 404)
        return row

    def register(self, body):
        required = {'proposal_id', 'site', 'plan_ref', 'scenario_ref', 'source_snapshot',
                    'provenance', 'management_start_date', 'baseline'}
        if set(body) - (required | {'owner'}) or not required <= set(body):
            raise ManagementError('invalid_registration')
        if not all(_text(body[k]) for k in ('proposal_id', 'plan_ref', 'scenario_ref', 'management_start_date')):
            raise ManagementError('invalid_registration')
        if not all(isinstance(body[k], dict) and body[k] for k in ('site', 'source_snapshot', 'provenance', 'baseline')):
            raise ManagementError('invalid_registration')
        if 'owner' in body and body['owner'] is not None and not _text(body['owner']):
            raise ManagementError('invalid_registration')
        try:
            datetime.strptime(body['management_start_date'], '%Y-%m-%d')
        except ValueError:
            raise ManagementError('invalid_registration') from None
        serialized = _json(body)
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM projects WHERE proposal_id=?', (body['proposal_id'],)).fetchone()
            if row:
                if row['registration'] != serialized:
                    raise ManagementError('proposal_conflict', 409)
                return self._view(row), False
            project_id = uuid.uuid4().hex
            now = _now()
            baseline = _json(body['baseline'])
            db.execute('INSERT INTO projects VALUES(?,?,?,?,?,?,?)',
                       (project_id, body['proposal_id'], serialized, 1, 1, baseline, now))
            db.execute('INSERT INTO baselines VALUES(?,?,?,?,?)', (project_id, 1, baseline, 'registration', now))
            row = self._project(db, project_id)
            self._change(db, row, 'project', 'registration', None, body, 'registration', None, [])
            return self._view(row), True

    @staticmethod
    def _view(row):
        return {'id': row['id'], 'registration': json.loads(row['registration']),
                'baseline_version': row['baseline_version'], 'forecast_version': row['forecast_version'],
                'forecast': json.loads(row['forecast']), 'created_at': row['created_at']}

    def get(self, project_id):
        with self.connect() as db:
            return self._view(self._project(db, project_id))

    def listing(self, proposal_id=None):
        with self.connect() as db:
            if proposal_id is None:
                rows = db.execute('SELECT * FROM projects ORDER BY created_at,id').fetchall()
            else:
                rows = db.execute('SELECT * FROM projects WHERE proposal_id=?', (proposal_id,)).fetchall()
            return [self._view(row) for row in rows]

    def baseline(self, project_id, version):
        with self.connect() as db:
            self._project(db, project_id)
            row = db.execute('SELECT * FROM baselines WHERE project_id=? AND version=?', (project_id, version)).fetchone()
            if row is None:
                raise ManagementError('not_found', 404)
            return {'version': row['version'], 'snapshot': json.loads(row['snapshot']),
                    'reason': row['reason'], 'created_at': row['created_at']}

    def _change(self, db, row, entity, field, previous, new, reason, evidence, impacts):
        db.execute('INSERT INTO changes VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                   (uuid.uuid4().hex, row['id'], entity, field, _json(previous), _json(new),
                    row['baseline_version'], row['forecast_version'], reason,
                    evidence, _json(impacts), _now()))

    def revise(self, project_id, body, baseline=False):
        required = {'expected_version', 'snapshot', 'reason'}
        if set(body) - (required | {'evidence'}) or not required <= set(body) or type(body['expected_version']) is not int or not isinstance(body['snapshot'], dict) or not _text(body['reason']):
            raise ManagementError('invalid_revision')
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = self._project(db, project_id)
            key = 'baseline_version' if baseline else 'forecast_version'
            if row[key] != body['expected_version']:
                raise ManagementError('version_conflict', 409)
            version = row[key] + 1
            if baseline:
                previous = json.loads(db.execute('SELECT snapshot FROM baselines WHERE project_id=? AND version=?', (project_id, row[key])).fetchone()[0])
                db.execute('INSERT INTO baselines VALUES(?,?,?,?,?)', (project_id, version, _json(body['snapshot']), body['reason'], _now()))
                db.execute('UPDATE projects SET baseline_version=? WHERE id=?', (version, project_id))
            else:
                previous = json.loads(row['forecast'])
                db.execute('UPDATE projects SET forecast_version=?,forecast=? WHERE id=?', (version, _json(body['snapshot']), project_id))
            updated = self._project(db, project_id)
            self._change(db, updated, 'baseline' if baseline else 'forecast', 'snapshot', previous,
                         body['snapshot'], body['reason'], body.get('evidence'), [])
            return self._view(updated)

    def history(self, project_id):
        with self.connect() as db:
            self._project(db, project_id)
            rows = db.execute('SELECT * FROM changes WHERE project_id=? ORDER BY rowid', (project_id,)).fetchall()
            return [{**dict(row), 'previous': json.loads(row['previous']), 'new': json.loads(row['new']),
                     'impacts': json.loads(row['impacts'])} for row in rows]
