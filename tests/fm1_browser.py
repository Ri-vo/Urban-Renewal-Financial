"""Verify the built Atlas against the offline Review server using isolated synthetic points."""
import argparse
from copy import deepcopy
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from services.data_adapter.service import digest
from services.review_ui.server import Handler
from services.review_ui.sources import inspect
from services.x1_consumer.session import source_view
from tests.rt6_browser import FINANCE_TABLE, production_smoke


def synthetic_inspection(case):
    payload = inspect(case)
    if case != 'mock':
        return payload
    source = payload['response']
    template = source['records'][0]
    records = []
    for label, coordinates in [('A', [-26.1, 1]), ('B', [-25.9, 1])]:
        row = deepcopy(template)
        row['site_id'] = 'mock:fm1-test-' + label
        row['fields']['site_name']['value'] = 'Synthetic FM1 ' + label
        row['fields']['geometry']['value'] = {'type': 'Point', 'coordinates': coordinates}
        row['fields']['geometry']['evidence']['status'] = 'assumed'
        row['version'] = digest(row['fields'])
        records.append(row)
    source.update(records=records, total_count=len(records), retrieved_count=len(records))
    source.pop('snapshot_id')
    source['snapshot_id'] = digest(source)
    payload['view'] = source_view(source)
    return payload


def choose_source(page, mode):
    page.get_by_label('원천 조회 모드').select_option(mode)
    page.get_by_role('button', name='자료 조회 / 다시 조회').click()


def map_workflow(page, origin, evidence):
    errors, external, writes = [], [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: external.append(request.url) if not request.url.startswith(origin + '/') else None)
    page.on('request', lambda request: writes.append(request.url) if request.method == 'POST' else None)
    production_smoke(page, origin)
    choose_source(page, 'mock')
    atlas = page.get_by_role('region', name='Atlas 합성 후보 지도')
    canvas = atlas.locator('canvas.maplibregl-canvas')
    a = atlas.get_by_role('button', name='Synthetic FM1 A')
    b = atlas.get_by_role('button', name='Synthetic FM1 B')
    listing = page.get_by_role('list', name='검토할 사업지')
    list_a = listing.get_by_role('button', name='Synthetic FM1 A', exact=False)
    list_b = listing.get_by_role('button', name='Synthetic FM1 B', exact=False)
    confirm = page.get_by_role('checkbox', name='이 자료는 사업지와 근거 확인에 사용하며', exact=False)
    connect = page.get_by_role('button', name='이 사업지로 계획·수지 검토 시작')
    expect(canvas).to_be_visible()
    expect(a).to_have_attribute('aria-pressed', 'true')
    expect(b).to_be_visible()
    assert canvas.evaluate("(canvas) => !!canvas.getContext('webgl2')")
    assert a.bounding_box()['x'] < b.bounding_box()['x']
    expect(connect).to_be_disabled()
    confirm.check()
    b.click()
    expect(list_b).to_have_attribute('aria-pressed', 'true')
    expect(b).to_have_attribute('aria-pressed', 'true')
    expect(confirm).not_to_be_checked()
    expect(connect).to_be_disabled()
    list_a.click()
    expect(a).to_have_attribute('aria-pressed', 'true')
    expect(b).to_have_attribute('aria-pressed', 'false')
    b.focus()
    page.keyboard.press('Enter')
    expect(list_b).to_have_attribute('aria-pressed', 'true')
    assert not writes, writes
    atlas.screenshot(path=evidence / 'fm1-synthetic-map.png')

    confirm.check()
    with page.expect_response('**/api/review/sessions') as selected:
        connect.click()
    assert selected.value.status == 201
    reply = selected.value.json()
    selection = reply['source_selection']
    view = reply['view']
    assert selection['site_id'] == view['mapping']['site_id'] == view['request']['plan']['site_id'] == 'mock:fm1-test-B'
    assert selection['source_snapshot'] == view['source']['snapshot_id'] == view['mapping']['snapshot_id']
    assert view['mapping']['site_version'] == view['source']['records'][0]['version']
    assert selection['mapping_verified'] is False
    assert view['legal_status'] == 'needs_expert' and view['result'] is None
    page.get_by_role('button', name='명시적 가정 연결 · 재계산').click()
    expect(page.locator(FINANCE_TABLE)).to_be_visible()
    expect(page.get_by_text('scenario_only · 명시 가정 계산', exact=False)).to_be_visible()

    canvas.evaluate("(canvas) => canvas.getContext('webgl2').getExtension('WEBGL_lose_context').loseContext()")
    expect(page.get_by_text('지도를 사용할 수 없습니다.', exact=False)).to_be_visible()
    expect(list_b).to_have_attribute('aria-pressed', 'true')
    list_a.click()
    expect(connect).to_be_disabled()
    expect(page.locator(FINANCE_TABLE)).to_be_visible()

    choose_source(page, 'timeout')
    expect(listing).to_have_count(0)
    page.get_by_role('button', name='기록자료를 명시적으로 열기').click()
    expect(listing.locator('button[aria-pressed="true"]')).to_have_count(1)
    expect(page.get_by_text('원 조회 timeout 유지', exact=False)).to_be_visible()
    inspector = page.get_by_role('complementary', name='선택한 사업지 상세')
    expect(inspector.get_by_text('위치 미확인', exact=False)).to_be_visible()
    expect(inspector.get_by_text('사업지 ID seoul:OA-22856:1081', exact=False)).to_have_count(1)
    expect(atlas).to_have_count(0)
    expect(connect).to_be_disabled()
    page.get_by_text('지도에 표시할 위치가 없습니다.', exact=False).screenshot(path=evidence / 'fm1-recorded-list.png')
    assert not external and not errors, (external, errors)
    print('PASS WebGL rendering, list and keyboard marker sync, confirmed Site and Finance, context loss and Recorded fallback', flush=True)


def resource_failure(page, origin, evidence):
    page.route('**/assets/atlas-map-*.js', lambda route: route.abort())
    page.goto(origin)
    choose_source(page, 'mock')
    expect(page.get_by_text('지도를 사용할 수 없습니다.', exact=False)).to_be_visible()
    listing = page.get_by_role('list', name='검토할 사업지')
    list_b = listing.get_by_role('button', name='Synthetic FM1 B', exact=False)
    list_b.click()
    expect(list_b).to_have_attribute('aria-pressed', 'true')
    page.get_by_role('checkbox', name='이 자료는 사업지와 근거 확인에 사용하며', exact=False).check()
    with page.expect_response('**/api/review/sessions') as selected:
        page.get_by_role('button', name='이 사업지로 계획·수지 검토 시작').click()
    assert selected.value.status == 201 and selected.value.json()['source_selection']['site_id'] == 'mock:fm1-test-B'
    page.screenshot(path=evidence / 'fm1-resource-failure.png', full_page=True)
    print('PASS blocked map asset leaves list and confirmed Site selection usable', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    with patch('services.review_ui.sources.inspect', synthetic_inspection), \
            ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server, sync_playwright() as playwright:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            browser = playwright.chromium.launch(channel='chrome', args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
            print(f'Chrome {browser.version}', flush=True)
            origin = f'http://127.0.0.1:{server.server_port}'
            with browser.new_context() as context:
                map_workflow(context.new_page(), origin, args.evidence)
            with browser.new_context(viewport={'width': 390, 'height': 844}) as context:
                resource_failure(context.new_page(), origin, args.evidence)
            browser.close()
        finally:
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    main()
