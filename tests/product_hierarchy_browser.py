"""FM2-B product evidence hierarchy; retains the actual provider's seven independent axes."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright, expect
from tests.rt6_browser import review_server

def main():
    out = Path('tmp/product-reader')
    out.mkdir(parents=True, exist_ok=True)
    with review_server(), sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get('D4_CHROMIUM_EXECUTABLE') or None)
        page = browser.new_page(viewport={'width':1440,'height':1000})
        page.goto('http://127.0.0.1:8767/')
        page.get_by_role('button', name='선택 / 새 검토', exact=True).click()
        expect(page.locator('#message')).to_contain_text('후보 선택 완료')
        expect(page.locator('.claim-overview > div')).to_have_count(14)
        expect(page.locator('.claim-overview details[open]')).to_have_count(0)
        expect(page.locator('.claim-warning')).to_have_count(2)
        for summary in page.locator('.claim-overview dd > details > summary').all():
            summary.press('Enter')
            expect(summary.locator('..')).to_have_attribute('open', '')
            summary.press('Enter')
        expect(page.locator('.claim-overview details[open]')).to_have_count(0)
        for warning in page.locator('.claim-warning').all():
            expect(warning).to_be_visible()
            expect(warning).to_contain_text('자동 법적 판정 꺼짐')
        # D4 product UX: keep the legal warning count unchanged and technical IDs on demand.
        expect(page.get_by_text('법적 적용 여부 미확인 · 전문가 검토 필요', exact=False).first).to_be_visible()
        expect(page.get_by_text('공식 사업 식별 사유·기준일·범위', exact=True).first).to_be_visible()
        expect(page.locator('.d4-screening-layout .d4-axis-guidance')).not_to_have_count(0)
        expect(page.locator('.d4-judgment:not(.d4-screening-layout) .d4-axis-guidance')).to_have_count(0)
        expect(page.get_by_text('자료 확인 시점', exact=False).first).to_be_visible()
        details = page.get_by_text('선택 사업지 관측값·출처', exact=True)
        expect(details.locator('..')).not_to_have_attribute('open', '')
        page.screenshot(path=str(out/'product-hierarchy.png'), full_page=True)
        details.press('Enter')
        expect(page.get_by_text('housing_total: 0', exact=False).last).to_be_visible()
        page.screenshot(path=str(out/'product-observation-zero.png'), full_page=True)
        # A-8: keyboard users must reach and hear the selected result after each connection.
        page.goto('http://127.0.0.1:8767/')
        page.get_by_label('원천 조회 모드').select_option('mock')
        page.get_by_role('button', name='자료 조회 / 다시 조회', exact=True).click()
        confirm = page.get_by_role('checkbox', name='이 자료는 사업지와 근거 확인에 사용하며, 수지 검토의 면적·세대수·가격 등은 별도 가정임을 확인합니다.')
        expect(confirm).to_be_visible()
        for _ in range(2):
            confirm.check()
            page.get_by_role('button', name='이 사업지로 계획·수지 검토 시작', exact=True).press('Enter')
            result = page.get_by_role('heading', name='Plan·Finance 연결 완료 · 선택 사업지 · Screening · 금융 입력은 미검증 가정 · 법적 적용 미판정', exact=True)
            expect(result).to_be_focused()
            expect(page.locator('#message')).to_contain_text('Plan·Finance 연결 완료')
            expect(page.locator('#message')).to_have_attribute('aria-atomic', 'true')
        browser.close()

if __name__ == '__main__':
    main()
