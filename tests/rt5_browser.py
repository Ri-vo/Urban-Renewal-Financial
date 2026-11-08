"""Replay the built offline RT5 cutover in Chrome. Requires Python Playwright."""

from contextlib import contextmanager
from pathlib import Path
import socket
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright


@contextmanager
def review_server(port, *options):
    command = [sys.executable, '-m', 'services.review_ui.server', '--port', str(port), *options]
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True, encoding='utf-8') as server:
        try:
            assert server.stdout.readline().startswith('Review UI: ')
            yield
        finally:
            server.terminate()
            server.wait(timeout=10)


def replay_cutover(page, port, evidence):
    origin = f'http://127.0.0.1:{port}'
    legacy_key = 'urban-review-context'
    note = 'RT5 rollback note'

    with review_server(port):
        page.goto(origin)
        page.locator('#select').click()
        expect(page.locator('#run')).to_contain_text('revision')
        page.locator('#rate').fill('0')
        page.locator('#edit button[type=submit]').click()
        expect(page.locator('#message')).to_contain_text('조건 적용 완료')
        page.locator('#note').fill(note)
        page.locator('#calculate').click()
        expect(page.locator('#finance table')).to_be_visible()

    with review_server(port, '--react-candidate'):
        page.goto(origin)
        expect(page).to_have_url(origin + '/candidate/')
        expect(page.get_by_role('heading', name='선택 사업지 · Screening')).to_be_visible()
        expect(page.get_by_role('heading', name='대안의 조건')).to_have_count(0)
        page.get_by_role('link', name='기존 입력으로 레거시 열기').click()
        expect(page.locator('#note')).to_have_value(note)
        expect(page.locator('#rate')).to_have_value('0')
        expect(page.locator('#finance table')).to_have_count(0)
        page.get_by_role('link', name='React 후보 검토 열기').click()
        print('PASS enable, rollback link, retained note/0 bps, hidden old numbers, re-entry', flush=True)

        source_mode = page.get_by_label('원천 조회 모드')
        inspect = page.get_by_role('button', name='원천 조회 / 재조회')
        mock_url = '**/api/review/source?case=mock'
        delayed = []
        page.route(mock_url, lambda route: delayed.append(route))
        with page.expect_request(mock_url):
            inspect.click()
        source_mode.select_option('empty')
        inspect.click()
        expect(page.get_by_text('정상 조회 0건', exact=False)).to_be_visible()
        expect(page.get_by_role('button', name='기록자료를 명시적으로 열기')).to_have_count(0)
        assert len(delayed) == 1
        delayed[0].fulfill(response=delayed[0].fetch())
        expect(page.get_by_text('정상 조회 0건', exact=False)).to_be_visible()
        expect(page.get_by_role('button', name='이 사업지로 Plan·Finance 연결')).to_have_count(0)
        page.unroute(mock_url)

        def contradictory(route):
            response = route.fetch()
            data = response.json()
            data['view']['can_select'] = True
            route.fulfill(response=response, json=data)

        stale_url = '**/api/review/source?case=stale'
        page.route(stale_url, contradictory)
        source_mode.select_option('stale')
        inspect.click()
        expect(page.get_by_text('원천 응답 실패 또는 계약 불일치', exact=False)).to_be_visible()
        expect(page.get_by_role('button', name='이 사업지로 Plan·Finance 연결')).to_have_count(0)
        page.unroute(stale_url)

        source_mode.select_option('timeout')
        inspect.click()
        expect(page.get_by_text('조회 실패/미확인', exact=False)).to_be_visible()
        page.get_by_role('button', name='기록자료를 명시적으로 열기').click()
        expect(page.get_by_text('원 조회 timeout 유지', exact=False)).to_be_visible()
        select = page.get_by_role('button', name='이 사업지로 Plan·Finance 연결')
        expect(select).to_be_disabled()
        page.get_by_role('checkbox').check()
        with page.expect_response('**/api/review/sessions') as selected:
            select.click()
        original = selected.value.json()
        expect(page.get_by_text('Rule OFF / 법적 상한 미확인', exact=False)).to_be_visible()
        expect(page.get_by_text('법규 needs_expert', exact=False)).to_be_visible()
        expect(page.locator('dt')).to_have_count(7)
        claim = original['view']['claim_boundary']
        assert claim['legal_threshold'] is None and claim['legal_rule_active'] is False
        page.screenshot(path=evidence/'react-candidate.png', full_page=True)
        print('PASS empty, delayed source, contradictory flags, fallback acknowledgment, seven Claims and Rule OFF', flush=True)

        page.get_by_role('button', name='이 후보로 레거시 검토 계속').click()
        expect(page).to_have_url(origin + '/legacy/')
        handoff = page.evaluate('(key) => JSON.parse(sessionStorage.getItem(key))', legacy_key)
        assert handoff['sourceSnapshot'] == original['view']['snapshot_id']
        assert handoff['sourceSelection']['source_case'] == 'timeout'
        assert handoff['sourceSelection']['use_fallback'] is True
        assert handoff['baseline'] == handoff['alternative'] == original['view']['request']
        assert set(handoff) == {'version', 'case', 'baseline', 'alternative', 'decision', 'note',
                                'sourceSelection', 'sourceSnapshot'}
        expect(page.locator('#finance table')).to_have_count(0)

        bad_handoff = {**handoff, 'sourceSnapshot': 'f' * 64}
        page.evaluate('([key, value]) => sessionStorage.setItem(key, JSON.stringify(value))',
                      [legacy_key, bad_handoff])
        page.reload()
        page.locator('#restore').click()
        expect(page.locator('#message')).to_contain_text('snapshot이 변경되었습니다.')
        expect(page.locator('#finance table, #comparison table')).to_have_count(0)
        page.evaluate('([key, value]) => sessionStorage.setItem(key, JSON.stringify(value))',
                      [legacy_key, handoff])
        page.reload()
        with page.expect_response('**/api/review/sessions') as rebuilt:
            page.locator('#restore').click()
        restored = rebuilt.value.json()
        expect(page.locator('#message')).to_contain_text('입력·메모 복원 완료')
        assert restored['session_id'] != original['session_id']
        assert restored['view']['snapshot_id'] == original['view']['snapshot_id']
        assert restored['source_selection'] == original['source_selection']
        expect(page.locator('#source')).to_contain_text(original['view']['mapping']['site_id'])
        expect(page.locator('#finance table, #comparison table')).to_have_count(0)
        print('PASS input-only handoff, snapshot mismatch rejected, exact fallback rebuilt in fresh session', flush=True)

        page.locator('#calculate').click()
        expect(page.locator('#finance table')).to_be_visible()
        expect(page.locator('#comparison table')).to_have_count(2)
        page.screenshot(path=evidence/'legacy-recalculated.png', full_page=True)
        page.locator('#undo').click()
        expect(page.locator('#finance table, #comparison table')).to_have_count(0)
        page.locator('#note').fill(note)

    with review_server(port):
        page.goto(origin)
        expect(page).to_have_url(origin + '/')
        expect(page.locator('#note')).to_have_value(note)
        expect(page.locator('#finance table, #comparison table')).to_have_count(0)
        page.locator('#restore').click()
        expect(page.locator('#message')).to_contain_text('입력·메모 복원 완료')
        page.locator('#calculate').click()
        expect(page.locator('#finance table')).to_be_visible()
        assert page.request.get(origin + '/candidate/').status == 404
        print('PASS flag-off restart, legacy restore/recalculate, disabled candidate route', flush=True)

    with review_server(port, '--react-candidate'):
        page.goto(origin)
        expect(page).to_have_url(origin + '/candidate/')
        page.get_by_role('link', name='기존 입력으로 레거시 열기').click()
        expect(page.locator('#note')).to_have_value(note)
        expect(page.locator('#finance table, #comparison table')).to_have_count(0)
        print('PASS flag-on restart, prior inputs still available and results hidden', flush=True)


if __name__ == '__main__':
    evidence = Path(sys.argv[1])
    evidence.mkdir(parents=True, exist_ok=True)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='chrome')
        print(f'Chrome {browser.version} / Python {sys.version.split()[0]}', flush=True)
        page = browser.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        replay_cutover(page, port, evidence)
        assert not errors, errors
        browser.close()
