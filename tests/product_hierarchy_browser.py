"""FM2-B product evidence hierarchy; retains the actual provider's seven independent axes."""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from tests.rt6_browser import review_server

def main():
    out = Path('tmp/product-reader')
    out.mkdir(parents=True, exist_ok=True)
    with review_server(), sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width':1440,'height':1000})
        page.goto('http://127.0.0.1:8767/')
        page.get_by_role('button', name='선택 / 새 검토', exact=True).click()
        expect(page.locator('#message')).to_contain_text('후보 선택 완료')
        expect(page.locator('.claim-overview > div')).to_have_count(14)
        expect(page.locator('.claim-overview details[open]')).to_have_count(0)
        expect(page.locator('.claim-warning')).to_have_count(2)
        for summary in page.locator('.claim-overview summary').all():
            summary.press('Enter')
            expect(summary.locator('..')).to_have_attribute('open', '')
            summary.press('Enter')
        expect(page.locator('.claim-overview details[open]')).to_have_count(0)
        for warning in page.locator('.claim-warning').all():
            expect(warning).to_be_visible()
            expect(warning).to_contain_text('자동 법적 판정 꺼짐')
        # D4 product UX: keep the legal warning count unchanged and technical IDs on demand.
        expect(page.get_by_text('법적 적용 미판정 · 자동 법적 판정 꺼짐 · 전문가 검토가 필요합니다.').first).to_be_visible()
        expect(page.get_by_text('자료 확인 시점', exact=False).first).to_be_visible()
        details = page.get_by_text('선택 사업지 관측값·출처', exact=True)
        expect(details.locator('..')).not_to_have_attribute('open', '')
        page.screenshot(path=str(out/'product-hierarchy.png'), full_page=True)
        details.press('Enter')
        expect(page.get_by_text('housing_total: 0', exact=False).last).to_be_visible()
        page.screenshot(path=str(out/'product-observation-zero.png'), full_page=True)
        browser.close()

if __name__ == '__main__':
    main()
