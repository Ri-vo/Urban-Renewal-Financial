"""Browser regression for selection changes in the production-built spatial workspace."""

from http.server import ThreadingHTTPServer
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from .atlas_parcel_fixture import CANDIDATE, CROSSING, FixtureHandler


def run():
    with ThreadingHTTPServer(('127.0.0.1', 0), FixtureHandler) as server, sync_playwright() as playwright:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = playwright.chromium.launch(channel='chrome')
            page = browser.new_page(viewport={'width': 1440, 'height': 1000})
            origin = f'http://127.0.0.1:{server.server_port}'
            page.goto(f'{origin}/#/atlas')
            navigation = page.get_by_role('navigation', name='peak 작업 흐름')
            workspace = page.locator('.cv-spatial-workspace')
            panels = page.locator('section[aria-label="선택 필지 공간 분석"]')
            workspace_panels = workspace.locator('section[aria-label="선택 필지 공간 분석"]')

            def visit_spatial():
                navigation.get_by_role('link', name='물량 편집·기준안과 수정안 비교', exact=True).click()

            def connect(query, name, action):
                page.get_by_role('button', name='전체 카탈로그', exact=True).click()
                results = page.locator('.atlas-results-pane')
                results.get_by_role('searchbox').fill(query)
                results.get_by_role('button', name='검색', exact=True).click()
                results.get_by_role('button', name=name, exact=True).click()
                detail = page.get_by_role('region', name='사업지 상세')
                detail.get_by_role('checkbox', name='기록된 사업지와 검토 자료의 범위를 확인했습니다.').check()
                detail.get_by_role('button', name=action, exact=True).click()
                expect(page).to_have_url(f'{origin}/#/screening')

            connect('단구동14통', '단구동14통', '이 사업지 검토 시작')
            visit_spatial()
            expect(panels).to_have_count(0)
            expect(workspace.get_by_text('카탈로그 참고값 353세대', exact=False)).to_be_visible()

            navigation.get_by_role('link', name='후보 목록·지도', exact=True).click()
            page.get_by_role('button', name='지도', exact=True).click()
            page.get_by_role('button', name='주소 / PNU').click()
            address = page.get_by_role('region', name='필지 주소 검색')
            for pnu in (CANDIDATE, CROSSING):
                address.get_by_role('textbox').fill(pnu)
                address.get_by_role('button', name='주소 검색', exact=True).click()
                expect(address.get_by_role('status')).to_contain_text('지적 조회 기준')
            visit_spatial()
            expect(workspace_panels).to_have_count(1)
            workspace.get_by_text('필지 분석 · 2필지', exact=True).click()
            expect(workspace_panels).to_be_visible()

            for _ in range(3):
                workspace.get_by_role('link', name='사업수지 검토').click()
                visit_spatial()
                expect(workspace_panels).to_have_count(1)

            navigation.get_by_role('link', name='후보 목록·지도', exact=True).click()
            connect('목동14', '목동14단지아파트', '이 사업지로 검토 변경')
            visit_spatial()
            expect(workspace_panels).to_have_count(0)
            expect(page.get_by_role('region', name='현재 검토 대상')).to_contain_text('목동')
            browser.close()
        finally:
            server.shutdown()


if __name__ == '__main__':
    run()
