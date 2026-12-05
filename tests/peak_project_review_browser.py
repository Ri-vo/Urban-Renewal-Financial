"""Production-build Chrome acceptance with retained project and market evidence."""
import argparse
import os
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from services.market_intelligence.analysis import OBS_FIELDS
from services.market_intelligence.snapshot import write_snapshot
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

    registered = page.get_by_role('complementary', name='열람 중인 사업지 상세')
    expect(registered).to_contain_text('부분 자료로 검토 가능')
    expect(page.get_by_role('region', name='지도에서 필지 찾기')).to_be_visible()
    layer_settings = page.get_by_role('button', name='레이어 설정')
    layer_settings.click()
    expect(page.get_by_role('checkbox', name='건물 윤곽')).to_be_visible()
    expect(page.get_by_role('checkbox', name='도시지역')).to_be_visible()
    layer_settings.click()
    expect(catalog.locator('tbody tr')).to_have_count(5)
    catalog.get_by_role('button', name='전체 목록 보기').click()
    expect(catalog.locator('tbody tr')).to_have_count(20)
    catalog.get_by_role('button', name='목록 접기').click()
    expect(catalog.locator('tbody tr')).to_have_count(5)
    removed = ['합성 예시 및 상태 시험', '자료 조회 및 원천 설정', '행정구 참고 지도',
               '문의용 자료 번호', '문의용 계산 설정 보기', '독립 검토에 사업지를 연결하는 방법',
               '공식 사업 식별 미확인', '3D 미표시', '데이터·권리 미확인']
    for label in removed:
        expect(page.get_by_text(label, exact=True)).to_have_count(0)
    page.screenshot(path=directory / 'after-atlas-product.png', full_page=True)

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
    assert first['view']['request']['finance']['loan']['annual_rate_bps']['value'] is None
    assert first['view']['request']['plan']['construction_basis_area_m2'] is None
    expect(context).to_contain_text('고척4')
    expect(page.get_by_role('region', name='사업지 검토 자료')).to_contain_text('공식 필지 소속')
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
    rate = page.get_by_role('textbox', name='연 금리 (bps)', exact=True)
    expect(rate).to_have_value('')
    rate.fill('525')
    with page.expect_response(lambda r: r.url.endswith('/commands') and 'calculate' in (r.request.post_data or '')) as calc:
        page.locator('.pf-primary').click()
    reply = calc.value.json()['view']
    assert reply['result']['status'] == 'blocked_missing_inputs'
    assert reply['request']['finance']['loan']['annual_rate_bps']['value'] == 525
    assert reply['request']['finance']['loan']['annual_rate_bps']['status'] == 'assumed'
    assert reply['request']['plan']['areas']['building_footprint_m2'] == '6900'
    assert reply['request']['plan']['evidence_status'] == 'assumed'
    expect(page.get_by_role('region', name='사업지 금융 근거')).to_contain_text('584,993,500,000')
    expect(rate).to_have_value('525')
    screenshot('finance')
    page.get_by_role('button', name='시나리오 분석', exact=True).click()
    page.locator('.pf-scenario-select select').select_option('comparison')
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

    stage('판단 보고서')
    page.get_by_text('항목별 제약·근거 열람', exact=True).click()
    expect(page.get_by_role('link', name='공식 사업 번호 530900000056X73')).to_be_visible()
    expect(page.get_by_role('region', name='제약').get_by_text('법적 적용 미판정 · 전문가 검토 필요', exact=False)).to_be_visible()
    screenshot('decision-gocheok')
    stage('사업수지·자금')
    page.get_by_role('button', name='사업성 분석', exact=True).click()
    page.get_by_role('button', name='검토 대상 변경 ▾', exact=True).click()
    page.get_by_role('button', name='직접 조건 입력', exact=True).click()
    expect(context).to_contain_text('독립 가정 분석')
    expect(rate).to_have_value('')
    expect(page.locator('.pf-condition-base').last).to_have_text('미확인')
    ledger = page.get_by_role('table', name='월별 원장 (원)', exact=True)
    expect(ledger).to_be_hidden()
    page.get_by_role('button', name='사업성 분석', exact=True).click()
    page.get_by_role('button', name='검토 대상 변경 ▾', exact=True).click()
    page.get_by_role('button', name='사업지 기반 분석', exact=True).click()
    expect(context).to_contain_text('고척4')
    expect(rate).to_have_value('525')
    page.get_by_role('button', name='시나리오 분석', exact=True).click()
    page.locator('.pf-scenario-select select').select_option('comparison')
    page.get_by_text('계약 속도·중도금 수납 시차 비교', exact=True).click()
    expect(page.get_by_role('region', name='계약·수납 시차 비교 결과')).to_be_visible()
    page.get_by_role('button', name='사업성 분석', exact=True).click()
    page.get_by_role('button', name='검토 대상 변경 ▾', exact=True).click()
    page.get_by_role('button', name='직접 조건 입력', exact=True).click()
    expect(rate).to_have_value('')
    expect(ledger).to_be_hidden()
    page.get_by_role('button', name='사업성 분석', exact=True).click()
    page.get_by_role('button', name='검토 대상 변경 ▾', exact=True).click()
    page.get_by_role('button', name='사업지 기반 분석', exact=True).click()
    expect(context).to_contain_text('고척4')
    rate.fill('650')

    stage('후보 목록·지도')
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
    detail.get_by_role('checkbox').check()
    page.route('**/api/review/sessions',
               lambda route: route.fulfill(status=503, json={'error': 'project_evidence_unavailable'}), times=1)
    page.once('dialog', lambda dialog: dialog.accept())
    with page.expect_response('**/api/review/sessions') as failed:
        detail.get_by_role('button', name='이 사업지로 검토 변경').click()
    assert failed.value.status == 503
    expect(page.locator('#message')).to_contain_text('기존 검토 대상과 입력을 유지했습니다')
    expect(context).to_contain_text('고척4')
    stage('물량 편집·기준안과 수정안 비교')
    expect(footprint).to_have_value('6999')
    stage('후보 목록·지도')
    candidate('신당', '신당제10')
    page.once('dialog', lambda dialog: dialog.accept())
    second = connect('이 사업지로 검토 변경')
    assert second['view']['mapping']['site_id'] == 'seoul:OA-22856:2065'
    assert second['view']['request']['plan']['areas']['building_footprint_m2'] is None
    assert second['view']['request']['finance']['loan']['annual_rate_bps']['value'] is None
    expect(context).to_contain_text('신당10')
    screenshot('screening-sindang')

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
    page.get_by_text('항목별 제약·근거 열람', exact=True).click()
    expect(page.get_by_role('link', name='공식 사업 번호 140900000749O48')).to_be_visible()
    page.get_by_role('radio', name='보류', exact=False).check()
    page.get_by_role('textbox', name='판단 메모', exact=True).fill('기록 자료 검토 후 실사')
    page.get_by_role('button', name='판단 저장').click()
    screenshot('decision')
    page.reload()
    page.get_by_role('button', name='저장 입력으로 세션 재구성').click()
    expect(page.locator('#message')).to_contain_text('복원 완료')
    expect(context).to_contain_text('신당10')
    expect(page.get_by_role('textbox', name='판단 메모', exact=True)).to_have_value('기록 자료 검토 후 실사')
    expect(ledger).to_be_hidden()

    stage('후보 목록·지도')
    expect(registered).to_contain_text('부분 자료로 검토 가능')
    registered.get_by_role('checkbox').check()
    with page.expect_response('**/api/review/sessions') as registered_reply:
        registered.get_by_role('button', name='이 사업지로 검토 변경').click()
    assert registered_reply.value.status == 201, registered_reply.value.text()
    registered_review = registered_reply.value.json()
    assert registered_review['source_selection']['catalog_id'] == first['source_selection']['catalog_id']
    assert registered_review['view']['request'] == first['view']['request']
    assert registered_review['view']['snapshot_id'] == first['view']['snapshot_id']
    expect(context).to_contain_text('고척4')
    assert not errors, errors


def legacy_restore(page, origin):
    source = page.request.get(origin + '/api/review/source?case=recorded').json()['response']
    site_id = source['records'][0]['site_id']
    legacy = page.request.post(origin + '/api/review/sessions', data={
        'source_case': 'recorded', 'source_snapshot': source['snapshot_id'], 'site_id': site_id,
        'use_fallback': False, 'confirm_assumptions': True,
    })
    assert legacy.status == 201, legacy.text()
    reply = legacy.json()
    legacy_input = reply['view']['request']
    page.goto(origin + '/#/finance')
    page.evaluate("draft => sessionStorage.setItem('urban-review-react-context', JSON.stringify(draft))", {
        'version': 'review-ui-1', 'case': 'gocheok_hold', 'entryMode': 'candidate',
        'baseline': legacy_input, 'alternative': legacy_input, 'sourceSelection': reply['source_selection'],
        'sourceSnapshot': source['snapshot_id'], 'decision': 'hold', 'note': '과거 가정 검토',
    })
    page.reload()
    with page.expect_response(lambda response: response.url.endswith('/commands') and
                              'edit' in (response.request.post_data or '')) as restored:
        page.get_by_role('button', name='저장 입력으로 세션 재구성').click()
    assert restored.value.status == 200, restored.value.text()
    view = restored.value.json()['view']
    assert view['request']['plan']['evidence_status'] == 'assumed'
    assert view['request']['scenario']['price_rows'] == legacy_input['scenario']['price_rows']
    assert view['mapping']['site_id'] == site_id and view['snapshot_id'] == source['snapshot_id']
    assert 'project_review' not in view['source']
    expect(page.locator('#message')).to_contain_text('복원 완료')
    page.get_by_role('link', name='판단 보고서', exact=True).click()
    expect(page.get_by_role('textbox', name='판단 메모', exact=True)).to_have_value('과거 가정 검토')


def market_fixture(path):
    sites = {}
    for key, name, official, district in (
        ('gocheok4', '고척4', '530900000056X73', '11530'),
        ('sindang10', '신당10', '140900000749O48', '11140'),
    ):
        sites[key] = {
            'site': {'key': key, 'names': [name], 'official_ref': ['seoul_cleanup', official], 'sources': []},
            'indicators': {'resale_market': {'state': 'observed'}},
            'finance': {'status': 'evidence_only', 'automatic_application': False},
            '_observations': {
                'fields': list(OBS_FIELDS), 'district': district, 'contract_end': '2026-10-31', 'has_anchor': True,
                'rows': [['2026-10-01', district, '60', '1200000', 2010, 'test-A', 'test-A', 700]],
                'complex_names': {'test-A': '시험 비교 단지 A'},
                'district_months': {district: ['202511', '202512', *[f'2026{m:02d}' for m in range(1, 11)]]},
                'districts_by_radius': {'1000': [district]},
            },
        }
    write_snapshot(path, {'schema_version': 1, 'sites': sites})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    parser.add_argument('--market-file', type=Path)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    if not args.market_file and os.environ.get('URF_SOURCE_GEO_MODE') != 'postgres':
        args.market_file = args.directory / 'synthetic-market.json'
        market_fixture(args.market_file)
    if args.market_file:
        os.environ['URF_SOURCE_GEO_MODE'] = 'file'
        os.environ['P32_MARKET_SNAPSHOT'] = str(args.market_file.resolve(strict=True))
    use_postgres = os.environ.get('URF_SOURCE_GEO_MODE') == 'postgres'
    if use_postgres:
        expect.set_options(timeout=30_000)
    server = create_server('127.0.0.1', 0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as playwright:
            chrome = playwright.chromium.launch(channel='chrome')
            page = chrome.new_page(viewport={'width': 1440, 'height': 1100})
            origin = f'http://127.0.0.1:{server.server_port}'
            page.route('**/api/review/project-source?site_id=*',
                       lambda route: route.fulfill(status=503, json={'error': 'project_evidence_unavailable'}), times=1)
            page.goto(origin + '/#/atlas')
            retry = page.get_by_role('complementary', name='열람 중인 사업지 상세')
            expect(retry.get_by_role('button', name='이 사업지 검토 시작')).to_have_count(0)
            retry.get_by_role('button', name='검토 자료 다시 조회').click()
            run(page, args.directory, use_postgres)
            legacy_restore(chrome.new_page(viewport={'width': 1440, 'height': 1100}), origin)
            print(f'Chrome {chrome.version} · 1440×1100 · {"postgres" if use_postgres else "file"} · PASS')
            chrome.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(3)


if __name__ == '__main__':
    main()
