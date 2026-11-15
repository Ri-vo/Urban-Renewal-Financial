"""D7/P28 information hierarchy over the built product and existing offline provider."""
from pathlib import Path
from playwright.sync_api import expect, sync_playwright
from tests.rt6_browser import review_server

def main():
    out=Path('tmp/product-workspace'); out.mkdir(parents=True,exist_ok=True)
    with review_server(), sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(viewport={'width':1440,'height':1000})
        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto('http://127.0.0.1:8767/')
        nav=page.get_by_role('region',name='세 가지 업무 진입')
        colors=nav.get_by_role('button').evaluate_all('(items)=>items.map(el=>getComputedStyle(el).backgroundColor)')
        assert len(colors)==3 and len(set(colors))==1
        for decision,memo in [('hold','제안 1만의 메모'),('continue','제안 2만의 메모')]:
            page.get_by_role('textbox',name='제안명',exact=True).fill('같은 이름 제안')
            page.get_by_role('button',name='제안 등록',exact=True).click()
            page.get_by_role('button',name='이 제안의 가정 Finance 시작',exact=True).click()
            expect(page.locator('#message')).to_contain_text('가정 경제성')
            page.get_by_role('combobox',name='수동 판단',exact=True).select_option(decision)
            page.get_by_role('textbox',name='검토 메모',exact=True).fill(memo)
        rows=page.locator('.pipeline-overview > li')
        expect(rows).to_have_count(2)
        expect(rows.nth(0)).to_contain_text('저장된 수동 판단: 보류')
        expect(rows.nth(1)).to_contain_text('저장된 수동 판단: 검토 계속')
        expect(rows.nth(0)).to_contain_text('제안 1')
        expect(rows.nth(1)).to_contain_text('제안 2')
        expect(page.locator('.pipeline-overview details[open]')).to_have_count(0)
        assert '제안 1만의 메모' not in '\n'.join(rows.all_inner_texts())
        assert '제안 2만의 메모' not in '\n'.join(rows.all_inner_texts())
        first=rows.nth(0).get_by_role('button',name='같은 이름 제안 · 열기',exact=True)
        first.click()
        expect(page.get_by_role('textbox',name='검토 메모',exact=True)).to_have_value('제안 1만의 메모')
        expect(page.get_by_role('table',name='대안 월별 수지 (원)')).to_have_count(0)
        assert first.get_attribute('aria-describedby')
        page.locator('.pipeline-overview').screenshot(path=str(out/'d7-product-proposal-list.png'))
        nav.screenshot(path=str(out/'d7-product-entry.png'))
        page.screenshot(path=str(out/'d7-product-overview.png'),full_page=True)
        disclosure=rows.nth(0).locator('summary'); disclosure.press('Enter')
        expect(rows.nth(0)).to_contain_text('이전 조건에서 선택')
        disclosure.press('Enter')
        assert not errors, errors
        browser.close()

if __name__=='__main__': main()
