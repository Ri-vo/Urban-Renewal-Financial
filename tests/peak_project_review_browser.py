"""Production-build Chrome acceptance with retained project and market evidence."""
import argparse
import os
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from services.review_ui.server import create_server


def run(page, directory, use_postgres):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    nav = page.get_by_role('navigation', name='peak 작업 흐름')
    context = page.get_by_role('region', name='현재 검토 대상')
    catalog = page.get_by_role('region', name='전국 정비사업 카탈로그')
    detail = catalog.get_by_role('region', name='전국 카탈로그 후보 상세')
    market = page.get_by_test_id('market-panel')

    def screenshot(name):
        page.evaluate('document.fonts.ready')
        page.evaluate('scrollTo(0, 0)')
        if name == 'atlas':
            detail.evaluate("element => element.scrollIntoView({block:'center'})")
        page.screenshot(path=directory / f'after-{name}.png')

    def stage(label):
        nav.get_by_role('link', name=label, exact=True).click()

    def candidate(q, name):
        catalog.get_by_role('searchbox').fill(q)
        catalog.get_by_role('button', name='전국 검색').click()
        catalog.get_by_role('button', name=f'{name} 상세').click()

    def connect(label):
        detail.get_by_role('checkbox').check()
        with page.expect_response('**/api/review/sessions') as response:
            detail.get_by_role('button', name=label).click()
        assert response.value.status == 201, response.value.text()
        return response.value.json()

    candidate('고척', '고척제4')
    expect(detail).to_contain_text('부분 자료로 검토 가능')
    screenshot('atlas')
    detail.get_by_role('button', name='이 사업지 시장 근거').click()
    expect(market.get_by_test_id('market-summary')).to_contain_text('고척')
    expect(market.get_by_test_id('market-adoption')).to_be_disabled()
    screenshot('market-atlas')
    market.get_by_test_id('market-return').click()
    first = connect('이 사업지 검토 시작')
    assert first['view']['mapping']['site_id'] == 'seoul:OA-22856:1081'
    expect(context).to_contain_text('고척4')
    screenshot('screening')
    stage('물량 편집·기준안과 수정안 비교')
    footprint = page.get_by_role('spinbutton', name='건축면적 (m²)', exact=True)
    expect(footprint).to_have_value('6820.3287')
    expect(page.get_by_role('region', name='개발안 출처')).to_contain_text('147,240.4031')
    footprint.fill('6900')
    page.get_by_role('button', name='수정안에 적용').click()
    expect(page.get_by_text('건축면적 · 사용자가 수정한 가정')).to_be_visible()
    screenshot('spatial')
    stage('사업수지·자금')
    rate = page.get_by_role('spinbutton', name='연 금리 가정 (bps)', exact=True)
    expect(rate).to_have_value('')
    rate.fill('525')
    with page.expect_response(lambda r: r.url.endswith('/commands') and 'calculate' in (r.request.post_data or '')) as calc:
        page.get_by_role('button', name='재계산', exact=True).click()
    reply = calc.value.json()['view']
    assert reply['result']['status'] == 'blocked_missing_inputs'
    assert reply['request']['finance']['loan']['annual_rate_bps']['value'] == 525
    assert reply['request']['finance']['loan']['annual_rate_bps']['status'] == 'assumed'
    assert reply['request']['plan']['areas']['building_footprint_m2'] == '6900'
    assert reply['request']['plan']['evidence_status'] == 'assumed'
    expect(page.get_by_role('region', name='사업지 금융 근거')).to_contain_text('584,993,500,000')
    expect(rate).to_have_value('525')
    screenshot('finance')
    page.get_by_text('계약 속도·중도금 수납 시차 비교', exact=True).click()
    page.locator('[name="opening"]').fill('0')
    page.locator('[name="costs"]').fill('2025-05,1000000000')
    for side, units in [('baseline', 12), ('alternative', 6)]:
        page.locator(f'[name="{side}-contracts"]').fill(f'2025-05,{units}')
        page.locator(f'[name="{side}-balance"]').fill('2028-08')
        page.locator(f'[name="{side}-deposit"]').select_option('0')
    with page.expect_response('**/sales-timing') as timing:
        page.get_by_role('button', name='계약·수납 시차 비교 계산').click()
    assert timing.value.status == 200, timing.value.text()
    expect(page.get_by_role('region', name='계약·수납 시차 비교 결과')).to_be_visible()
    page.get_by_role('region', name='계약·수납 시차 비교 결과').scroll_into_view_if_needed()
    page.screenshot(path=directory / 'after-gocheok-conditional-finance.png')

    page.get_by_role('button', name='독립 가정 분석', exact=True).click()
    expect(context).to_contain_text('독립 가정 분석')
    page.get_by_role('button', name='재계산', exact=True).click()
    ledger = page.get_by_role('table', name='월별 원장 (원)', exact=True)
    expect(ledger).to_be_visible()
    independent = ledger.text_content()
    page.get_by_role('button', name='사업지 검토', exact=True).click()
    expect(context).to_contain_text('고척4')
    expect(rate).to_have_value('525')
    page.get_by_text('계약 속도·중도금 수납 시차 비교', exact=True).click()
    expect(page.get_by_role('region', name='계약·수납 시차 비교 결과')).to_be_visible()
    page.get_by_role('button', name='독립 가정 분석', exact=True).click()
    expect(ledger).to_have_text(independent)
    page.get_by_role('button', name='사업지 검토', exact=True).click()
    expect(context).to_contain_text('고척4')
    rate.fill('650')

    page.get_by_role('link', name='검토 대상 변경').click()
    candidate('신당', '신당제10')
    expect(detail).to_contain_text('부분 자료로 검토 가능')
    detail.get_by_role('checkbox').check()
    page.once('dialog', lambda dialog: dialog.dismiss())
    detail.get_by_role('button', name='이 사업지로 검토 변경').click()
    stage('사업수지·자금')
    expect(rate).to_have_value('650')
    page.get_by_role('button', name='편집 중인 입력 모두 취소').click()
    expect(rate).to_have_value('525')
    stage('물량 편집·기준안과 수정안 비교')
    footprint.fill('6999')
    stage('후보 목록·지도')
    candidate('신당', '신당제10')
    expect(detail).to_contain_text('부분 자료로 검토 가능')
    page.once('dialog', lambda dialog: dialog.accept())
    second = connect('이 사업지로 검토 변경')
    assert second['view']['mapping']['site_id'] == 'seoul:OA-22856:2065'
    assert second['view']['request']['plan']['areas']['building_footprint_m2'] is None
    assert second['view']['request']['finance']['loan']['annual_rate_bps']['value'] is None
    expect(context).to_contain_text('신당10')

    page.get_by_role('tab', name='시장 근거').click()
    expect(market.get_by_test_id('market-summary')).to_contain_text('신당')
    expect(market.get_by_test_id('market-adoption')).to_be_disabled()
    screenshot('market-sindang')
    if not use_postgres:
        path = os.environ.pop('P32_MARKET_SNAPSHOT')
        try:
            stage('사업수지·자금')
            page.get_by_test_id('market-open-finance').click()
            expect(market.get_by_role('alert')).to_contain_text('거래 건수와 가격을 확인할 수 없습니다')
            expect(market.get_by_test_id('market-summary')).to_have_count(0)
            screenshot('market-unavailable')
            market.get_by_test_id('market-return').click()
        finally:
            os.environ['P32_MARKET_SNAPSHOT'] = path
    stage('물량 편집·기준안과 수정안 비교')
    expect(footprint).to_have_value('')
    expect(page.get_by_role('region', name='개발안 출처')).to_contain_text('1,426')
    screenshot('spatial-sindang')
    stage('사업수지·자금')
    expect(rate).to_have_value('')
    expect(page.get_by_role('region', name='사업지 금융 근거')).to_contain_text('616,808,000,000')
    screenshot('finance-sindang')
    stage('판단 보고서')
    expect(context).to_contain_text('신당10')
    screenshot('decision')
    assert not errors, errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    parser.add_argument('--market-file', type=Path)
    args = parser.parse_args()
    if args.market_file:
        os.environ['URF_SOURCE_GEO_MODE'] = 'file'
        os.environ['P32_MARKET_SNAPSHOT'] = str(args.market_file.resolve(strict=True))
    use_postgres = os.environ.get('URF_SOURCE_GEO_MODE') == 'postgres'
    if use_postgres:
        expect.set_options(timeout=30_000)
    args.directory.mkdir(parents=True, exist_ok=True)
    server = create_server('127.0.0.1', 0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as playwright:
            chrome = playwright.chromium.launch(channel='chrome')
            page = chrome.new_page(viewport={'width': 1440, 'height': 1100})
            page.goto(f'http://127.0.0.1:{server.server_port}/#/atlas')
            run(page, args.directory, use_postgres)
            print(f'Chrome {chrome.version} · 1440×1100 · {"postgres" if use_postgres else "file"} · PASS')
            chrome.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(3)


if __name__ == '__main__':
    main()
