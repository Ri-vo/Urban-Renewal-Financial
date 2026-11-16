"""FS1 built product selection/return with explicit mocked B1 multirow response.
Current real offline source has fewer than two candidates; no real comparison-rights PASS.
"""
import copy
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from tests.rt6_browser import review_server

def main():
    out = Path('tmp/product-reader')
    out.mkdir(parents=True, exist_ok=True)
    with review_server(), sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get('D4_CHROMIUM_EXECUTABLE') or None)
        page = browser.new_page(viewport={'width':1440,'height':1000})
        page.goto('http://127.0.0.1:8767/')
        def multirow_fixture(route):
            response = route.fetch()
            payload = response.json()
            seed = payload['response']['records'][0]
            records = []
            for index in range(3):
                row = copy.deepcopy(seed)
                row['site_id'] = 'mock:matrix-' + str(index)
                row['fields']['site_name']['value'] = '합성 비교 후보 ' + str(index+1)
                row['fields']['legal_site_area_m2']['value'] = 987654321
                row['fields']['legal_site_area_m2']['evidence']['source_url'] = 'https://example.invalid/RESTRICTED'
                records.append(row)
            payload['response']['records'] = payload['view']['sites'] = records
            route.fulfill(response=response, json=payload)
        page.route('**/api/review/source?case=mock', multirow_fixture)
        page.get_by_role('button', name='자료 조회 / 다시 조회', exact=True).click()
        matrix = page.get_by_role('region', name='사업지 간 자료 준비도 비교')
        expect(matrix.get_by_role('checkbox')).to_have_count(3)
        for checkbox in matrix.get_by_role('checkbox').all():
            checkbox.check()
        table = matrix.get_by_role('table')
        expect(table).to_be_visible()
        expect(table).to_contain_text('Rule OFF')
        expect(table).not_to_contain_text('987654321')
        expect(table.locator('a')).to_have_count(0)
        expect(matrix.get_by_role('status')).to_contain_text('현재 정량 비교 가능한 항목 없음')
        # Next steps remain visible while evidence details are still collapsed.
        expect(table.locator('details[open]')).to_have_count(0)
        next_steps = table.get_by_text('원천별 비교 권한·동일 지표 정의·기준일·공간 범위 근거가 필요합니다.', exact=False)
        expect(next_steps).to_have_count(3)
        for next_step in next_steps.all():
            expect(next_step).to_be_visible()
        for detail in table.locator('summary').all():
            detail.click()
        assert 'RESTRICTED' not in table.inner_html()
        opener = matrix.get_by_role('button', name='합성 비교 후보 2 Inspector 선택', exact=True)
        opener.click()
        inspector = page.get_by_role('complementary', name='선택한 사업지 상세')
        expect(inspector.get_by_role('heading')).to_have_text('합성 비교 후보 2 · 선택한 사업지 상세')
        inspector.get_by_role('button', name='비교표로 돌아가기', exact=True).click()
        expect(opener).to_be_focused()
        expect(matrix.get_by_role('checkbox', checked=True)).to_have_count(3)
        assert table.evaluate('(el)=>el.scrollWidth <= el.parentElement.clientWidth + 1')
        for cell in table.locator('th,td').all():
            assert cell.evaluate('(el)=>el.getBoundingClientRect().left >= 0 && el.getBoundingClientRect().right <= innerWidth')
        page.screenshot(path=str(out/'product-matrix-mocked-wire.png'), full_page=True)
        page.get_by_role('combobox', name='원천 조회 모드').select_option('empty')
        expect(matrix).to_have_count(0)
        page.get_by_role('button', name='자료 조회 / 다시 조회', exact=True).click()
        expect(page.get_by_text('조회 결과가 없습니다. 금액과 면적은 별도로 확인해야 합니다.', exact=True)).to_be_visible()
        expect(matrix).to_have_count(0)
        browser.close()

if __name__ == '__main__':
    main()

