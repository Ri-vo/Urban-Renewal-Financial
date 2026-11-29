from copy import deepcopy
from pathlib import Path

from services.data_adapter.service import read_json
from services.review_ui import evidence_packets, legal_history, legal_notices, legal_packets
from services.review_ui.sources import inspect


def test_legal_db_matches_without_runtime_documents(monkeypatch):
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    source = inspect('recorded')['response']
    expected = deepcopy(source['legal_notice_evidence'])
    docs = {name: read_json(legal_packets.ROOT / name) for name in legal_packets.HASHES}
    hub = (read_json(legal_history.HUB_BASELINE), read_json(legal_history.HUB_CURRENT))
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    monkeypatch.setattr(legal_packets, 'database_documents', lambda names: {name: docs[name] for name in names})
    monkeypatch.setattr(evidence_packets, 'buildinghub_captures', lambda: hub)
    missing = Path('E:/missing-legal-test')
    monkeypatch.setattr(legal_notices, 'ROOT', missing)
    monkeypatch.setattr(legal_history, 'ROOT', missing)
    assert legal_notices.attach_legal_notices(deepcopy(source))['legal_notice_evidence'] == expected


def test_legal_db_failure_does_not_use_file_evidence(monkeypatch):
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    source = inspect('recorded')['response']
    assert 'legal_notice_evidence' in source
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    monkeypatch.delenv('URF_SOURCE_GEO_POSTGRES_DSN', raising=False)
    assert 'legal_notice_evidence' not in legal_notices.attach_legal_notices(source)


def test_missing_extended_evidence_preserves_legacy_notices(monkeypatch):
    from services.review_ui.atlas_parcels import InventoryUnavailable
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    source = inspect('recorded')['response']
    docs = {name: read_json(legal_packets.ROOT / name) for name in legal_packets.HASHES}
    hub = (read_json(legal_history.HUB_BASELINE), read_json(legal_history.HUB_CURRENT))
    def get(names):
        if names[0].startswith('experiments/'):
            raise InventoryUnavailable('source_geo_evidence_missing')
        return {name: docs[name] for name in names}
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    monkeypatch.setattr(legal_packets, 'database_documents', get)
    monkeypatch.setattr(evidence_packets, 'buildinghub_captures', lambda: hub)
    result = legal_notices.attach_legal_notices(deepcopy(source))['legal_notice_evidence']
    assert len(result['notices']) == 2
    assert 'history' not in result


def test_recorded_site_uses_database_without_runtime_files(monkeypatch):
    from services.data_adapter import service as adapter
    from services.review_ui.atlas_parcels import InventoryUnavailable
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    expected = adapter.DataService(now='2026-11-06T00:00:00+00:00').query('sites', mode='recorded')
    name = 'services/data_adapter/_r3/data/processed/atlas_contract_sample.json'
    payload = read_json(legal_packets.ROOT / name)
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    monkeypatch.setattr(adapter, 'ROOT', Path('E:/missing-b1-site'))
    monkeypatch.setattr(legal_packets, 'database_documents', lambda names: {name: payload})
    assert adapter.DataService(now='2026-11-06T00:00:00+00:00').query('sites', mode='recorded') == expected
    def unavailable(names):
        raise InventoryUnavailable('source_geo_unavailable')
    monkeypatch.setattr(legal_packets, 'database_documents', unavailable)
    assert adapter.DataService().query('sites', mode='recorded')['state'] == 'source_failure'


def test_legal_failure_diagnostics_are_safe(monkeypatch, caplog):
    from services.review_ui.atlas_parcels import InventoryUnavailable
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    source = inspect('recorded')['response']
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    for code, category in [('source_geo_evidence_missing', 'missing'),
                           ('source_geo_unavailable', 'unavailable'),
                           ('source_geo_evidence_mismatch', 'integrity')]:
        def fail(names):
            raise InventoryUnavailable(code)
        monkeypatch.setattr(legal_packets, 'database_documents', fail)
        caplog.clear()
        assert 'legal_notice_evidence' not in legal_notices.attach_legal_notices(deepcopy(source))
        assert f'legal evidence notices: {category}' in caplog.text
