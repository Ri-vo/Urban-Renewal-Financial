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
        expect(page.get_by_role('button', name='자료 조회 / 다시 조회')).not_to_be_visible()
        nav.get_by_role('button', name='후보를 새로 찾기', exact=True).click()
        expect(page.get_by_role('button', name='자료 조회 / 다시 조회')).to_be_visible()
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
        with browser.new_context() as context:
            page = context.new_page()
            page.goto('http://127.0.0.1:8767/')
            for name in ['미연결 제안 A', '미연결 제안 B']:
                page.get_by_role('textbox', name='제안명', exact=True).fill(name)
                page.get_by_role('button', name='제안 등록', exact=True).click()
            matrix = page.get_by_role('region', name='Pipeline 제안 자료 비교')
            expect(matrix.get_by_role('checkbox')).to_have_count(2)
            for box in matrix.get_by_role('checkbox').all(): box.check()
            before = page.evaluate('JSON.stringify(sessionStorage)')
            matrix.get_by_role('button', name='선택 제안의 원천 재확인', exact=True).click()
            expect(matrix.get_by_role('table')).to_contain_text('원천 명시 선택 없음')
            assert page.evaluate('JSON.stringify(sessionStorage)') == before
            opener = matrix.get_by_role('button', name='미연결 제안 A 검토 열기', exact=True)
            opener.click()
            expect(page.get_by_role('complementary', name='현재 제안 상세')).to_contain_text('미연결 제안 A')
            matrix.get_by_role('button', name='비교표의 마지막 제안으로 돌아가기', exact=True).click()
            expect(opener).to_be_focused()
            expect(matrix.get_by_role('checkbox', checked=True)).to_have_count(2)
            page.screenshot(path=str(out/'pipeline-source-resolution.png'), full_page=True)
            # Real offline producer selections: one mock and one Recorded source.
            for source_case in ['mock', 'recorded']:
                page.get_by_role('button', name='Atlas · 기존 검토로 돌아가기', exact=True).click()
                page.get_by_role('combobox', name='원천 조회 모드').select_option(source_case)
                page.get_by_role('button', name='자료 조회 / 다시 조회', exact=True).click()
                confirm = page.get_by_role('checkbox', name='이 자료는 사업지와 근거 확인에 사용하며', exact=False)
                confirm.check()
                page.get_by_role('button', name='이 사업지로 계획·수지 검토 시작', exact=True).click()
                expect(page.locator('#message')).to_contain_text('후보 선택 완료')
                page.get_by_role('button', name='이 검토를 Pipeline에 보관', exact=True).click()
                expect(page.get_by_role('complementary', name='현재 제안 상세')).to_be_visible()
            for box in matrix.get_by_role('checkbox').all(): box.uncheck()
            names = page.evaluate("JSON.parse(sessionStorage.getItem('urban-deal-pipeline-v1')).cases.filter(x=>x.entry_origin==='atlas').map(x=>x.display_name)")
            assert len(names) == 2
            for name in names: matrix.get_by_role('checkbox', name=name, exact=True).check()
            before = page.evaluate('JSON.stringify(sessionStorage)')
            writes = []
            page.on('request', lambda request: writes.append(request.url) if request.method != 'GET' else None)
            matrix.get_by_role('button', name='선택 제안의 원천 재확인', exact=True).click()
            expect(matrix.get_by_role('table')).to_contain_text('mock')
            expect(matrix.get_by_role('table')).to_contain_text('recorded')
            expect(matrix.get_by_role('table')).to_contain_text('정량 비교불가')
            assert page.evaluate('JSON.stringify(sessionStorage)') == before
            assert not writes, writes
            page.screenshot(path=str(out/'pipeline-real-offline-sources.png'), full_page=True)
        browser.close()

if __name__ == '__main__':
    main()
