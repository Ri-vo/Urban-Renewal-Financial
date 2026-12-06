from contextlib import contextmanager

import pytest

from services.management.postgres_repository import PostgresRepository, _json
from services.management.repository import MemoryRepository
from services.management.service import ManagementError, ManagementService
from services.management.test_store import registration


def test_memory_reads_are_isolated_and_preserve_service_contracts():
    repo = MemoryRepository()
    service = ManagementService(repo)
    a, _ = service.register(registration('a'))
    b, _ = service.register(registration('b'))
    with repo.read(a['id']) as state:
        assert list(state['projects']) == [a['id']]
        state['projects'][a['id']]['registration']['proposal_id'] = 'tampered'
    assert service.get(a['id']) == a
    assert service.listing('b') == [b]
    assert len(service.history(a['id'])) == 1
    other = ManagementService(repo.for_workspace('a' * 64))
    with pytest.raises(ManagementError, match='not_found'):
        other.get(a['id'])


def test_postgres_read_uses_one_repeatable_read_scope_and_project_bound_queries():
    project = dict(id='project-a', registration={'proposal_id': 'proposal-a'}, calculations={},
                   milestones={}, forecast={}, baseline_version=1, forecast_version=1,
                   baselines=[{'version': 1}], changes=[{'id': 'event'}])
    calls = []

    class Connection:
        def execute(self, sql, params=None):
            calls.append((sql, params))
            if 'FROM management.projects WHERE' in sql:
                assert params == ['a' * 64, 'project-a']
                return [('project-a', 'proposal-a', 1, 1, _json({k: v for k, v in project.items()
                        if k not in ('id', 'baselines', 'changes', 'forecast', 'baseline_version', 'forecast_version')}))]
            if 'management.baselines h' in sql:
                return [('project-a', _json({'version': 1}))]
            if 'management.forecasts f' in sql:
                return [('project-a', '{}')]
            if 'management.change_events h' in sql:
                return [('project-a', _json({'id': 'event'}))]
            return []

    @contextmanager
    def connect():
        yield Connection()

    repo = PostgresRepository(connect, workspace='a' * 64)
    with repo.read('project-a') as state:
        assert state['projects']['project-a']['baselines'] == [{'version': 1}]
        assert state['projects']['project-a']['changes'] == []
    assert calls[0][0] == 'SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY'
    assert not any('LOCK TABLE' in sql or 'change_events' in sql or sql.startswith('INSERT') for sql, _ in calls)
    for sql, params in calls:
        if 'JOIN management.projects' in sql or 'JOIN management.forecasts' in sql:
            assert 'ANY(%s)' in sql and params == ('a' * 64, ['project-a'])
    calls.clear()
    with repo.read('project-a', history=True) as state:
        assert state['projects']['project-a']['changes'] == [{'id': 'event'}]
