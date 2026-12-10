"""Browser regression for selection changes in the production-built spatial workspace."""

from http.server import ThreadingHTTPServer
from os import environ
from pathlib import Path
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
                detail.get_by_role('button', name=action, exact=True).click()
                page.get_by_role('dialog').get_by_role('button', name='확인하고 검토 시작', exact=True).click()
                expect(page).to_have_url(f'{origin}/#/screening')

            connect('단구동14통', '단구동14통', '이 사업지 검토 시작')
            visit_spatial()
            expect(panels).to_have_count(0)
            expect(workspace.get_by_text('카탈로그 참고값 353세대', exact=False)).to_be_visible()

            evidence = workspace.get_by_role('button', name='개발안 근거', exact=True)
            dialog = page.get_by_role('dialog', name='개발안 근거')
            footprint = workspace.get_by_role('spinbutton', name='건축면적 (m²)')
            footprint.fill('123.45')
            evidence.focus()
            scroll_before = page.evaluate('window.scrollY')
            page.keyboard.press('Enter')
            expect(dialog).to_be_visible()
            expect(dialog.get_by_role('button', name='닫기')).to_be_focused()
            expect(dialog).to_contain_text('단구동14통 · 현재 개발안')
            expect(dialog).to_contain_text('353세대')
            expect(dialog).to_contain_text('참고 수치')
            expect(dialog).to_contain_text('인허가 확정 여부를 확인할 수 없습니다')
            expect(dialog).to_contain_text('가정값을 입력할 수 있습니다')
            assert 520 <= dialog.bounding_box()['width'] <= 560
            details = dialog.get_by_text('자료 출처 자세히 보기', exact=True)
            original = dialog.get_by_role('link', name='사업지 카탈로그 원문')
            expect(original).to_be_hidden()
            default_height = dialog.bounding_box()['height']
            captures = environ.get('PEAK_EVIDENCE_CAPTURES')
            if captures:
                page.screenshot(path=Path(captures) / 'development-evidence-default.png')
            page.keyboard.press('Tab')
            expect(details).to_be_focused()
            page.keyboard.press('Space')
            expect(original).to_be_visible()
            expect(dialog).to_contain_text('개발안 판본')
            assert dialog.bounding_box()['height'] > default_height
            if captures:
                page.screenshot(path=Path(captures) / 'development-evidence-expanded.png')
            page.keyboard.press('Escape')
            expect(dialog).to_be_hidden()
            expect(evidence).to_be_focused()
            expect(footprint).to_have_value('123.45')
            assert page.evaluate('window.scrollY') == scroll_before
            evidence.click()
            expect(original).to_be_hidden()
            dialog.get_by_role('button', name='닫기').click()
            expect(evidence).to_be_focused()
            workspace.get_by_role('button', name='편집 취소', exact=True).click()

            footprint.fill('123.45')
            workspace.get_by_role('button', name='수정안에 적용').click()
            expect(workspace.get_by_role('button', name='직전 적용 되돌리기')).to_be_enabled()
            evidence.click()
            expect(dialog).to_contain_text('건축면적 123.45㎡ · 사용자 가정')
            expect(dialog).to_contain_text('참고 수치')
            expect(dialog.get_by_text('건축면적 (㎡)', exact=True)).to_have_count(0)
            page.keyboard.press('Escape')
            workspace.get_by_role('button', name='직전 적용 되돌리기').click()
            expect(footprint).to_have_value('')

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
            workspace.get_by_role('button', name='개발안 근거', exact=True).click()
            expect(dialog).to_contain_text('목동14단지아파트')
            expect(dialog).not_to_contain_text('353세대')
            page.keyboard.press('Escape')
            # Exercise exceptional states with synthetic changes to the normal refresh response.
            command_url = '**/api/x1/sessions/*/commands'
            refresh_url = '**/api/x1/sessions/*'
            page.route(command_url, lambda route: route.abort())
            refresh_routes = []
            page.route(refresh_url, lambda route: refresh_routes.append(route))
            apply = workspace.get_by_role('button', name='수정안에 적용')
            refresh = workspace.get_by_role('button', name='현재 검토 다시 불러오기')

            def refresh_evidence():
                footprint.fill('100')
                apply.click()
                expect(refresh).to_be_enabled()
                evidence.click()
                expect(dialog.get_by_text('건축면적은 수정안 편집에서 가정값을 입력할 수 있습니다.')).to_have_count(0)
                page.keyboard.press('Escape')
                refresh.click()
                evidence.click()
                expect(dialog.get_by_role('status')).to_have_text('개발안 근거를 확인하고 있습니다.')
                route = refresh_routes.pop(0)
                response = route.fetch()
                return route, response, response.json()

            route, response, payload = refresh_evidence()
            payload['view']['source']['project_review']['external_evidence']['approval_state'] = 'unavailable'
            route.fulfill(response=response, json=payload)
            expect(dialog).to_contain_text('인허가 자료를 조회하지 못했습니다')
            page.keyboard.press('Escape')

            route, response, payload = refresh_evidence()
            project = payload['view']['source']['project_review']
            catalog = project['basic_information']
            catalog['fields']['공급 예정 세대수'] = None
            payload['view']['request']['plan']['total_units'] = None
            route.fulfill(response=response, json=payload)
            expect(dialog).to_contain_text('현재 연결된 자료에 공급 예정 세대수가 없습니다.')
            page.keyboard.press('Escape')

            route, response, payload = refresh_evidence()
            project = payload['view']['source']['project_review']
            catalog = project['basic_information']
            plan = payload['view']['request']['plan']
            plan.update(total_units=987, evidence_status='observed')
            project['spatial'] = [dict(label='총세대수', value=987, unit='세대', version='synthetic-official',
                                       date='2026-01-01', url=catalog['source_url'], sha256=None,
                                       applied=True, status='observed')]
            route.fulfill(response=response, json=payload)
            expect(dialog).to_contain_text('987세대')
            expect(dialog).to_contain_text('공식 문서 근거')
            expect(dialog).to_contain_text('문서에 기록된 시점의 수치입니다')
            page.keyboard.press('Escape')
            browser.close()
        finally:
            server.shutdown()


if __name__ == '__main__':
    run()
