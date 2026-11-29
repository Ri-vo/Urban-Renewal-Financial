"""Verify direct risk creation using Chrome and the memory-backed management server."""
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from domain.finance import dev1_model
from services.x1_consumer.factory import build_pipeline

from .mf1_browser import BASE, ORIGIN, server
from .mf2_browser import capture


def workflow(page, output):
    headers = {'Origin': ORIGIN}
    finance_input = build_pipeline(calculate=False).view()['request']
    plan, scenario = finance_input['plan'], finance_input['scenario']

    def register(proposal_id):
        response = page.request.post(ORIGIN + BASE, headers=headers, data={
            'proposal_id': proposal_id,
            'site': {'id': plan['site_id'], 'name': '위험 등록 검증 사업지'},
            'plan_ref': plan['plan_id'], 'scenario_ref': scenario['scenario_id'],
            'source_snapshot': {'source_version': plan['source_version']},
            'provenance': {'source': 'synthetic'},
            'management_start_date': '2026-06-01', 'baseline': {'finance_input': finance_input},
        })
        assert response.status == 201, response.text()
        return response.json()['id']

    first = register('mf2-risk-create-a')
    second = register('mf2-risk-create-b')
    url = f'{ORIGIN}{BASE}/{first}'
    other = f'{ORIGIN}{BASE}/{second}'
    post_url = url + '/risks'

    def get(endpoint):
        response = page.request.get(endpoint)
        assert response.ok, response.text()
        return response.json()

    def open_tab():
        page.goto(f'{ORIGIN}/#/manage/{first}')
        page.get_by_role('tab', name='위험·조치').click()

    def calculate(endpoint, project_id):
        project = get(endpoint)
        response = page.request.post(endpoint + '/calculations', headers=headers, data={
            'baseline_version': project['baseline_version'], 'forecast_version': project['forecast_version'],
            'model': dev1_model.MODEL, 'input': finance_input,
        })
        assert response.status == 200, response.text()
        record = response.json()
        assert record['result']['status'] == 'calculated'
        assert record['binding']['project_id'] == project_id
        summary = get(endpoint)['calculations'][record['id']]
        assert summary == {'id': record['id'], 'binding': record['binding'], 'status': 'current'}
        return record['id']

    first_finance = calculate(url, first)
    second_finance = calculate(other, second)
    assert first_finance != second_finance
    open_tab()
    launch = page.get_by_role('button', name='위험 직접 등록')
    editor = page.locator('.pm-editor')
    submit = editor.get_by_role('button', name='저장', exact=True)
    before = get(url)
    before_history = get(url + '/history')
    other_before = get(other)
    other_history = get(other + '/history')
    assert first != second
    assert before['registration']['site']['id'] == other_before['registration']['site']['id']
    posts = []

    def log_post(request):
        if request.method == 'POST' and request.url == post_url:
            posts.append(request.post_data_json)

    page.on('request', log_post)
    launch.click()
    expect(editor.get_by_label('위험 원인')).to_be_focused()
    capture(page, output, '01-form')
    submit.click()
    expect(editor.get_by_role('alert')).to_contain_text('필수 입력')
    capture(page, output, '02-required')
    editor.get_by_role('button', name='취소').click()
    expect(launch).to_be_focused()
    assert not posts and get(url) == before and get(url + '/history') == before_history

    def fill(cause):
        launch.click()
        editor.get_by_label('위험 원인').fill(cause)
        editor.get_by_label('영향').fill('검토 일정 지연')
        editor.get_by_label('등록 사유').fill('직접 등록 검증')
        editor.get_by_label('담당자').fill('시험 담당')
        editor.get_by_label('대응 기한').fill('2027-02-10')
        editor.get_by_label('대응 조치').fill('대체 일정 검토')

    def post_from_ui(expected_status):
        with page.expect_response(lambda response: response.url == post_url and response.request.method == 'POST') as wait:
            submit.click()
        response = wait.value
        assert response.status == expected_status, f'Expected HTTP {expected_status}, got {response.status}'

    def milestone(endpoint):
        response = page.request.post(endpoint + '/milestones', headers=headers, data={
            'expected_version': get(endpoint)['forecast_version'], 'name': '외부 변경 일정', 'category': 'review',
            'baseline_date': None, 'forecast_date': None, 'actual_date': None, 'owner': None,
            'status': 'planned', 'predecessors': [], 'reason': '독립 변경', 'evidence': None,
        })
        assert response.ok, response.text()
        return response.json()['milestone']['id']

    fill('직접 입력 위험')
    editor.get_by_label('위험 상태').select_option('closed')
    submit.click()
    expect(editor.get_by_role('alert')).to_contain_text('종료 근거')
    assert not posts
    editor.get_by_label('위험 상태').select_option('open')
    milestone_id = milestone(url)
    post_from_ui(409)
    expect(editor.get_by_role('alert')).to_contain_text('409 충돌')
    expect(editor.get_by_label('위험 원인')).to_have_value('직접 입력 위험')
    capture(page, output, '03-conflict')
    editor.get_by_label('최신 전망', exact=False).check()
    editor.get_by_label('원인 일정').select_option(milestone_id)
    change_id = get(url + '/history')[-1]['id']
    editor.get_by_label('관련 변경 이력').select_option(change_id)
    finance = editor.get_by_label('관련 사업수지 계산')
    expect(finance.locator(f'option[value="{second_finance}"]')).to_have_count(0)
    finance.select_option(first_finance)
    page.route(post_url, lambda route: route.fulfill(status=503, json={'error': 'management_storage_unconfigured'}))
    post_from_ui(503)
    expect(editor.get_by_role('alert')).to_contain_text('503 저장 실패')
    expect(editor.get_by_label('담당자')).to_have_value('시험 담당')
    expect(finance).to_have_value(first_finance)
    capture(page, output, '04-unavailable-draft-retained')
    page.unroute(post_url)

    next_version = get(url)['forecast_version'] + 1
    count = len(posts)
    saved_records = []

    def record_success(route):
        response = route.fetch(max_retries=0)
        if response.status == 200:
            saved_records.append(response.json())
        route.fulfill(response=response)

    page.route(post_url, record_success)
    with page.expect_response(lambda response: response.url == post_url and response.request.method == 'POST') as wait:
        editor.evaluate("(form) => { form.requestSubmit(); form.requestSubmit(); }")
    reply = wait.value
    assert reply.status == 200, f'Expected HTTP 200, got {reply.status}'
    expect(editor).to_have_count(0)
    page.unroute(post_url)
    assert len(saved_records) == 1
    risk = saved_records[0]
    assert len(posts) == count + 1
    assert posts[-1]['finance_ref'] == risk['finance_ref'] == first_finance
    assert posts[-1]['milestone_id'] == risk['milestone_id'] == milestone_id
    assert posts[-1]['change_id'] == risk['change_id'] == change_id
    project = get(url)
    history = get(url + '/history')
    assert project['forecast_version'] == next_version and project['risks'][risk['id']] == risk
    assert any(entry['entity'] == 'risk:' + risk['id'] and entry['new'] == risk
               and entry['forecast_version'] == next_version for entry in history)
    assert get(other) == other_before and get(other + '/history') == other_history
    expect(page.get_by_role('button', name='직접 입력 위험', exact=False)).to_be_visible()
    expect(page.locator('.pm-risk-detail')).to_contain_text('검토 일정 지연')
    capture(page, output, '05-success-list-detail-history')
    page.reload()
    open_tab()
    expect(page.get_by_role('button', name='직접 입력 위험', exact=False)).to_be_visible()
    assert get(url)['risks'][risk['id']]['finance_ref'] == first_finance
    expect(page.locator('.pm-risk-detail')).to_contain_text('사업수지 전망 1차 · 이전 계산')
    capture(page, output, '08-finance-after-reentry')

    foreign_milestone = milestone(other)
    foreign_change = get(other + '/history')[-1]
    assert foreign_change['project_id'] == second and foreign_change['new']['id'] == foreign_milestone
    foreign_refs = {
        'milestone_id': foreign_milestone,
        'change_id': foreign_change['id'],
        'finance_ref': second_finance,
    }
    previous = get(url)
    denials = {}
    foreign_project = get(other)
    foreign_history = get(other + '/history')
    for field, foreign in foreign_refs.items():
        data = {**posts[-1], 'expected_version': previous['forecast_version'], field: foreign}
        denied = page.request.post(post_url, headers=headers, data=data)
        assert denied.status == 400 and denied.json()['error'] == 'invalid_reference', denied.text()
        denials[field] = {'id': foreign, 'status': denied.status, 'error': denied.json()['error']}
    assert get(url) == previous and get(url + '/history') == history
    assert get(other) == foreign_project and get(other + '/history') == foreign_history

    fill('응답 유실 위험')
    baseline_count = len(get(url)['risks'])

    def lose_response(route):
        assert route.fetch(max_retries=0).status == 200
        route.abort()

    page.route(post_url, lose_response)
    submit.click()
    expect(editor.get_by_role('alert')).to_contain_text('일치 후보')
    expect(editor.get_by_role('alert')).to_contain_text('재전송을 잠갔습니다')
    expect(submit).to_be_disabled()
    assert len(get(url)['risks']) == baseline_count + 1
    capture(page, output, '06-lost-response')
    page.unroute(post_url)
    editor.get_by_role('button', name='닫기').click()

    fill('서버에 도착하지 않은 요청')
    before_abort = get(url)
    history_before_abort = get(url + '/history')
    page.route(post_url, lambda route: route.abort())
    submit.click()
    expect(editor.get_by_role('alert')).to_contain_text('일치 후보 없음')
    expect(submit).to_be_disabled()
    assert get(url) == before_abort and get(url + '/history') == history_before_abort
    capture(page, output, '07-unconfirmed-no-candidate')
    page.unroute(post_url)
    evidence = {
        'project_a': first, 'project_b': second,
        'created_risk': {'id': risk['id'], 'finance_ref': risk['finance_ref'],
                         'milestone_id': risk['milestone_id'], 'change_id': risk['change_id'],
                         'forecast_version': next_version},
        'foreign_reference_rejections': denials,
    }
    (output / 'reference-results.json').write_text(json.dumps(evidence, indent=2) + '\n', encoding='utf-8')


def main():
    output = Path('tmp/mf2-risk-create-browser')
    output.mkdir(parents=True, exist_ok=True)
    with server(True), sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='chrome')
        with browser.new_context(viewport={'width': 1440, 'height': 1100}) as context:
            workflow(context.new_page(), output)
        browser.close()
    print('MF2 direct risk creation HTTP + Chrome at 1440 CSS px passed')


if __name__ == '__main__':
    main()
