"""Built product + offline Review/X1, never a synthetic design-preview adapter."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
from tests.rt6_browser import review_server, react_workflow

OUT = Path('tmp/product-reader')

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with review_server(), sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto('http://127.0.0.1:8767/')
        page.get_by_role('button', name='선택 / 새 검토', exact=True).click()
        expect(page.locator('#message')).to_contain_text('후보 선택 완료')
        note = page.get_by_role('textbox', name='검토 메모', exact=True)
        note.fill('Reader 왕복 후 유지할 메모')
        before = page.evaluate('JSON.stringify(sessionStorage)')
        report = {'provider': 'offline Review/X1 product API', 'entries': [], 'nvda': 'NOT RUN', 'participants': 0}
        for entry in ['Inspector', 'Screening', 'Brief']:
            opener = page.get_by_role('button', name=('검토 근거 보기' if entry == 'Screening' else entry + ' 근거·판본 열람'), exact=True)
            opener.press('Enter')
            dialog = page.get_by_role('dialog', name='판단 전에 확인할 근거')
            expect(dialog).to_be_visible()
            expect(dialog).to_contain_text('Rule OFF')
            expect(dialog.get_by_test_id('reader-observation')).to_be_visible()
            reading = dialog.get_by_role('button', name='전체 화면으로 읽기', exact=True)
            expect(reading).to_have_attribute('aria-pressed', 'false')
            fields = dialog.get_by_label('확인할 관측 항목', exact=False)
            fields.select_option(index=fields.locator('option').count() - 1)
            selected_field = fields.input_value()
            observation = dialog.get_by_test_id('reader-observation').inner_text()
            reading.press('Enter')
            expect(reading).to_have_attribute('aria-pressed', 'true')
            expect(reading).to_be_focused()
            assert dialog.evaluate('(el) => el.getBoundingClientRect().width > innerWidth * .9')
            expect(fields).to_have_value(selected_field)
            expect(dialog.get_by_test_id('reader-observation')).to_have_text(observation)
            page.screenshot(path=str(OUT / f'{entry}-expanded.png'), full_page=True)
            reading.press('Space')
            expect(reading).to_have_attribute('aria-pressed', 'false')
            expect(reading).to_be_focused()
            expect(fields).to_have_value(selected_field)
            for key in ['Tab', 'Shift+Tab'] * 5:
                page.keyboard.press(key)
                assert dialog.evaluate('(el)=>el.contains(document.activeElement)')
            page.screenshot(path=str(OUT / f'{entry}.png'), full_page=True)
            page.keyboard.press('Escape')
            expect(dialog).not_to_be_visible()
            expect(opener).to_be_focused()
            expect(note).to_have_value('Reader 왕복 후 유지할 메모')
            assert page.evaluate('JSON.stringify(sessionStorage)') == before
            opener.press('Enter')
            expect(dialog.get_by_role('button', name='전체 화면으로 읽기', exact=True)).to_have_attribute('aria-pressed', 'false')
            page.keyboard.press('Escape')
            expect(opener).to_be_focused()
            report['entries'].append(entry)
        # Run the existing full product path and independent ledger golden values.
        with browser.new_context() as context:
            react_workflow(context.new_page(), 'http://127.0.0.1:8767', OUT)
        assert not errors, errors
        report['status'] = 'PASS'
        (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
        browser.close()

if __name__ == '__main__':
    main()


