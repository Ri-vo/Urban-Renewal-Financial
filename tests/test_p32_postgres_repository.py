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


def test_confirmation_edition_change_and_replay_after_outage(contract, monkeypatch):
    c = contract
    sites = read_snapshot(c.snapshot)
    edition = ['1' * 64]
    monkeypatch.setattr(adoption, 'get_snapshot', lambda: (sites, edition[0]))
    status, preview = c.post('/market-price/preview', c.body)
    assert status == 200 and preview['state'] == 'eligible'
    command = dict(c.body, operation_id='edition-test', confirmed=True,
                   confirmation_token=preview['confirmation_token'])
    edition[0] = '2' * 64
    assert c.post('/market-price/apply', command) == (409, {'error': 'market_price_confirmation_changed'})
    edition[0] = '1' * 64
    status, result = c.post('/market-price/apply', command)
    assert status == 200
    monkeypatch.setattr(adoption, 'get_snapshot', lambda: (None, None))
    assert c.post('/market-price/apply', command) == (200, result)
