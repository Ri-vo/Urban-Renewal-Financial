"""Run after building frontend/dist. Uses the real memory-backed management HTTP server."""
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from services.x1_consumer.factory import build_pipeline

from .mf1_browser import BASE, ORIGIN, OUT as MF1_OUTPUT, atlas_round_trip, proposal, server


def register(page, name):
    submit = proposal(page, name)
    with page.expect_response(lambda response: response.url.endswith(BASE) and response.request.method == 'POST') as pending:
        submit.click()
    response = pending.value
    assert response.status == 201, response.text()
    return response.json()['id']


def save(page, editor, suffix, status=200):
    with page.expect_response(lambda response: response.url.endswith(suffix) and response.request.method == 'POST') as pending:
        editor.get_by_role('button', name='저장', exact=True).click()
    response = pending.value
    assert response.status == status, f'{response.url}: expected {status}, received {response.status}'
    if status >= 400:
        return None
    return response.json()


def capture(page, output, name):
    assert page.evaluate('window.innerWidth') == 1440
    page.screenshot(path=output / f'{name}.png', full_page=True)


def verify_supported_calculation(page, output):
    request = build_pipeline(calculate=False).view()['request']
    plan, scenario = request['plan'], request['scenario']
    headers = {'Origin': ORIGIN}
    registration = page.request.post(ORIGIN + BASE, headers=headers, data={
        'proposal_id': 'mf2-supported-calculation',
        'site': {'id': plan['site_id'], 'name': 'MF2 지원 계산 검증'},
        'plan_ref': plan['plan_id'], 'scenario_ref': scenario['scenario_id'],
        'source_snapshot': {'source_version': plan['source_version']},
        'provenance': {'source': 'synthetic'},
        'management_start_date': '2026-06-01', 'baseline': {'finance_input': request},
    })
    assert registration.status == 201, registration.text()
    project_id = registration.json()['id']
    url = ORIGIN + BASE + '/' + project_id
    page.goto(f'{ORIGIN}/#/manage/{project_id}')
    expect(page.get_by_text('관리 시작 2026-06-01', exact=True)).to_be_visible()
    expect(page.get_by_text('기준계획 v1 · 등록일', exact=False)).to_be_visible()
    page.get_by_role('tab', name='경제성·자금', exact=False).click()
    calculate = page.get_by_role('button', name='최신 전망 재계산', exact=True)
    with page.expect_response(lambda response: response.url == url + '/calculations' and response.request.method == 'POST') as pending:
        calculate.click()
    response = pending.value
    assert response.status == 200
    calculation = response.json()
    assert calculation['result']['status'] == 'calculated'
    assert calculation['binding']['forecast_version'] == 1
    expect(page.locator('.pm-stale')).to_have_count(0)
    periods = calculation['result']['periods']
    maximum = max(period['closing_debt'] for period in periods)
    peak_months = ' · '.join(period['month'] for period in periods if period['closing_debt'] == maximum)
    expect(page.get_by_role('row').filter(has_text='최대 차입월').get_by_role('cell').last).to_have_text(peak_months)
    capture(page, output, '14-supported-calculation')
    risk = page.request.post(url + '/risks', headers=headers, data={
        'expected_version': 1, 'cause': '특정 재무 계산 참조', 'impact': '금융 근거 확인', 'status': 'open',
        'milestone_id': None, 'change_id': None, 'finance_ref': calculation['id'],
        'owner': None, 'due_date': None, 'mitigation_action': None, 'action_status': 'pending',
        'resolution_evidence': None, 'reason': '과거 계산 참조 검증',
    })
    assert risk.status == 200, risk.text()
    page.reload()
    page.get_by_role('tab', name='위험·조치', exact=False).click()
    link = page.get_by_role('button', name='최신 경제성 보기')
    link.click()
    evidence = page.get_by_role('region', name='위험에 연결된 재무 계산')
    expect(evidence.get_by_text(calculation['id'], exact=True)).to_be_visible()
    expect(evidence.get_by_text('예상 사업손익', exact=False)).to_be_visible()
    expect(page.locator('.pm-stale')).to_be_visible()
    capture(page, output, '15-referenced-historical-calculation')
    page.get_by_role('button', name='위험 상세로 돌아가기').click()
    expect(link).to_be_focused()


def verify_schedule_dependency(page, output, url, editor, created):
    edit = page.get_by_role('button', name='선택 일정 수정', exact=True)
    parent_row = page.locator('.pm-gantt-row').filter(has_text='MF2 새 일정')
    page.get_by_role('button', name='일정 등록', exact=True).click()
    editor.get_by_label('일정명').fill('연결 후속 일정')
    editor.get_by_label('분류').fill('review')
    editor.get_by_label('선행조건').select_option(created['id'])
    editor.get_by_label('변경 사유').fill('선행 영향과 순환 검증용')
    child = save(page, editor, '/milestones')['milestone']
    expect(page.locator('.pm-gantt-row').filter(has_text='연결 후속 일정').locator('.pm-bar-unconfirmed')).to_be_visible()
    parent_row.click()
    edit.click()
    editor.get_by_label('예상일').fill('2027-02-12')
    editor.get_by_label('근거 참조').fill('MF2 일정 변경 근거')
    editor.get_by_label('변경 사유').fill('선행 일정 변경')
    result = save(page, editor, '/milestones/' + created['id'])
    assert result['review_required'] and any(item['id'] == child['id'] for item in result['impacts'])
    notice = page.get_by_role('complementary', name='변경 기록과 근거')
    expect(notice.get_by_role('status').filter(has_text='연결된 일정과 위험 검토 필요')).to_be_visible()
    expect(parent_row).to_have_attribute('aria-pressed', 'true')
    evidence = page.get_by_role('button', name='근거 보기', exact=True)
    evidence.click()
    expect(notice.get_by_role('region', name='근거', exact=True).get_by_text('MF2 일정 변경 근거', exact=True)).to_be_visible()
    page.keyboard.press('Escape')
    expect(evidence).to_be_focused()
    expect(parent_row).to_have_attribute('aria-pressed', 'true')
    before = page.request.get(url).json()
    edit.click()
    editor.get_by_label('선행조건').select_option(child['id'])
    editor.get_by_label('변경 사유').fill('순환 연결 반례')
    save(page, editor, '/milestones/' + created['id'], 400)
    expect(notice.get_by_role('status').filter(has_text='순환 선행조건')).to_be_visible()
    assert page.request.get(url).json() == before
    capture(page, output, '06-cycle-rejected')
    expect(editor.get_by_role('button', name='취소', exact=True)).to_be_enabled()
    editor.get_by_role('button', name='취소', exact=True).click()


def workflow(page, output):
    first = register(page, 'MF2 검증 사업 A')
    second = register(page, 'MF2 검증 사업 B')
    page.goto(f'{ORIGIN}/#/manage/{first}')
    expect(page.get_by_role('heading', name='MF2 검증 사업 A', exact=True)).to_be_visible()
    url = f'{ORIGIN}{BASE}/{first}'
    editor = page.locator('.pm-editor')
    milestones = page.request.get(url).json()['milestones']
    page.get_by_role('button', name='일정 등록', exact=True).click()
    editor.get_by_label('일정명').fill('취소될 일정')
    editor.get_by_role('button', name='취소', exact=True).click()
    expect(editor).to_have_count(0)
    assert page.request.get(url).json()['milestones'] == milestones
    page.get_by_role('button', name='일정 등록', exact=True).click()
    editor.get_by_label('일정명').fill('MF2 새 일정')
    editor.get_by_label('분류').fill('review')
    editor.get_by_label('예상일').fill('2027-02-10')
    editor.get_by_label('변경 사유').fill('브라우저 일정 등록 검증')
    created = save(page, editor, '/milestones')['milestone']
    assert created['baseline_date'] is None
    row = page.locator('.pm-gantt-row').filter(has_text='MF2 새 일정')
    row.click()
    page.get_by_role('button', name='선택 일정 수정', exact=True).click()
    editor.get_by_label('실제일').fill('2027-02-11')
    editor.get_by_label('변경 사유').fill('실제 일정 반영')
    save(page, editor, '/milestones/' + created['id'])
    expect(page.get_by_text('2027-02-11', exact=True).first).to_be_visible()
    capture(page, output, '01-schedule')
    verify_schedule_dependency(page, output, url, editor, created)

    for event, day in [('bridge_maturity', '2027-02-15'), ('first_pf_expected_draw', '2027-03-15')]:
        page.get_by_role('button', name='PF 일정 수정', exact=True).click()
        editor.get_by_label('변경 항목').select_option(event)
        editor.get_by_label('변경일').fill(day)
        editor.get_by_label('변경 사유').fill('PF 변경 검토')
        pf = save(page, editor, '/pf-schedule')
    assert pf['status'] == 'review_required' and pf['risk_id']
    expect(page.locator('.pm-gantt .pm-bar-milestone')).to_be_visible()
    capture(page, output, '11-gantt-maturity-and-unconfirmed')
    page.get_by_role('button', name='관련 위험 열기').click()
    page.get_by_role('button', name='위험 조치 수정').click()
    editor.get_by_label('위험 상태').select_option('closed')
    editor.get_by_label('변경 사유').fill('종료 근거 누락 반례')
    editor.get_by_role('button', name='저장', exact=True).click()
    rail = page.get_by_role('complementary', name='변경 기록과 근거')
    expect(rail.get_by_role('status').filter(has_text='종료 근거가 필요합니다')).to_be_visible()
    assert page.request.get(url + '/risks/' + pf['risk_id']).json()['status'] != 'closed'
    expect(editor.get_by_role('button', name='저장', exact=True)).to_be_enabled()
    editor.get_by_label('위험 상태').select_option('open')
    editor.get_by_label('대응 조치').fill('본PF 인출 일정 확인')
    editor.get_by_label('변경 사유').fill('리스크 대응 검증')
    risk = save(page, editor, '/risks/' + pf['risk_id'])
    assert risk['mitigation_action'] == '본PF 인출 일정 확인'
    expect(editor).to_have_count(0)
    expect(page.get_by_role('button', name='위험 조치 수정')).to_be_enabled()
    capture(page, output, '02-risk')

    page.get_by_role('tab', name='경제성·자금', exact=False).click()
    for account, status in [('confirmed_zero', 'confirmed'), ('missing_amount', 'missing'), ('unsupported_amount', 'unsupported')]:
        page.get_by_role('button', name='월별 실적 입력').click()
        editor.get_by_label('실적 월').fill('2027-02')
        editor.get_by_label('계정 코드').fill(account)
        editor.get_by_label('실적 상태').select_option(status)
        if status == 'confirmed':
            editor.get_by_label('확인 금액 (원)').fill('0')
        editor.get_by_label('변경 사유').fill('실적 0과 결측 구분')
        actual = save(page, editor, '/actuals')
    assert actual['values']['confirmed_zero']['value'] == 0
    assert actual['values']['missing_amount']['value'] is None
    assert actual['values']['unsupported_amount'] == {'status': 'unsupported', 'value': None}
    assert page.request.get(url).json()['actuals']['2027-02']['values'] == actual['values']
    table = page.get_by_role('table', name='월·계정별 재무 비교 (원)')
    expect(table.get_by_role('row').filter(has_text='confirmed_zero').get_by_role('cell', name='0', exact=True)).to_be_visible()
    expect(table.get_by_role('row').filter(has_text='missing_amount')).to_contain_text('미입력')
    expect(table.get_by_role('row').filter(has_text='unsupported_amount')).to_contain_text('미지원')
    expect(page.get_by_text('재계산 필요', exact=True).first).to_be_visible()
    capture(page, output, '03-finance-zero-missing-stale')

    baseline = page.request.get(url + '/baselines/1').json()
    page.get_by_role('button', name='기준계획 개정', exact=True).click()
    expect(editor.get_by_text('변경 권한 정책 미확인', exact=False)).to_be_visible()
    editor.get_by_label('변경할 판본 필드').fill('{"mf2_validation":"revised"}')
    editor.get_by_label('변경 사유').fill('기준판본 불변성 확인')
    revised = save(page, editor, '/baselines')
    assert revised['baseline_version'] == 2
    assert page.request.get(url + '/baselines/1').json() == baseline
    page.get_by_role('button', name='전망 수정', exact=True).click()
    editor.get_by_label('변경할 판본 필드').fill('{"mf2_validation":"forecast"}')
    editor.get_by_label('변경 사유').fill('전망 저장과 판본 충돌 확인')
    prior = page.request.get(url).json()
    response = page.request.post(url + '/forecast', data={
        'expected_version': prior['forecast_version'], 'snapshot': prior['forecast'], 'reason': '동시 전망 수정',
    }, headers={'Origin': ORIGIN})
    assert response.status == 200, response.text()
    save(page, editor, '/forecast', 409)
    expect(page.get_by_text('다른 변경으로 전망 판본이 바뀌었습니다', exact=False)).to_be_visible()
    capture(page, output, '04-forecast-conflict')
    editor.get_by_role('checkbox', name='최신 판본', exact=False).check()
    editor.get_by_role('checkbox', name='저장 후 재계산').check()
    forecast = save(page, editor, '/forecast')
    assert forecast['forecast']['mf2_validation'] == 'forecast'
    expect(editor).to_have_count(0)
    expect(page.get_by_role('table', name='관리 금융 지표 (원)')).to_be_visible()
    current = page.request.get(url).json()
    current_calcs = [item for item in current['calculations'].values() if item['status'] == 'current']
    if current_calcs:
        result = page.request.get(url + '/calculations/' + current_calcs[-1]['id']).json()
        assert result['binding']['forecast_version'] == forecast['forecast_version']
        if result['result']['status'] == 'calculated':
            expect(page.locator('.pm-stale')).to_have_count(0)
        else:
            assert result['result']['status'] == 'blocked_missing_inputs'
            expect(page.locator('.pm-stale')).to_be_visible()
    else:
        finance_notice = page.get_by_role('complementary', name='변경 기록과 근거').get_by_role('status')
        expect(finance_notice.filter(has_text='금융 입력이 없어 미산정')).to_be_visible()
        expect(page.get_by_role('button', name='최신 전망 재계산', exact=True)).to_be_disabled()
        expect(page.locator('.pm-stale')).to_be_visible()

    judgment = page.get_by_role('button', name='등록 당시 근거 보기')
    judgment.click()
    expect(page.get_by_text('MF2 검증 사업 A 검증 메모', exact=True)).to_be_visible()
    page.keyboard.press('Escape')
    expect(judgment).to_be_focused()
    expect(table).to_be_visible()
    linked_project = page.request.get(url).json()
    fixture = page.request.post(url + '/risks', headers={'Origin': ORIGIN}, data={
        'expected_version': linked_project['forecast_version'],
        'cause': '일정과 자금 연결 검증 위험', 'impact': '연결 일정과 자금 검토', 'status': 'open',
        'milestone_id': created['id'], 'change_id': None, 'finance_ref': None,
        'owner': None, 'due_date': None, 'mitigation_action': None, 'action_status': 'pending',
        'resolution_evidence': None, 'reason': '위험 상세 복귀 검증',
    })
    assert fixture.status == 200, fixture.text()
    page.reload()
    page.get_by_role('tab', name='위험·조치', exact=False).click()
    risk_row = page.locator('.pm-risk-list button').filter(has_text='일정과 자금 연결 검증 위험')
    risk_row.click()
    origin = page.get_by_role('button', name='원인 일정 열기')
    origin.click()
    expect(page.locator('.pm-gantt-row').filter(has_text='MF2 새 일정')).to_have_attribute('aria-pressed', 'true')
    back = page.get_by_role('button', name='위험 상세로 돌아가기')
    back.click()
    expect(origin).to_be_focused()
    expect(risk_row).to_have_attribute('aria-pressed', 'true')
    finance_link = page.get_by_role('button', name='최신 경제성 보기')
    finance_link.click()
    expect(page.get_by_role('button', name='2027-02', exact=True)).to_have_attribute('aria-pressed', 'true')
    back.click()
    expect(finance_link).to_be_focused()
    history = page.get_by_role('button', name='위험 변경 이력 열기')
    history.click()
    expect(page.get_by_role('region', name='근거', exact=True).get_by_text('위험 상세 복귀 검증', exact=True)).to_be_visible()
    page.keyboard.press('Escape')
    expect(history).to_be_focused()
    expect(risk_row).to_have_attribute('aria-pressed', 'true')
    capture(page, output, '13-risk-detail-return')
    page.get_by_role('tab', name='경제성·자금', exact=False).click()
    for label in ('기준계획', '확인 실적', '최신 전망'):
        page.get_by_text(f'{label} 월·계정별 원장', exact=True).click()
        expect(page.get_by_role('table', name=f'{label} 월·계정별 금액 (원)')).to_be_visible()

    page.get_by_role('tab', name='일정·선행조건', exact=False).click()
    page.locator('.pm-gantt-row').filter(has_text='MF2 새 일정').click()
    page.get_by_role('button', name='2027-02 자금 행 열기').click()
    expect(page.get_by_role('button', name='2027-02', exact=True)).to_have_attribute('aria-pressed', 'true')

    pending_write = []
    forecast_url = url + '/forecast'
    saved_before_outage = page.request.get(url).json()['forecast']
    def hold_write(route):
        if route.request.method == 'POST':
            pending_write.append(route)
        else:
            route.continue_()

    page.route(forecast_url, hold_write)
    page.get_by_role('button', name='전망 수정', exact=True).click()
    editor.get_by_label('변경할 판본 필드').fill('{"mf2_validation":"interrupted"}')
    editor.get_by_label('변경 사유').fill('저장 연결 장애 검증')
    with page.expect_request(lambda request: request.url == forecast_url and request.method == 'POST'):
        editor.get_by_role('button', name='저장', exact=True).click()
    expect(editor.get_by_role('button', name='저장', exact=True)).to_be_disabled()
    pending_write.pop().fulfill(status=503, json={'error': 'management_storage_unconfigured'})
    rail = page.get_by_role('complementary', name='변경 기록과 근거')
    expect(rail.get_by_role('status').filter(has_text='503')).to_be_visible()
    expect(editor.get_by_label('변경 사유')).to_have_value('저장 연결 장애 검증')
    assert page.request.get(url).json()['forecast'] == saved_before_outage
    expect(editor.get_by_role('button', name='취소', exact=True)).to_be_enabled()
    editor.get_by_role('button', name='취소', exact=True).click()
    capture(page, output, '08-save-unavailable')

    page.get_by_role('button', name='전망 수정', exact=True).click()
    editor.get_by_label('변경할 판본 필드').fill('{"mf2_validation":"late"}')
    editor.get_by_label('변경 사유').fill('이전 사업의 늦은 쓰기 응답')
    with page.expect_request(lambda request: request.url == forecast_url and request.method == 'POST'):
        editor.get_by_role('button', name='저장', exact=True).click()
    expect(editor.get_by_role('button', name='저장', exact=True)).to_be_disabled()
    page.evaluate('(id) => { location.hash = "#/manage/" + id; }', second)
    expect(page.get_by_role('button', name='일정 등록', exact=True)).to_be_enabled()
    late = pending_write.pop()
    late.fulfill(response=late.fetch())
    assert page.request.get(url).json()['forecast']['mf2_validation'] == 'late'
    expect(editor).to_have_count(0)
    expect(rail.get_by_text('저장 완료', exact=False)).to_have_count(0)
    page.unroute(forecast_url, hold_write)
    page.goto(f'{ORIGIN}/#/manage/{second}')
    expect(page.get_by_role('button', name='일정 등록', exact=True)).to_be_enabled()
    assert created['id'] not in page.request.get(f'{ORIGIN}{BASE}/{second}').json()['milestones']
    expect(page.get_by_text('MF2 새 일정', exact=True)).to_have_count(0)
    expect(page.get_by_role('heading', name='MF2 검증 사업 B', exact=True)).to_be_visible()
    page.evaluate('(id) => { location.hash = "#/manage/" + id; }', first)
    expect(page.get_by_role('tab', name='경제성·자금', exact=False)).to_have_attribute('aria-selected', 'true')
    expect(page.get_by_role('button', name='2027-02', exact=True)).to_have_attribute('aria-pressed', 'true')
    page.get_by_role('tab', name='일정·선행조건', exact=False).click()
    expect(page.locator('.pm-gantt-row').filter(has_text='MF2 새 일정')).to_have_attribute('aria-pressed', 'true')
    capture(page, output, '12-project-selection-restored')
    missing_id = 'f' * 32
    assert page.request.get(f'{ORIGIN}{BASE}/{missing_id}').status == 404
    page.goto(f'{ORIGIN}/#/manage/{missing_id}')
    history_rail = page.get_by_role('complementary', name='변경 기록과 근거')
    expect(history_rail.get_by_role('status')).to_contain_text('404')
    capture(page, output, '07-project-not-found')
    page.goto(f'{ORIGIN}/#/manage/{second}')


def main():
    output = Path('tmp/mf2-browser')
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='chrome')
        with browser.new_context(viewport={'width': 1440, 'height': 1100}) as context:
            page = context.new_page()
            with server(True):
                workflow(page, output)
                verify_supported_calculation(page, output)
                MF1_OUTPUT.mkdir(parents=True, exist_ok=True)
                atlas_round_trip(page)
            with server(False):
                response = page.request.get(ORIGIN + BASE)
                assert response.status == 503, response.text()
                page.reload()
                history_rail = page.get_by_role('complementary', name='변경 기록과 근거')
                expect(history_rail.get_by_role('status')).to_have_text('사업관리 저장소 미설정')
                expect(history_rail.get_by_role('status')).to_be_visible()
                capture(page, output, '05-storage-unconfigured')
        browser.close()
    print('MF2 HTTP + Chrome at 1440 CSS px passed')


if __name__ == '__main__':
    main()
