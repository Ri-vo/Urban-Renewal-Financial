"""Built React Pipeline with a fictional B1 catalog and the real Review handler."""
import argparse
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from services.review_ui.server import Handler
from tests.site_identity_fixture import use_synthetic_catalog


def workflow(page, origin, evidence):
    page.goto(origin)
    runs = []
    for index, decision in enumerate(('continue', 'hold')):
        page.get_by_label('원천 조회 모드').select_option('recorded')
        page.get_by_role('button', name='자료 조회 / 다시 조회', exact=True).click()
        choices = page.get_by_role('list', name='검토할 사업지').get_by_role('button')
        expect(choices).to_have_count(7)
        choices.nth(index).click()
        page.get_by_role('checkbox', name='이 자료는 사업지와 근거 확인에 사용', exact=False).check()
        page.get_by_role('button', name='이 사업지로 계획·수지 검토 시작').click()
        with page.expect_response('**/api/x1/sessions/*/commands') as response:
            page.get_by_role('button', name='명시적 가정 연결 · 재계산').click()
        run = response.value.json()
        assert run['view']['result']['status'] == 'calculated'
        runs.append(run)
        page.get_by_label('수동 판단').select_option(decision)
        page.get_by_label('검토 메모').fill(f'deal-{index}')
        page.get_by_role('button', name='이 검토를 Pipeline에 보관').click()
        expect(page.get_by_role('table', name='대안 월별 수지 (원)')).to_be_visible()
        if index == 0:
            page.get_by_role('button', name='후보를 새로 찾기').click()

    assert runs[0]['session_id'] != runs[1]['session_id']
    rows = page.locator('.pipeline-overview > li')
    expect(rows).to_have_count(2)
    for index, decision in enumerate(('continue', 'hold')):
        expect(rows.nth(index)).to_contain_text('동일 Site 참조 통합 · 제안별 기록 보존')
        rows.nth(index).get_by_role('button', name='Synthetic Renewal Site · 열기').click()
        expect(page.get_by_label('검토 메모')).to_have_value(f'deal-{index}')
        expect(page.get_by_label('수동 판단')).to_have_value(decision)
        expect(page.get_by_role('table', name='대안 월별 수지 (원)')).to_be_visible()
        run = runs[index]
        current = page.request.get(f"{origin}/api/x1/sessions/{run['session_id']}").json()
        assert current['view']['result'] == run['view']['result']

    matrix = page.get_by_role('region', name='Pipeline 제안 자료 비교')
    matrix.get_by_role('checkbox').nth(0).check()
    matrix.get_by_role('checkbox').nth(1).check()
    refresh = matrix.get_by_role('button', name='선택 제안의 원천 재확인')
    shared = '동일 Site 참조 통합 · 제안별 기록 보존'
    matches = rows.get_by_text(shared, exact=False)
    refresh.click()
    expect(matrix.get_by_role('table')).to_be_visible()
    expect(matches).to_have_count(2)

    recorded = page.request.get(f'{origin}/api/review/source?case=recorded').json()
    for state, expected in (
        ('stale', '원천 최신성 확인 필요'),
        ('replaced', '저장한 원천 판본·snapshot과 현재 자료가 다름'),
    ):
        def change_one_response(route):
            payload = route.fetch().json()
            response, view = payload['response'], payload['view']
            if state == 'stale':
                for source in (response, view):
                    source.update(state='stale', freshness={'retrieval': 'stale', 'reference': 'current'})
                view['can_select'] = False
            else:
                for source in (response, view):
                    source['snapshot_id'] = 'b' * 64
                for row in [*response['records'], *view['sites']]:
                    row.pop('verified_site_identity', None)
            route.fulfill(json=payload)

        url = '**/api/review/source?case=recorded'
        page.route(url, change_one_response, times=1)
        refresh.click()
        expect(matrix.get_by_role('table')).to_be_visible()
        expect(matches).to_have_count(0)
        expect(rows.get_by_text(expected, exact=False)).to_have_count(1)
        expect(rows.get_by_text('검증된 공식 Site 참조 · 일치하는 제안 없음', exact=False)).to_have_count(1)
        for index, decision in enumerate(('continue', 'hold')):
            rows.nth(index).get_by_role('button', name='Synthetic Renewal Site · 열기').click()
            expect(page.get_by_label('검토 메모')).to_have_value(f'deal-{index}')
            expect(page.get_by_label('수동 판단')).to_have_value(decision)
        assert page.request.get(f'{origin}/api/review/source?case=recorded').json() == recorded
        refresh.click()
        expect(matrix.get_by_role('table')).to_be_visible()
        expect(matches).to_have_count(2)

    page.get_by_role('region', name='Deal Pipeline').screenshot(path=evidence)
    print('PASS 1440px Pipeline: independent deals and Runs; stale or replaced evidence removes grouping until reverified')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    args = parser.parse_args()
    args.evidence.parent.mkdir(parents=True, exist_ok=True)
    with use_synthetic_catalog(), ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel='chrome')
                with browser.new_context(viewport={'width': 1440, 'height': 1000}) as context:
                    workflow(context.new_page(), f'http://127.0.0.1:{server.server_port}', args.evidence)
                browser.close()
        finally:
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    main()

