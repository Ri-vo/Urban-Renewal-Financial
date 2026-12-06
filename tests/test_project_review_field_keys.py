"""#294 검토 관측 행의 안정 업무 키(field)는 기존 저장본의 source snapshot을 바꾸지 않는다."""
from copy import deepcopy

import pytest

from services.data_adapter.service import digest
from services.review_ui import identification
from services.review_ui.project_review import inspect_project, snapshot_source
from services.source_geo.redevelopment_seed import CATALOG_EDITION, reviewed_seed

# origin/main 926f447에서 이 파일과 같은 하네스(tests/test_package_d.py의 seed→inspect_project 경로)로
# 잰 값이다. core.autocrlf=false worktree에서 field 키 도입 전후 모두 같은 값이 나왔다.
# 키를 해시에 넣으면 고척4는 6313d6ba…로 바뀌어 기존 저장본 복원이 source_snapshot_changed로 깨진다.
MAIN_SNAPSHOTS = {
    806: ('530900000056X73', '5d1a27b8b014584d41cd1e6f9c3ddd351af34d4c4bf3bbdb67878f4d1a89887d'),
    1185: ('140900000749O48', 'e47049935cbc4f8f97f9c4d52019582732ddb4ab1c429c624a6bea96937cd367'),
}


def test_field_key_is_excluded_from_snapshot_digest_only():
    row = dict(label='일반분양', value=61, unit='세대')
    source = dict(project_review=dict(spatial=[dict(row, field='general_sale_units')], finance=[]))
    legacy = dict(project_review=dict(spatial=[row], finance=[]))
    assert digest(snapshot_source(source)) == digest(legacy)
    assert source['project_review']['spatial'][0]['field'] == 'general_sale_units'
    changed = deepcopy(source)
    changed['project_review']['spatial'][0]['value'] = 62
    assert digest(snapshot_source(changed)) != digest(legacy)


@pytest.mark.parametrize('number', sorted(MAIN_SNAPSHOTS))
def test_reviewed_seed_snapshot_is_unchanged_by_field_keys(monkeypatch, number):
    official, expected = MAIN_SNAPSHOTS[number]
    cid = f'{CATALOG_EDITION}:{number}'
    monkeypatch.setattr(identification, 'project_relationships', lambda _: {
        'state': 'unavailable', 'catalog_edition': CATALOG_EDITION, 'relationships': []})
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'file')
    try:
        row, site, source, request, spatial, finance = reviewed_seed(cid)
    except ValueError as error:
        if str(error) != 'project_evidence_integrity_failure':
            raise
        pytest.skip('retained bytes differ from the pinned hash in this checkout (e.g. core.autocrlf)')
    monkeypatch.setenv('URF_SOURCE_GEO_MODE', 'postgres')
    catalog = {'raw_fields': row['raw_fields'], 'reference_date': row['source_snapshot']['reference_date'],
               'url': row['source_snapshot']['url']}
    fields = {'site': site, 'source_version': source['source_version'], 'request': request,
              'spatial': spatial, 'finance': finance, 'legal_notice_evidence': source.get('legal_notice_evidence')}
    evidence = {'binding': {'official_project_id': official, 'site_id': site['site_id'], 'review_key': str(number)},
                'fields': fields, 'observations': [], 'notices': []}
    monkeypatch.setattr('services.review_ui.project_review.project_evidence', lambda _: (catalog, evidence))
    reply, init_request = inspect_project(cid)
    project = reply['response']['project_review']
    keyed = {item['field'] for item in project['spatial'] + project['finance'] if 'field' in item}
    assert keyed >= ({'general_sale_units', 'building_footprint_m2'} if number == 806
                     else {'construction_period_months', 'lot_area_total', 'lot_area_1'})
    assert reply['response']['snapshot_id'] == expected
    assert init_request['finance']['loan']['interest_mode'] == 'explicit_schedule'


def test_catalog_only_request_initializes_explicit_schedule_without_changing_legacy_snapshot():
    from services.review_ui.project_review import _legacy_catalog_snapshot_request, catalog_only_request
    req = catalog_only_request('catalog:test:1', '2026-01-01', 'test:1')
    legacy_snap = _legacy_catalog_snapshot_request('catalog:test:1', '2026-01-01', 'test:1')
    assert req['finance']['loan']['interest_mode'] == 'explicit_schedule'
    assert legacy_snap['finance']['loan']['interest_mode'] == 'opening_balance_rate'
