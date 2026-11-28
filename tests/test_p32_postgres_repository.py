"""P32 DB selection, integrity, cache and no-fallback contracts."""
from contextlib import contextmanager
import hashlib
import json

import pytest

from services.market_intelligence import repository
from services.review_ui.atlas_parcels import InventoryUnavailable
from services.review_ui import source_geo_postgres
from services.market_intelligence import adoption
from services.market_intelligence.snapshot import read_snapshot
from tests.test_p32_adoption import contract


@pytest.fixture(autouse=True)
def clear_cache():
    repository._database_snapshot.cache_clear()
    yield
    repository._database_snapshot.cache_clear()


def test_edition_is_explicit_and_cache_isolated(monkeypatch, tmp_path):
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    monkeypatch.setenv('URF_SOURCE_GEO_POSTGRES_DSN', 'fixture-db')
    monkeypatch.setenv('P32_MARKET_SNAPSHOT', str(tmp_path / 'must-not-be-read'))
    text = json.dumps({'schema_version': 1, 'sites': {'one': {'indicators': {}}}})
    digest = hashlib.sha256(text.encode()).hexdigest()
    calls = []

    class DB:
        def execute(self, query, params):
            calls.append(params)
            return self

        def fetchone(self):
            return (repository.SOURCE_ID, digest, 'observed', repository.SOURCE_ID,
                    'observed', {'text': text})

    @contextmanager
    def connection():
        yield DB()

    monkeypatch.setattr(source_geo_postgres, 'connection', connection)
    assert repository.get_sites() is None
    monkeypatch.setenv('URF_P32_SNAPSHOT_SHA256', digest)
    assert list(repository.get_sites()) == ['one']
    assert repository.get_sites() is not None and len(calls) == 1
    monkeypatch.setenv('URF_P32_SNAPSHOT_SHA256', '0' * 64)
    assert repository.get_sites() is None
    monkeypatch.setenv('URF_P32_SNAPSHOT_SHA256', digest)
    monkeypatch.setenv('URF_SOURCE_GEO_POSTGRES_DSN', 'another-db')
    assert repository.get_sites() is not None and len(calls) == 3


def test_corruption_and_failure_never_fall_back(monkeypatch):
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    monkeypatch.setenv('URF_SOURCE_GEO_POSTGRES_DSN', 'fixture-db')
    monkeypatch.setenv('URF_P32_SNAPSHOT_SHA256', '1' * 64)

    @contextmanager
    def unavailable():
        raise InventoryUnavailable('unavailable')
        yield

    monkeypatch.setattr(source_geo_postgres, 'connection', unavailable)
    assert repository.get_sites() is None


def test_unrelated_edition_change_and_replay_after_outage(contract, monkeypatch):
    c = contract
    sites = read_snapshot(c.snapshot)
    edition = ['1' * 64]
    monkeypatch.setattr(adoption, 'get_snapshot', lambda: (sites, edition[0]))
    status, preview = c.post('/market-price/preview', c.body)
    assert status == 200 and preview['state'] == 'eligible'
    command = dict(c.body, operation_id='edition-test', confirmed=True,
                   confirmation_token=preview['confirmation_token'])
    sites['unrelated'] = {'indicators': {'changed': True}}
    edition[0] = '2' * 64
    status, result = c.post('/market-price/apply', command)
    assert status == 200
    monkeypatch.setattr(adoption, 'database_selection', lambda: ('db', '2' * 64))
    monkeypatch.setattr(adoption, 'get_snapshot', lambda: (None, None))
    assert c.post('/market-price/apply', command) == (200, result)


def test_db_configuration_change_after_prefetch_fails_atomically(contract, monkeypatch):
    c = contract
    sites = read_snapshot(c.snapshot)
    monkeypatch.setattr(adoption, 'get_snapshot', lambda: (sites, 'a' * 64))
    status, preview = c.post('/market-price/preview', c.body)
    assert status == 200 and preview['state'] == 'eligible'
    before = c.store.get(c.envelope['session_id'])
    selections = iter([('db', 'a' * 64), ('db', 'b' * 64)])
    monkeypatch.setattr(adoption, 'database_selection', lambda: next(selections))
    command = dict(c.body, operation_id='selection-race', confirmed=True,
                   confirmation_token=preview['confirmation_token'])
    assert c.post('/market-price/apply', command) == (409, {'error': 'market_evidence_changed'})
    assert c.store.get(c.envelope['session_id']) == before


@pytest.mark.parametrize('change,expected', [
    ('approval_ref', 'market_price_confirmation_changed'),
    ('approval_metadata', 'market_price_confirmation_changed'),
    ('revoked', 'approved_market_price_unavailable'),
    ('price', 'approved_market_price_unavailable'),
    ('sample', 'market_sample_not_approved'),
])
def test_changed_approval_cannot_reuse_confirmation(contract, monkeypatch, change, expected):
    c = contract
    sites = read_snapshot(c.snapshot)
    monkeypatch.setattr(adoption, 'get_snapshot', lambda: (sites, 'a' * 64))
    status, preview = c.post('/market-price/preview', c.body)
    assert status == 200 and preview['state'] == 'eligible'
    command = dict(c.body, operation_id='approval-test', confirmed=True,
                   confirmation_token=preview['confirmation_token'])
    approval = sites['sample']['_approved_adoption']
    if change == 'approval_ref':
        approval['approval_ref'] = 'different-approval'
    elif change == 'approval_metadata':
        approval['extra_review_marker'] = 'changed'
    elif change == 'revoked':
        approval['state'] = 'revoked'
    elif change == 'price':
        approval['price_krw'] += 1
    else:
        approval['sample_version'] = 'f' * 64
    assert c.post('/market-price/apply', command) == (409, {'error': expected})


def test_approval_changed_before_preview_requires_current_explicit_confirmation(contract, monkeypatch):
    c = contract
    sites = read_snapshot(c.snapshot)
    monkeypatch.setattr(adoption, 'get_snapshot', lambda: (sites, 'b' * 64))
    # The evidence version intentionally excludes approval. Preview must display
    # and confirm the current approval, never silently apply the prior one.
    sites['sample']['_approved_adoption']['approval_ref'] = 'newly-reviewed-approval'
    status, preview = c.post('/market-price/preview', c.body)
    assert status == 200 and preview['state'] == 'eligible'
    assert preview['candidate']['approval_ref'] == 'newly-reviewed-approval'
    command = dict(c.body, operation_id='current-approval', confirmed=True,
                   confirmation_token=preview['confirmation_token'])
    status, result = c.post('/market-price/apply', command)
    assert status == 200
    assert result['view']['request']['p32_price_adoption']['approval_ref'] == 'newly-reviewed-approval'
