"""Chrome regression for the dated Legal Screening evidence against the built Review app."""
from http.server import ThreadingHTTPServer
import re
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from services.review_ui.server import Handler


def check_history(page, origin):
    hub_requests = []

    def trace_buildinghub(request):
        if 'apis.data.go.kr' in request.url:
            hub_requests.append(request.url)

    page.on('request', trace_buildinghub)
    page.goto(origin)
    page.get_by_role('link', name='업무 홈', exact=True).click()
    page.get_by_role('button', name='후보 탐색 열기', exact=True).click()
    page.get_by_text('자료 조회 및 원천 설정', exact=True).click()
    page.get_by_label('원천 조회 모드').select_option('recorded')
    page.get_by_role('button', name='자료 조회 / 다시 조회').click()
    options = page.get_by_role('list', name='검토할 사업지')
    options.get_by_role('button', name=re.compile('고척')).click()
    page.get_by_role('checkbox', name=re.compile('금융 입력은 검증되지 않은 가정임을 확인')).check()
    page.get_by_role('button', name='이 사업지로 Plan·Finance 연결').click()
    page.get_by_text('원대2가 정비계획 고시 참고', exact=True).click()
    expect(page.get_by_text(re.compile('2023-10-30 기준.*후속 변경'))).to_be_visible()
    for entry in ('Screening', 'Brief'):
        if entry == 'Brief':
            page.get_by_role('link', name='판단 보고서', exact=True).click()
            page.get_by_text('항목별 제약·근거 열람', exact=True).click()
        opener = page.get_by_role('button', name='근거·판본 열람' if entry == 'Screening' else f'{entry} 근거·판본 열람', exact=True)
        opener.click()
        dialog = page.get_by_role('dialog', name='판단 전에 확인할 근거')
        expect(dialog).to_contain_text('Rule OFF')
        expect(dialog).to_contain_text('2018-257')
        expect(dialog).to_contain_text('공식 비공개')
        expect(dialog).to_contain_text('16.3370 ㎡')
        expect(dialog).to_contain_text('용적률 산정 연면적 미확보')
        expect(dialog.get_by_text('주택인허가 동별개요 · 29 → 29', exact=True)).to_be_visible()
        expect(dialog.get_by_text('별도 건축허가 동별개요 · 17 → 18', exact=True)).to_be_visible()
        dialog.get_by_text('별도 건축허가 기본개요 · 7 → 8', exact=True).click()
        expect(dialog.get_by_text(re.compile('crtnDay.*2026-02-11 → 2026-10-13'))).to_be_visible()
        expect(dialog).not_to_contain_text(re.compile('법적 (적격 확인|승인 완료)|규정 (통과|충족)'))
        page.keyboard.press('Escape')
        expect(dialog).not_to_be_visible()
        expect(opener).to_be_focused()
    assert not hub_requests, hub_requests


def main():
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server, sync_playwright() as playwright:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with playwright.chromium.launch(channel='chrome') as browser:
                check_history(browser.new_page(), f'http://127.0.0.1:{server.server_port}/')
        finally:
            server.shutdown()
            thread.join()
    print('PASS Screening and Brief dated history, Wondae reference and no BuildingHUB requests')


if __name__ == '__main__':
    main()
