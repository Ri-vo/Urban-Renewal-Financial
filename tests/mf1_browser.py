"""Run with python -m tests.mf1_browser after building frontend/dist."""
from contextlib import contextmanager
import json
from pathlib import Path
import re
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright


BASE = '/api/management/projects'
PORT = '18765'
ORIGIN = f'http://127.0.0.1:{PORT}'
OUT = Path('tmp/mf1-browser')


@contextmanager
def server(memory):
    command = [sys.executable, '-m', 'services.review_ui.server', '--port', PORT]
    if memory:
        command.append('--management-memory')
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True, encoding='utf-8') as process:
        try:
            assert process.stdout.readline().startswith('Review UI:')
            yield
        finally:
            process.terminate()
            process.wait(timeout=10)


def proposal(page, name):
    page.goto(ORIGIN + '/#/home')
    page.get_by_role('button', name='기존 제안 검토', exact=True).click()
    page.get_by_role('textbox', name='제안 이름', exact=True).fill(name)
    page.get_by_role('button', name='화면에 제안 추가', exact=True).click()
    page.locator('.cv-review-row').filter(has_text=name).click()
    page.get_by_role('button', name='이 제안으로 재개', exact=True).click()
    page.get_by_text(name + ' · 독립 제안 검토', exact=True).click()
    page.get_by_role('button', name='이 제안의 가정 Finance 시작', exact=True).click()
    page.get_by_role('button', name='재계산', exact=True).click()
    expect(page.locator('table.cv-ledger:visible').first).to_be_visible()
    page.get_by_role('link', name='판단 보고서', exact=True).click()
    page.get_by_role('radio', name='보류', exact=False).check()
    page.get_by_role('textbox', name='판단 메모', exact=True).fill(name + ' 검증 메모')
    page.get_by_role('button', name='판단 저장', exact=True).click()
    page.get_by_role('button', name='관리 사업으로 등록', exact=True).click()
    page.get_by_label('관리 시작일', exact=True).fill('2026-11-26')
    page.get_by_label('책임자 (선택)', exact=True).fill(name + ' 담당')
    return page.get_by_role('button', name='기준계획 v1로 등록', exact=True)


def capture(page, name):
    assert page.evaluate('window.innerWidth') == 1440
    page.screenshot(path=OUT / f'{name}.png', full_page=True)


def memory_workflow(page):
    registration_posts = []

    def record_registration(request):
        if request.url == ORIGIN + BASE and request.method == 'POST':
            registration_posts.append(request.url)

    page.on('request', record_registration)
    submit = proposal(page, '독립 제안 A')
    capture(page, '01-registration-form')
    page.locator('#register').get_by_role('button', name='취소', exact=True).click()
    assert page.request.get(ORIGIN + BASE).json() == []
    assert not registration_posts, 'Opening or cancelling registration sent a POST'
    page.get_by_role('button', name='관리 사업으로 등록', exact=True).click()
    expect(page.get_by_label('책임자 (선택)', exact=True)).to_have_value('독립 제안 A 담당')
    capture(page, '02-cancel-and-input-retention')
    with page.expect_response(lambda response: response.url.endswith(BASE) and response.request.method == 'POST') as pending:
        submit.click()
    assert pending.value.status == 201
    assert registration_posts == [ORIGIN + BASE]
    page.remove_listener('request', record_registration)
    first = pending.value.json()
    assert first['baseline_version'] == 1
    assert first['registration']['owner'] == '독립 제안 A 담당'
    assert first['registration']['management_start_date'] == '2026-11-26'
    retry = page.evaluate("""async ({path, registration}) => {
        const post = async body => {
            const response = await fetch(path, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(body),
            });
            return {status: response.status, payload: await response.json()};
        };
        return {
            identical: await post(registration),
            changed: await post({...registration, owner: '충돌 검증용 담당'}),
        };
    }""", {'path': BASE, 'registration': first['registration']})
    assert retry['identical']['status'] == 200
    assert retry['identical']['payload']['id'] == first['id']
    assert retry['changed']['status'] == 409
    management_link = page.get_by_role('link', name='정비 사업 관리 열기', exact=True)
    expect(management_link).to_have_attribute('href', '#/manage/' + first['id'])
    capture(page, '03-registration-success')
    management_link.click()
    expect(page.get_by_text('당시 판단 스냅샷 미지원', exact=True)).to_be_visible()
    selected_tab = page.get_by_role('tab', name='위험·조치', exact=False)
    selected_tab.click()
    original = page.get_by_role('link', name='원래 제안 열기', exact=True)
    original.click()
    expect(page.get_by_role('heading', name='독립 제안 A', exact=True)).to_be_visible()
    capture(page, '04-origin-proposal')
    page.get_by_role('link', name='연결된 관리 사업 열기', exact=True).click()
    expect(selected_tab).to_have_attribute('aria-selected', 'true')
    expect(original).to_be_focused()
    capture(page, '05-management-return')
    page.goto(ORIGIN + '/#/home')
    page.get_by_role('button', name='업무 시작', exact=True).click()
    management_path = '#/manage/' + first['id']
    home_link = page.get_by_role('link', name='관리 페이지', exact=True)
    expect(home_link).to_have_attribute('href', management_path)
    capture(page, '06-home-reentry')
    home_link.click()
    expect(page).to_have_url(ORIGIN + '/' + management_path)
    expect(page.get_by_role('link', name='원래 제안 열기', exact=True)).to_be_visible()
    page.get_by_role('link', name='원래 제안 열기', exact=True).click()
    expect(page.get_by_role('heading', name='독립 제안 A', exact=True)).to_be_visible()
    sidebar_link = page.get_by_role('navigation', name='peak 작업 흐름').locator(
        f'a[href="{management_path}"]')
    sidebar_link.click()
    expect(page).to_have_url(ORIGIN + '/' + management_path)
    expect(sidebar_link).to_have_attribute('aria-current', 'page')
    expect(page.get_by_role('link', name='원래 제안 열기', exact=True)).to_be_visible()
    capture(page, '12-sidebar-reentry')

    submit = proposal(page, '독립 제안 B')
    responses = []

    def lose_acknowledgement(route):
        if route.request.method != 'POST':
            route.continue_()
            return
        actual = route.fetch()
        responses.append((actual.status, actual.json()))
        route.abort()

    page.route('**' + BASE, lose_acknowledgement)
    submit.click()
    expect(page.get_by_role('link', name='정비 사업 관리 열기', exact=True)).to_be_visible()
    page.unroute('**' + BASE, lose_acknowledgement)
    status, second = responses[0]
    assert status == 201 and second['id'] != first['id']
    assert second['registration']['site'] == first['registration']['site']
    assert page.request.get(ORIGIN + BASE + '/' + first['id']).json() == first
    capture(page, '07-lost-response-recovered')
    (OUT / 'registration-evidence.json').write_text(json.dumps({
        'viewport_css_px': 1440,
        'first': {'status': pending.value.status, 'id': first['id'], 'baseline_version': first['baseline_version']},
        'lost_acknowledgement': {'status': status, 'id': second['id']},
        'same_site': True,
        'retry': {'identical_status': retry['identical']['status'], 'conflict_status': retry['changed']['status']},
    }, indent=2), encoding='utf-8')
    print('Browser memory: 201, cancel without POST, baseline, home/origin/sidebar reentry, focus/tab, A/B and lost response PASS')


def unavailable_workflow(page):
    submit = proposal(page, '저장소 미설정 검증')
    with page.expect_response(lambda response: response.url.endswith(BASE) and response.request.method == 'POST') as pending:
        submit.click()
    assert pending.value.status == 503
    expect(page.get_by_text('사업관리 저장소 미설정 · 등록할 수 없습니다', exact=True)).to_be_visible()
    expect(page.get_by_label('책임자 (선택)', exact=True)).to_have_value('저장소 미설정 검증 담당')
    capture(page, '08-storage-unconfigured')
    print('Browser unconfigured storage: 503 and retained input PASS')


def atlas_round_trip(page):
    source_reply = page.request.get(ORIGIN + '/api/review/source?case=recorded')
    assert source_reply.ok
    source = source_reply.json()['response']
    site = source['records'][0]
    registration = {
        'proposal_id': 'mf1-atlas-round-trip', 'site': {'id': site['site_id']},
        'plan_ref': 'mf1-fixture-plan', 'scenario_ref': 'mf1-fixture-scenario',
        'source_snapshot': {'source_version': source['source_version'], 'snapshot_id': source['snapshot_id']},
        'provenance': {'judgment_evidence': {
            'mode': 'recorded', 'siteId': site['site_id'], 'siteVersion': site['version'],
            'sourceVersion': source['source_version'], 'snapshot': source['snapshot_id'],
        }},
        'management_start_date': '2026-11-26', 'baseline': {'purpose': 'browser route fixture'},
    }
    response = page.request.post(ORIGIN + BASE, data=registration)
    assert response.status == 201, response.text()
    project = response.json()
    path = BASE + '/' + project['id']
    version = project['forecast_version']
    for index in range(1, 16):
        milestone = page.request.post(ORIGIN + path + '/milestones', data={
            'expected_version': version, 'name': f'검증 일정 {index:02d}', 'category': '검증',
            'baseline_date': None, 'forecast_date': f'2026-12-{index:02d}', 'actual_date': None,
            'owner': None, 'status': 'planned', 'evidence': None, 'predecessors': [], 'reason': '검증 일정',
        })
        assert milestone.ok, milestone.text()
        version = milestone.json()['forecast_version']
    management_url = ORIGIN + '/#/manage/' + project['id']
    page.goto(management_url)
    row = page.locator('.pm-gantt-row').filter(has_text='검증 일정 15')
    row.click()
    expect(row).to_have_attribute('aria-pressed', 'true')
    page.evaluate('window.scrollTo(0, document.documentElement.scrollHeight)')
    saved_scroll = page.evaluate('window.scrollY')
    assert saved_scroll > 0
    atlas = page.get_by_role('link', name='사업지 지도 열기', exact=True)
    # DOM click keeps the management scroll position before the hash navigation.
    atlas.evaluate('link => link.click()')
    expect(page.get_by_text('등록 당시 원천 확인 · 현재 지적 자료는 참고용입니다.', exact=True)).to_be_visible()
    capture(page, '09-bound-atlas')
    page.go_back()
    expect(page).to_have_url(management_url)
    expect(atlas).to_be_focused()
    expect(row).to_have_attribute('aria-pressed', 'true')
    assert abs(page.evaluate('window.scrollY') - saved_scroll) <= 1
    capture(page, '10-atlas-return-row-scroll')
    print('Browser recorded Atlas: source binding, selected row, focus and scroll PASS')


def delayed_registration(page):
    submit = proposal(page, '지연 응답 제안 A')
    held = []

    def hold_response(route):
        if route.request.method == 'POST':
            held.append((route, route.fetch()))
        else:
            route.continue_()

    page.route('**' + BASE, hold_response)
    with page.expect_request(lambda request: request.url.endswith(BASE) and request.method == 'POST'):
        submit.click()
    other_submit = proposal(page, '지연 응답 제안 B')
    assert len(held) == 1
    route, response = held[0]
    assert response.status == 201
    old_id = response.json()['id']
    with page.expect_response(lambda reply: reply.url.endswith(BASE) and reply.request.method == 'POST'):
        route.fulfill(response=response)
    page.unroute('**' + BASE, hold_response)
    expect(other_submit).to_be_enabled()
    expect(page.locator('#register').get_by_role('link', name='정비 사업 관리 열기')).to_have_count(0)
    expect(page.get_by_label('책임자 (선택)', exact=True)).to_have_value('지연 응답 제안 B 담당')
    capture(page, '11-delayed-response-isolated')
    with page.expect_response(lambda reply: reply.url.endswith(BASE) and reply.request.method == 'POST') as pending:
        other_submit.click()
    assert pending.value.status == 201 and pending.value.json()['id'] != old_id
    expect(page.get_by_role('link', name='정비 사업 관리 열기', exact=True)).to_have_attribute(
        'href', '#/manage/' + pending.value.json()['id'])
    print('Browser delayed registration: previous project response isolated PASS')


def management_list_states(page):
    held = []
    endpoint = ORIGIN + BASE
    loading = page.get_by_text('관리 사업을 불러오는 중입니다', exact=True)
    empty = page.get_by_text('등록한 관리 사업이 없습니다', exact=True)
    failed = page.get_by_text('관리 사업 목록 조회 실패', exact=True)

    page.route(endpoint, lambda route: held.append(route))
    page.goto(ORIGIN + '/#/home')
    page.get_by_role('button', name='업무 시작', exact=True).click()
    expect(loading).to_be_visible()
    expect(empty).to_have_count(0)
    expect(failed).to_have_count(0)
    capture(page, '13-list-loading')
    assert len(held) == 1
    assert held[0].request.method == 'GET'
    response = held[0].fetch()
    assert response.status == 200 and response.json() == []
    held[0].fulfill(response=response)
    expect(empty).to_be_visible()
    expect(loading).to_have_count(0)
    expect(failed).to_have_count(0)
    capture(page, '14-list-empty')

    page.unroute(endpoint)
    page.route(endpoint, lambda route: route.fulfill(status=500, json={'error': 'test_list_failure'}))
    page.reload()
    page.get_by_role('button', name='업무 시작', exact=True).click()
    expect(failed).to_be_visible()
    expect(loading).to_have_count(0)
    expect(empty).to_have_count(0)
    capture(page, '15-list-get-failure')
    print('Browser management list: loading, HTTP 200 empty, HTTP 500 distinct PASS')


def previous_session_result(page):
    name = '이전 세션 수치 검증'
    proposal(page, name)
    results = page.get_by_role('table', name='기본 조건과 스트레스 조건 결과')
    revenue_row = results.get_by_role('row').filter(
        has=page.get_by_role('rowheader', name='가정 매출', exact=True))
    revenue = revenue_row.get_by_role('cell').first
    expect(revenue).to_have_text(re.compile(r'^\d[\d,]*원$'))
    capture(page, '16-before-session-reload')
    page.reload()
    expect(page.get_by_text('현재 입력의 결과 미산정', exact=False)).to_be_visible()
    expect(revenue).to_have_text('미산정')
    expect(page.get_by_role('textbox', name='판단 메모', exact=True)).to_have_value(name + ' 검증 메모')
    capture(page, '17-restored-inputs-without-prior-result')
    print('Browser previous session: saved memo restored and previous result withheld before recalculation PASS')


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='chrome')
        for memory, workflow in [
            (True, memory_workflow), (True, atlas_round_trip),
            (True, delayed_registration), (False, unavailable_workflow),
            (True, management_list_states), (True, previous_session_result),
        ]:
            with server(memory), browser.new_context(viewport={'width': 1440, 'height': 1100}) as context:
                page = context.new_page()
                try:
                    workflow(page)
                except Exception:
                    capture(page, 'last-state')
                    raise
        browser.close()


if __name__ == '__main__':
    main()
