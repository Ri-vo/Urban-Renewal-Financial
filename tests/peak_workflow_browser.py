"""Peak workflow acceptance on the production build and local Review API.

Run: python -m tests.peak_workflow_browser <screenshot-directory>
Recorded Gocheok data establishes candidate identity; calculations, the second
candidate, market observations, and the injected failure are test evidence.
"""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
import os

from playwright.sync_api import expect, sync_playwright

from services.market_intelligence.analysis import OBS_FIELDS
from services.market_intelligence.snapshot import write_snapshot
from services.review_ui.server import create_server


def run(page, origin, out, snapshot):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(origin + '/#/atlas')
    nav = page.get_by_role('navigation', name='peak 작업 흐름')
    context = page.get_by_role('region', name='현재 검토 대상')
    detail = page.get_by_role('complementary', name='열람 중인 사업지 상세')
    market = page.get_by_test_id('market-panel')
    ledger = page.get_by_role('table', name='월별 원장 (원)', exact=True)
    price = page.get_by_label('일반분양 단가 (원/세대)', exact=True)
    rate = page.get_by_label('연 금리 (bps, 0 허용)', exact=True)

    def shot(name):
        page.evaluate('document.fonts.ready')
        page.evaluate('scrollTo(0, 0)')
        page.screenshot(path=out / f'after-{name}.png')

    def stage(label):
        nav.get_by_role('link', name=label, exact=True).click()

    def connect(label):
        button = detail.get_by_role('button', name=label)
        expect(button).to_be_disabled()
        detail.get_by_role('checkbox', name='사업지 기록으로', exact=False).check()
        with page.expect_response('**/api/review/sessions') as reply:
            button.click()
        assert reply.value.status == 201, reply.value.text()
        return reply.value.json()

    expect(context).to_contain_text('연결된 사업지 없음')
    expect(detail).to_contain_text('검토 연결 가능')
    expect(page.get_by_text('현재 지적 자료가 연결되지 않아', exact=False)).to_be_visible()
    catalog = page.get_by_role('region', name='전국 정비사업 카탈로그')
    expect(catalog.get_by_text('전국 후보를 검색하고', exact=False)).to_be_visible()
    catalog.get_by_role('searchbox', name='사업명 또는 지역').fill('고척')
    catalog.get_by_role('button', name='전국 검색').click()
    catalog.get_by_role('button', name='상세', exact=False).first.click()
    expect(catalog.get_by_role('region', name='전국 카탈로그 후보 상세')).to_contain_text('부분 자료로 검토 가능')
    catalog.get_by_role('button', name='목록으로 돌아가기').click()
    page.evaluate('scrollTo(0, 0)')
    shot('atlas')

    first = connect('이 사업지 검토 시작')
    assert first['view']['mapping']['site_id'] == 'seoul:OA-22856:1081'
    expect(context).to_contain_text('고척4')
    shot('screening')

    status_tab = page.get_by_role('tab', name='자료 상태')
    status_tab.focus()
    status_tab.press('ArrowRight')
    expect(page.get_by_test_id('market-open-screening')).to_be_focused()
    with page.expect_response(lambda r: '/api/p32/market-evidence?' in r.url and 'site=gocheok4' in r.url) as unavailable:
        market.get_by_test_id('market-reference-mode').click()
    assert unavailable.value.status == 503
    expect(market.get_by_role('alert')).to_contain_text('거래 건수와 가격을 확인할 수 없습니다')
    expect(market.get_by_test_id('market-summary')).to_have_count(0)
    shot('market')

    os.environ['P32_MARKET_SNAPSHOT'] = str(snapshot)
    with page.expect_response(lambda r: '/api/p32/market-evidence?' in r.url) as available:
        market.get_by_role('button', name='시장 자료 다시 조회').click()
    assert available.value.status == 200, available.value.text()
    expect(market.get_by_test_id('market-summary')).to_contain_text('거래 1건')
    expect(market.get_by_test_id('market-adoption')).to_be_disabled()
    shot('market-reference')
    market.get_by_label('최소 전용면적 (㎡)').fill('99')
    market.get_by_label('최대 전용면적 (㎡)').fill('99')
    market.get_by_test_id('market-filter-submit').click()
    expect(market.get_by_text('현재 조건에 맞는 거래가 없습니다.', exact=False)).to_be_visible()
    expect(market.get_by_role('alert')).to_have_count(0)
    shot('market-empty')
    market.get_by_test_id('market-return').click()
    expect(status_tab).to_be_focused()

    stage('물량 편집·기준안과 수정안 비교')
    expect(context).to_contain_text('고척4')
    expect(context).to_contain_text('수정안 (B)')
    footprint = page.get_by_label('건축면적 (m²)', exact=True)
    new_footprint = str(int(float(footprint.input_value())) + 50)
    footprint.fill(new_footprint)
    page.get_by_role('button', name='수정안에 적용').click()
    expect(page.locator('#message')).to_contain_text('수정안에 적용했습니다')
    shot('spatial')
    page.get_by_role('link', name='사업수지에서 계산하기').click()
    expect(context).to_contain_text('고척4')
    expect(page.get_by_label('기준 건축면적 가정 (㎡)')).to_have_value(new_footprint)
    page.get_by_role('button', name='재계산', exact=True).click()
    expect(ledger).to_be_visible()
    saved_ledger = ledger.text_content()
    original_rate = rate.input_value()
    rate.fill('0')
    expect(ledger).to_be_hidden()
    stage('물량 편집·기준안과 수정안 비교')
    footprint.fill(str(int(new_footprint) + 1))
    expect(page.get_by_role('button', name='수정안에 적용')).to_be_disabled()
    page.get_by_role('button', name='편집 취소').click()
    stage('사업수지·자금')
    expect(rate).to_have_value('0')
    rate.fill(original_rate)
    expect(ledger).to_have_text(saved_ledger)
    shot('finance')
    page.get_by_test_id('market-open-finance').click()
    expect(market).to_be_visible()
    market.get_by_test_id('market-return').click()

    page.get_by_role('button', name='독립 가정 분석', exact=True).click()
    expect(context).to_contain_text('독립 가정 분석')
    page.get_by_role('button', name='재계산', exact=True).click()
    expect(ledger).to_be_visible()
    expect(context).to_contain_text('사업지 미연결')
    shot('finance-independent')
    page.get_by_role('button', name='사업지 검토', exact=True).click()
    expect(context).to_contain_text('고척4')
    expect(ledger).to_have_text(saved_ledger)

    page.get_by_role('link', name='검토 대상 변경').click()
    expect(context).to_contain_text('고척4')
    expect(detail).to_contain_text('이미 이 사업지를 검토 중입니다')
    expect(detail.get_by_role('button', name='이 사업지로 검토 변경')).to_have_count(0)
    page.get_by_text('자료 조회 및 원천 설정', exact=True).click()
    page.get_by_label('원천 조회 모드').select_option('mock')
    page.get_by_role('button', name='자료 조회 / 다시 조회').click()
    change = detail.get_by_role('button', name='이 사업지로 검토 변경')
    expect(change).to_be_disabled()
    expect(context).to_contain_text('고척4')
    detail.get_by_role('checkbox', name='사업지 기록으로', exact=False).check()
    page.route('**/api/review/sessions',
               lambda route: route.fulfill(status=503, json={'error': 'fixture_unavailable'}), times=1)
    change.click()
    expect(page.get_by_role('alert').filter(has_text='새 사업지를 연결하지 못했습니다')).to_be_visible()
    expect(context).to_contain_text('고척4')
    shot('atlas-connection-failed')
    stage('사업수지·자금')
    expect(ledger).to_have_text(saved_ledger)
    stage('후보 목록·지도')
    detail.get_by_role('checkbox', name='사업지 기록으로', exact=False).uncheck()
    second = connect('이 사업지로 검토 변경')
    assert second['view']['mapping']['site_id'] != first['view']['mapping']['site_id']
    expect(context).not_to_contain_text('고척4')
    stage('사업수지·자금')
    expect(ledger).to_be_hidden()
    expect(page.get_by_label('기준 건축면적 가정 (㎡)')).not_to_have_value(new_footprint)
    current_price = price.input_value()

    page.reload()
    expect(page.get_by_text('이 탭에 보관한 검토가 있습니다')).to_be_visible()
    expect(ledger).to_be_hidden()
    page.get_by_role('button', name='저장 입력으로 세션 재구성').click()
    expect(page.locator('#message')).to_contain_text('복원 완료')
    expect(context).not_to_contain_text('고척4')
    expect(price).to_have_value(current_price)
    expect(ledger).to_be_hidden()
    page.get_by_role('button', name='재계산', exact=True).click()
    expect(ledger).to_be_visible()
    assert not errors, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory() as directory, patch.dict(os.environ, {'URF_SOURCE_GEO_MODE': 'file'}):
        for key in ('P32_MARKET_SNAPSHOT', 'ATLAS_PARCEL_EXTRACT', 'ATLAS_PARCEL_INDEX', 'ATLAS_POSTGIS_DSN'):
            os.environ.pop(key, None)
        snapshot = Path(directory) / 'synthetic-market.json'
        write_snapshot(snapshot, {'schema_version': 1, 'sites': {'gocheok4': {
            'site': {'key': 'gocheok4', 'names': ['고척4 (시험 자료)'], 'sources': []},
            'indicators': {'resale_market': {'state': 'observed'}},
            'finance': {'status': 'evidence_only', 'automatic_application': False},
            '_observations': {'fields': list(OBS_FIELDS), 'district': '11530',
                              'contract_end': '2026-10-31', 'has_anchor': True,
                              'rows': [['2026-10-01', '11530', '60', '1200000', 2010, 'test-A', 'test-A', 700]],
                              'complex_names': {'test-A': '시험 비교 단지 A'},
                              'district_months': {'11530': ['202511', '202512', *[f'2026{m:02d}' for m in range(1, 11)]]},
                              'districts_by_radius': {'1000': ['11530']}},
        }}})
        server = create_server('127.0.0.1', 0)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel='chrome')
                print(f'Chrome {browser.version} · 1440 × 1100', flush=True)
                page = browser.new_page(viewport={'width': 1440, 'height': 1100}, device_scale_factor=1)
                run(page, f'http://127.0.0.1:{server.server_port}', output, snapshot)
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
            worker.join()
    print('PASS · candidate, Spatial, Finance, Market, mode switching, failed connection and reload')


if __name__ == '__main__':
    main()
