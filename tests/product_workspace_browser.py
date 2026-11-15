"""FS5 functional entry/save wiring over the existing product provider."""
from pathlib import Path
from playwright.sync_api import expect, sync_playwright
from tests.rt6_browser import review_server
from tests.dev6_browser import pipeline_workflow

def main():
    out = Path('tmp/product-workspace')
    out.mkdir(parents=True, exist_ok=True)
    with review_server(), sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
        page.goto('http://127.0.0.1:8767/')
        nav = page.get_by_role('region', name='세 가지 업무 진입')
        nav.get_by_role('button', name='기존 제안 검토', exact=True).click()
        expect(page.get_by_role('textbox', name='제안명', exact=True)).to_be_focused()
        nav.get_by_role('button', name='새 가정 경제성 검토', exact=True).click()
        expect(page.locator('#message')).to_contain_text('가정 경제성')
        expect(page.get_by_role('button', name='원천 조회 / 재조회')).not_to_be_visible()
        nav.get_by_role('button', name='후보를 새로 찾기', exact=True).click()
        expect(page.get_by_role('button', name='원천 조회 / 재조회')).to_be_visible()
        expect(page.get_by_role('heading', name='정비사업 검토', exact=True)).to_be_focused()
        page.screenshot(path=str(out/'entries.png'), full_page=True)
        with browser.new_context() as context:
            page = context.new_page()
            pipeline_workflow(page, 'http://127.0.0.1:8767', out)
            # Existing replay ends with forced quota failure. Input and active case must survive.
            expect(page.get_by_role('textbox', name='제안명', exact=True)).to_have_value('저장 실패 시험')
            expect(page.get_by_role('complementary', name='현재 제안 상세')).not_to_contain_text('저장 실패 시험')
            expect(page.get_by_role('button', name='저장 실패 시험 · 열기', exact=True)).to_have_count(0)
            page.screenshot(path=str(out/'failed-save-input-preserved.png'), full_page=True)
        browser.close()

if __name__ == '__main__':
    main()
