"""Package D integration against the existing application and an isolated store."""
import json
import os
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest

from services.management.repository import MemoryRepository
from services.management.service import ManagementService
from services.review_ui.server import Handler
from services.review_ui import identification
from services.source_geo.batch_identification import save_snapshot, read_snapshot, for_official
from services.source_geo.redevelopment_seed import CATALOG_EDITION


def test_snapshot_cache_refresh_and_official_reference(tmp_path, monkeypatch):
    catalog_id = CATALOG_EDITION + ':495'
    result = {'contract_version':'batch-identification-v1', 'catalog_editions':[CATALOG_EDITION],
              'results':[{'dataset':'test:authority', 'edition':'official-v1', 'record_id':'official-1',
                'status':'verified', 'source_status':'observed', 'provenance':{'ref':'official-v1'},
                'observation':{'name':'test'}, 'official_identifiers':[{'authority':'agency','value':'id-1'}],
                'candidates':[{'catalog_id':catalog_id}]}],
              'by_catalog':{catalog_id:[0]}, 'by_official':{'["agency","id-1"]':[0]}}
    path = tmp_path / 'snapshot.json'
    save_snapshot(result, path)
    assert for_official(read_snapshot(path), 'agency', 'id-1')[0]['status'] == 'verified'
    monkeypatch.setenv('URF_IDENTIFICATION_SNAPSHOT_FILE', str(path))
    identification._cache.clear()
    first = identification.project_relationships(catalog_id)
    assert first['state'] == 'ready' and first['relationships'][0]['status'] == 'verified'
    assert first['relationships'][0]['official_identifiers'][0]['authority'] == 'agency'
    assert first['catalog_edition'] == CATALOG_EDITION
    assert identification.project_relationships(catalog_id) == first
    path.unlink()
    assert identification.project_relationships(catalog_id)['state'] == 'unavailable'
    identification._cache.clear()
    assert identification.project_relationships(catalog_id)['state'] == 'unavailable'
    identification._cache.clear()


@pytest.mark.parametrize('storage', ['file', 'postgres'])
def test_catalog_project_session_and_uncalculated_management_reopen(monkeypatch, storage):
    repository = MemoryRepository()
    if storage == 'postgres':
        source_dsn = os.environ.get('URF_PACKAGE_D_SOURCE_TEST_DSN')
        business_dsn = os.environ.get('URF_PACKAGE_D_BUSINESS_TEST_DSN')
        if not source_dsn or not business_dsn:
            pytest.skip('requires disposable Package D Source & Geo and Management databases')
        import psycopg
        from services.management.postgres_repository import PostgresRepository

        with psycopg.connect(business_dsn) as db:
            assert db.execute('SELECT current_database()').fetchone() == ('urf_package_d_business_test',)
        monkeypatch.setenv('URF_SOURCE_GEO_POSTGRES_DSN', source_dsn)
        repository = PostgresRepository.from_dsn(business_dsn).for_workspace('d' * 64)
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', storage)
    monkeypatch.delenv('URF_IDENTIFICATION_SNAPSHOT_FILE', raising=False)
    identification._cache.clear()
    server = ThreadingHTTPServer(('127.0.0.1',0), Handler)
    server.management_service = ManagementService(repository)
    thread = Thread(target=server.serve_forever, daemon=True); thread.start()
    base = f'http://127.0.0.1:{server.server_port}'
    def get(path):
        with urlopen(base + path, timeout=10) as response: return json.load(response)
    def post(path, body):
        req = Request(base + path, json.dumps(body).encode(), {'Content-Type':'application/json'})
        with urlopen(req, timeout=10) as response: return json.load(response)
    try:
        catalog_id = CATALOG_EDITION + ':495'
        source = get('/api/review/project-source?' + urlencode({'catalog_id':catalog_id}))['response']
        project = source['project_review']
        assert project['status'] == 'catalog_only' and project['official_project_id'] is None
        assert project['basic_information']['fields']['시도'] == '대전광역시'
        assert project['data_availability']['basic'] == 'available'
        site = source['records'][0]
        selection = {'source_case':'recorded', 'catalog_id':catalog_id, 'source_snapshot':source['snapshot_id'],
                     'site_id':site['site_id'], 'use_fallback':False, 'confirm_assumptions':True}
        session = post('/api/review/sessions', selection)
        request = session['view']['request']
        assert request['plan']['total_units'] == 1278
        assert request['plan']['evidence_status'] == 'observed'
        assert request['plan']['allocations']['general_sale'] is None
        assert request['scenario']['price_rows'] is None
        assert project['assessment']['market']['status'] == 'queryable'
        assert session['view']['claim_boundary']['axes']['catalog']['reason'] == 'catalog_row_observed'
        assert session['view']['claim_boundary']['legal_rule_active'] is False
        assert session['view']['screening_input']['redevelopment_type'] == 'housing_redevelopment'
        evidence = {'mode':'recorded','siteId':site['site_id'],'siteVersion':site['version'],
                    'sourceVersion':source['source_version'],'snapshot':source['snapshot_id']}
        body = {'proposal_id':'package-d-test','site':{'id':site['site_id']},
                'plan_ref':request['plan']['plan_id'], 'scenario_ref':request['scenario']['scenario_id'],
                'source_snapshot':{'source_version':source['source_version'],'snapshot_id':source['snapshot_id']},
                'provenance':{'source':'manual_registration','calculation_status':'not_calculated','judgment_evidence':evidence},
                'management_start_date':'2026-12-03','baseline':{'request':request,'finance_input':request}}
        registered = post('/api/management/projects', body)
        fetched = get('/api/management/projects/' + registered['id'])
        assert fetched['registration'] == body
        assert get('/api/management/projects/' + registered['id'] + '/registration-decision')['status'] == 'unsupported'
        reopened = get('/api/review/project-source?' + urlencode({'site_id':fetched['registration']['site']['id']}))['response']
        assert reopened['snapshot_id'] == source['snapshot_id']
        assert reopened['project_review']['catalog_id'] == catalog_id
    finally:
        server.shutdown(); server.server_close(); thread.join(2); identification._cache.clear()


def test_supplement_does_not_rebind_source_snapshot(monkeypatch):
    from services.review_ui.project_review import inspect_project
    monkeypatch.setenv('URF_SOURCE_GEO_MODE','file')
    cid = CATALOG_EDITION + ':495'
    original = {'state':'unavailable','catalog_edition':CATALOG_EDITION,'relationships':[]}
    replacement = {'state':'ready','catalog_edition':CATALOG_EDITION,'relationships':[
        {'dataset':'r8:membership','status':'supported','edition':'v','record_id':'r','source_status':'reference_unverified'}]}
    monkeypatch.setattr(identification, 'project_relationships', lambda _: original)
    a, _ = inspect_project(cid)
    monkeypatch.setattr(identification, 'project_relationships', lambda _: replacement)
    b, _ = inspect_project(cid)
    assert a['response']['snapshot_id'] == b['response']['snapshot_id']
    assert b['response']['project_review']['data_availability']['spatial'] == 'reference'
    assert b['response']['project_review']['official_project_id'] is None


def test_non_redevelopment_project_does_not_get_fixed_rule_type(monkeypatch):
    from services.review_ui.project_review import inspect_project, build_project
    monkeypatch.setenv('URF_SOURCE_GEO_MODE','file')
    inspection, request = inspect_project(CATALOG_EDITION + ':1481')
    pipeline = build_project(inspection['response'], request)
    view = pipeline.view()
    assert view['screening_input']['redevelopment_type'] == 'unknown'
    assert request['plan']['total_units'] is None


def test_real_registry_identity_is_bound_independently_from_approval_and_scope(monkeypatch):
    from services.review_ui.project_review import inspect_project, build_project
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    inspection, request = inspect_project(CATALOG_EDITION + ':1481')
    source = inspection['response']
    view = build_project(source, request).view()
    claims = view['claim_boundary']
    assert source['project_review']['registry_identity']['official_project_id'] == 'BARA_0000000000524'
    assert claims['axes']['official_identity']['state'] == 'eligible'
    assert claims['axes']['administrative_edition']['state'] == 'limited'
    assert claims['axes']['spatial']['state'] != 'eligible'
    assert claims['axes']['legal_applicability']['source']
    assert claims['axes']['legal_applicability']['state'] == 'blocked'
    assert claims['legal_rule_active'] is False
    assert claims['legal_threshold'] is None
    assert 'verified_site_identity' not in claims

    source['project_review']['assessment_binding']['catalog_edition'] = 'another-edition'
    invalid = build_project(source, request).view()['claim_boundary']
    assert invalid['axes']['official_identity']['state'] == 'unknown'
    assert invalid['axes']['legal_applicability']['source'] == []


def test_catalog_quantity_is_a_partial_scenario_only_for_current_run(monkeypatch):
    from services.review_ui.project_review import inspect_project, build_project
    from services.x1_consumer.pipeline import Pipeline
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    inspection, request = inspect_project(CATALOG_EDITION + ':1566')
    pipeline = build_project(inspection['response'], request)
    assert pipeline.view()['claim_boundary']['axes']['scenario']['state'] == 'blocked'
    pipeline.accept(Pipeline.execute(pipeline.begin(), pipeline.screening_service))
    view = pipeline.view()
    assert int(view['result']['quantity']['values']['total_units']) == 1206
    assert view['result']['quantity']['values']['general_sale_units'] is None
    assert view['result']['periods'] is None
    assert view['claim_boundary']['axes']['scenario']['reason'] == 'partial_scenario_available'
    assert view['claim_boundary']['axes']['finance_input']['state'] == 'unknown'


def test_catalog_zero_is_retained_and_initial_plan_has_no_quantity(monkeypatch):
    from services.review_ui.project_review import inspect_project
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    inspection, request = inspect_project(CATALOG_EDITION + ':987')
    project = inspection['response']['project_review']
    assert project['basic_information']['fields']['공급 예정 세대수'] == '0'
    assert project['assessment']['planning']['reason'] == 'catalog_supply_zero_unresolved'
    assert request['plan']['total_units'] is None


def test_authority_conflict_blocks_project_claims_and_seed_inputs(monkeypatch):
    from services.review_ui.atlas_catalog import lookup
    from services.review_ui.project_review import build_project, inspect_project
    from services.data_adapter.service import digest
    cid = CATALOG_EDITION + ':1481'
    catalog = lookup(cid)
    binding = dict(site_id='reviewed', official_project_id='another-id',
                   official_authority='Incheon municipal project registry',
                   catalog_raw_digest=digest(catalog['raw_fields']), evidence_snapshot='retained',
                   identity_url='https://renewal.incheon.go.kr/')
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    monkeypatch.setattr('services.review_ui.project_review.project_evidence', lambda _: (
        catalog, dict(binding=binding, fields={}, observations=[], notices=[])))
    inspection, request = inspect_project(cid)
    view = build_project(inspection['response'], request).view()
    claims = view['claim_boundary']
    assert view['screening_input']['source_conflict'] is True
    assert claims['axes']['official_identity']['reason'] == 'project_identity_conflict'
    assert 'reviewed_project_binding' not in claims
    assert 'verified_site_identity' not in claims
    binding['official_authority'] = 'Another city'
    inspection, request = inspect_project(cid)
    claims = build_project(inspection['response'], request).view()['claim_boundary']
    assert claims['axes']['official_identity']['state'] == 'eligible'
    assert 'reviewed_project_binding' in claims


def test_spatial_pointer_change_invalidates_cached_project_aggregation(monkeypatch):
    from contextlib import contextmanager
    from types import SimpleNamespace
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    monkeypatch.setenv('URF_SOURCE_GEO_POSTGRES_DSN', 'fixture')
    monkeypatch.delenv('URF_IDENTIFICATION_SNAPSHOT_FILE', raising=False)
    monkeypatch.setattr(identification, '_revision', lambda _: 1)
    cid = CATALOG_EDITION + ':495'
    active = ['parcel-before']

    @contextmanager
    def connect():
        yield SimpleNamespace(execute=lambda *args: SimpleNamespace(
            fetchall=lambda: [('parcel:11', active[0], 'observed')]))

    loads = []
    def load(edition):
        loads.append(active[0])
        return dict(catalog_editions=[edition], results=[], by_catalog={},
                    dependency_key=(1, (('parcel:11', active[0], 'observed'),)),
                    spatial_locations={cid: {'parcel_edition': active[0]}})

    monkeypatch.setattr('services.review_ui.source_geo_postgres.connection', connect)
    monkeypatch.setattr(identification, '_load', load)
    identification._cache.clear()
    try:
        one = identification.project_relationships(cid)
        assert identification.project_relationships(cid) == one
        active[0] = 'parcel-after'
        assert identification.project_relationships(cid)['location']['parcel_edition'] == 'parcel-after'
        assert one['location']['parcel_edition'] == 'parcel-before'
        assert loads == ['parcel-before', 'parcel-after']
    finally:
        identification._cache.clear()


def test_detailed_research_projects_preserve_initial_inputs(monkeypatch):
    from services.review_ui.project_review import inspect_project, build_project
    from services.source_geo.redevelopment_seed import reviewed_seed
    monkeypatch.setenv('URF_SOURCE_GEO_MODE','postgres')
    monkeypatch.setattr(identification, 'project_relationships', lambda cid: {
        'state':'unavailable','catalog_edition':CATALOG_EDITION,'relationships':[]})
    for number, official in ((806,'530900000056X73'), (1185,'140900000749O48')):
        cid = f'{CATALOG_EDITION}:{number}'
        monkeypatch.setenv('URF_SOURCE_GEO_MODE','file')
        row, site, source, request, spatial, finance = reviewed_seed(cid)
        monkeypatch.setenv('URF_SOURCE_GEO_MODE','postgres')
        catalog = {'raw_fields':row['raw_fields'], 'reference_date':row['source_snapshot']['reference_date'],
                   'url':row['source_snapshot']['url']}
        fields = {'site':site, 'source_version':source['source_version'], 'request':request,
                  'spatial':spatial, 'finance':finance, 'legal_notice_evidence':source.get('legal_notice_evidence')}
        evidence = {'binding':{'official_project_id':official, 'site_id':site['site_id'], 'review_key':str(number)},
                    'fields':fields, 'observations':[], 'notices':[]}
        monkeypatch.setattr('services.review_ui.project_review.project_evidence', lambda _: (catalog,evidence))
        actual, actual_request = inspect_project(cid)
        assert actual['response']['project_review']['official_project_id'] == official
        assert actual['response']['project_review']['status'] == 'partial'
        assert actual_request['plan']['total_units'] == request['plan']['total_units']
        assert build_project(actual['response'], actual_request).view()['screening_input']['redevelopment_type'] == 'housing_redevelopment'


def test_identification_cache_alternating_editions_and_bounded_retention(monkeypatch):
    calls = []
    def load(edition):
        calls.append(edition)
        return {'catalog_editions': [edition], 'results': [], 'by_catalog': {}}
    monkeypatch.setattr(identification, '_load', load)
    monkeypatch.setattr(identification, '_CACHE_LIMIT', 2)
    identification._cache.clear()
    try:
        for edition in ('edition-a', 'edition-b', 'edition-a'):
            assert identification.project_relationships(edition + ':1')['state'] == 'ready'
        assert calls == ['edition-a', 'edition-b']
        identification.project_relationships('edition-c:1')
        assert len(identification._cache) == 2
        identification.project_relationships('edition-a:1')
        identification.project_relationships('edition-b:1')
        assert calls == ['edition-a', 'edition-b', 'edition-c', 'edition-b']
    finally:
        identification._cache.clear()


def test_identification_failure_log_excludes_connection_secrets(monkeypatch, caplog):
    secret = 'postgresql://user:secret@example.invalid/database'
    def fail(_):
        raise RuntimeError(secret)
    monkeypatch.setattr(identification, '_load', fail)
    identification._cache.clear()
    try:
        with caplog.at_level('WARNING', logger=identification.__name__):
            reply = identification.project_relationships('edition-a:1')
        assert reply['state'] == 'unavailable'
        assert 'identification snapshot load failed: unavailable' in caplog.text
        assert secret not in caplog.text
    finally:
        identification._cache.clear()


def test_assessment_preserves_relationships_and_partial_retrieval():
    from services.review_ui.project_assessment import assess_project
    project = {
        'basic_information': {'fields': {'시도': '서울', '시군구': '구', '공급 예정 세대수': None},
                              'catalog_edition': 'edition', 'source_url': 'https://example.test', 'reference_date': '2026-01-01'},
        'observations': [], 'spatial': [], 'finance': [], 'notices': [],
        'identity_url': None, 'official_project_id': None,
        'identification': {'state': 'ready', 'relationships': [
            {'dataset': 'pf:test', 'edition': 'pf-edition', 'record_id': str(i), 'status': status}
            for i, status in enumerate(('verified', 'supported', 'candidate', 'ambiguous', 'conflicting'))]},
        'external_evidence': {'contracts': [], 'approvals': [], 'contract_state': 'unavailable', 'approval_state': 'missing'},
    }
    result = assess_project(project, {}, packet_unavailable=True)
    assert [ref['relationship'] for ref in result['pf']['sources']] == [
        'verified', 'supported', 'candidate', 'ambiguous', 'conflicting']
    assert result['pf']['status'] == 'reference'
    assert result['finance']['coverage'] == 'partial'
    assert result['planning']['status'] == 'unavailable'
    assert result['market']['status'] == 'queryable'
