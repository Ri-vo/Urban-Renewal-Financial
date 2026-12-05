"""Browser check for #240: unapplied Review edits block target changes and capture without losing input."""

from http.server import ThreadingHTTPServer
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from .atlas_parcel_fixture import FixtureHandler


def run():
    with ThreadingHTTPServer(('127.0.0.1', 0), FixtureHandler) as server, sync_playwright() as playwright:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = playwright.chromium.launch(channel='chrome')
            page = browser.new_page(viewport={'width': 1440, 'height': 1000})
            origin = f'http://127.0.0.1:{server.server_port}'
            page.goto(f'{origin}/#/atlas')
            navigation = page.get_by_role('navigation', name='peak 작업 흐름')
            page.get_by_role('button', name='전체 카탈로그', exact=True).click()
            results = page.locator('.atlas-results-pane')
            results.get_by_role('searchbox').fill('단구동14통')
            results.get_by_role('button', name='검색', exact=True).click()
            results.get_by_role('button', name='단구동14통', exact=True).click()
            detail = page.get_by_role('region', name='사업지 상세')
            detail.get_by_role('checkbox', name='기록된 사업지와 검토 자료의 범위를 확인했습니다.').check()
            detail.get_by_role('button', name='이 사업지 검토 시작', exact=True).click()
            expect(page).to_have_url(f'{origin}/#/screening')

            def spatial():
                navigation.get_by_role('link', name='물량 편집·기준안과 수정안 비교', exact=True).click()
                return page.locator('.cv-spatial-workspace').get_by_role('spinbutton', name='건축면적 (m²)')

            footprint = spatial()
            original = footprint.input_value()
            footprint.fill('123.45')

            page.goto(f'{origin}/#/finance')
            target = page.get_by_role('region', name='현재 검토 대상').locator('button[aria-controls="pf-target-options"]')
            notice = page.get_by_text('편집 중인 값을 적용하거나 되돌린 뒤 검토 대상을 변경할 수 있습니다.', exact=True)
            capture = page.get_by_role('button', name='이 검토를 Pipeline에 보관', exact=True)
            expect(notice).to_be_visible()
            expect(target).to_be_disabled()
            capture_count = capture.count()
            if capture_count:
                expect(capture).to_be_disabled()

            # Moving between Review pages keeps the unapplied value; nothing is applied or dropped silently.
            expect(spatial()).to_have_value('123.45')

            page.goto(f'{origin}/#/finance')
            page.get_by_role('button', name='편집 중인 입력 모두 취소', exact=True).click()
            expect(notice).to_have_count(0)
            expect(target).to_be_enabled()
            if capture_count:
                expect(capture).to_be_enabled()
            expect(spatial()).to_have_value(original)
            print(f'ok: target change and capture blocked, value kept, explicit discard restored {original!r}; '
                  f'capture button present={bool(capture_count)}')
            browser.close()
        finally:
            server.shutdown()


if __name__ == '__main__':
    run()
