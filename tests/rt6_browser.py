"""Chrome acceptance against the built Review UI and real offline X1 provider."""
import argparse
from contextlib import contextmanager
import csv
import os
from pathlib import Path
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

@contextmanager
def review_server():
    # mock·stale 원천 사례와 합성 x1 사례는 시험용 잠금을 명시해야 열린다(#247).
    env = dict(os.environ, URF_ENABLE_SOURCE_FIXTURES='1')
    with subprocess.Popen([sys.executable, '-m', 'services.review_ui.server'],
                          stdout=subprocess.PIPE, text=True, encoding='utf-8', env=env) as server:
        try:
            assert server.stdout.readline().startswith('Review UI: ')
            yield
        finally:
            server.terminate()
            server.wait(timeout=10)


COMMANDS = '**/api/x1/sessions/*/commands'
FINANCE_COLUMNS = ('month', 'receipts', 'payments', 'debt_draw', 'principal_repayment',
                   'interest_paid', 'closing_cash', 'closing_debt', 'cash_deficit')
FINANCE_TABLE = 'table:has(caption:text-is("대안 월별 수지 (원)"))'
COMPARE = '**/api/x1/compare'
ROOT = Path(__file__).resolve().parents[1]


def golden_rows():
    with (ROOT / 'urban-renewal-data/fixtures/dev1/reference_monthly.csv').open(encoding='utf-8') as file:
        return [[row[key] for key in FINANCE_COLUMNS[:-1]] + [str(max(0, -int(row['closing_cash'])))]
                for row in csv.DictReader(file)]


def rows(table):
    return [[cell.replace(',', '') for cell in row.locator('th, td').all_text_contents()]
            for row in table.locator('tbody tr').all()]


def production_smoke(page, origin):
    response = page.goto(origin)
    assert response.ok and response.url == origin + '/'
    assert "script-src 'self'" in response.headers['content-security-policy']
    for asset in page.locator('script[src], link[rel=stylesheet]').all():
        url = asset.evaluate('(element) => element.src || element.href')
        assert url.startswith(origin + '/assets/')
        assert page.request.get(url).ok
    for route in ('legacy/', 'candidate/', 'app.js', 'state.js', 'style.css'):
        assert page.request.get(origin + '/' + route).status == 404
    expect(page.get_by_role('heading', name='정비사업 검토')).to_be_visible()
    print('PASS built React default, same-origin assets and absent retired routes', flush=True)


def react_workflow(page, origin, evidence):
    page.goto(origin)
    status = page.locator('#message')
    finance = page.locator(FINANCE_TABLE)
    pair = page.get_by_role('table', name='A/B 비교 (원)')
    calculate = page.get_by_role('button', name='명시적 가정 연결 · 재계산', exact=True).or_(
        page.get_by_role('button', name='다시 계산', exact=True))
    compare = page.get_by_role('button', name='현재 대안으로 A/B 비교')
    refresh = page.get_by_role('button', name='현재 세션 다시 조회')
    edit = page.get_by_role('button', name='조건 적용 · 이전 결과 숨기기')
    undo = page.get_by_role('button', name='입력 Undo')
    restore = page.get_by_role('button', name='이어서 검토하기')
    select = page.get_by_role('button', name='선택 / 새 검토')
    mode = page.get_by_label('원천 조회 모드')
    inspect = page.get_by_role('button', name='자료 조회 / 다시 조회')
    mock_url = '**/api/review/source?case=mock'
    delayed = []
    page.route(mock_url, lambda route: delayed.append(route), times=1)
    with page.expect_request(mock_url):
        inspect.click()
    mode.select_option('empty')
    inspect.click()
    expect(page.get_by_text('조회 결과가 없습니다. 금액과 면적은 별도로 확인해야 합니다.', exact=True)).to_be_visible()
    assert len(delayed) == 1
    delayed[0].fulfill(response=delayed[0].fetch())
    expect(page.get_by_text('조회 결과가 없습니다. 금액과 면적은 별도로 확인해야 합니다.', exact=True)).to_be_visible()
    expect(page.get_by_role('button', name='이 사업지로 계획·수지 검토 시작')).to_have_count(0)

    def contradictory_source(route):
        response = route.fetch()
        payload = response.json()
        payload['view']['can_select'] = True
        route.fulfill(response=response, json=payload)

    page.route('**/api/review/source?case=stale', contradictory_source, times=1)
    mode.select_option('stale')
    inspect.click()
    expect(page.get_by_text('자료 응답을 확인할 수 없습니다.', exact=False)).to_be_visible()
    expect(page.get_by_role('button', name='이 사업지로 계획·수지 검토 시작')).to_have_count(0)
    mode.select_option('timeout')
    inspect.click()
    expect(page.get_by_text('자료 조회 시간이 초과되었습니다.', exact=False)).to_be_visible()
    page.get_by_role('button', name='기록자료를 명시적으로 열기').click()
    expect(page.get_by_text('원 조회 timeout 유지', exact=False)).to_be_visible()
    # FM2: a recorded candidate stays list-selectable while its Site location is unknown.
    inspector = page.get_by_role('complementary', name='선택한 사업지 상세')
    expect(inspector).to_be_visible()
    expect(inspector.get_by_text('위치 미확인', exact=False)).to_be_visible()
    expect(page.get_by_text('지도에 표시할 위치가 없습니다.', exact=False)).to_be_visible()
    use_source = page.get_by_role('button', name='이 사업지로 계획·수지 검토 시작')
    expect(use_source).to_be_disabled()
    page.get_by_role('checkbox', name='이 자료는 사업지와 근거 확인에 사용하며', exact=False).check()
    with page.expect_response('**/api/review/sessions') as selected:
        use_source.click()
    original = selected.value.json()
    expect(status).to_contain_text('Plan·Finance 연결 완료')
    expect(page.locator('.claim-overview dt')).to_have_count(14)
    expect(page.get_by_text('자동 법적 판정 꺼짐 · 법적 상한 미확인', exact=True)).to_have_count(1)
    page.get_by_text('선택 사업지 관측값·출처', exact=True).click()
    expect(page.get_by_text('geometry: Unknown', exact=False).last).to_be_visible()
    claim = original['view']['claim_boundary']
    assert len(claim['axes']) == 7 and claim['legal_threshold'] is None
    assert claim['legal_rule_active'] is False
    assert original['source_selection']['original_state'] == 'timeout'

    # Select the named synthetic reference for its independently pinned ledger.
    page.get_by_label('계약 Fixture').select_option('synthetic')
    select.click()
    expect(status).to_contain_text('후보 선택 완료')
    expect(compare).to_be_disabled()
    calculate.click()
    expect(finance).to_be_visible()
    assert rows(finance) == golden_rows()
    expect(page.get_by_text('scenario_only · 명시 가정 계산', exact=False)).to_be_visible()
    print('PASS Candidate/Screening and Finance: provenance, empty/failure, Rule OFF, exact monthly golden rows', flush=True)

    price = page.locator('input[name=price]')
    rate = page.locator('input[name=rate]')
    old_price, old_rate = price.input_value(), rate.input_value()
    invalid_edit_requests = []

    def record_invalid_edit(request):
        if request.method == 'POST' and request.url.endswith('/commands'):
            invalid_edit_requests.append(request.url)

    page.on('request', record_invalid_edit)
    price.fill('-1')
    assert price.evaluate('(input) => input.validity.rangeUnderflow')
    expect(finance).to_have_count(0)
    edit.click()
    expect(price).to_have_value('-1')
    expect(finance).to_have_count(0)
    price.fill(old_price)
    expect(finance).to_be_visible()
    page.remove_listener('request', record_invalid_edit)
    assert not invalid_edit_requests, invalid_edit_requests
    price.fill('9')
    rate.fill('0')

    def interrupt(route):
        assert route.request.post_data_json['operation'] == 'edit'
        assert route.fetch().ok  # X1 committed, but the browser did not receive the reply.
        route.abort()

    page.route(COMMANDS, interrupt, times=1)
    edit.click()
    expect(status).to_contain_text('작업 실패')
    expect(edit).to_be_disabled()
    expect(calculate).to_have_count(0)
    expect(finance).to_have_count(0)
    expect(page.locator('p:visible').filter(has_text='현재 서버 상태를 확인한 뒤 현재 입력으로 다시 계산하세요.').first).to_be_visible()
    expect(page.get_by_text('Compare only compatible current runs', exact=False)).to_have_count(0)
    refresh.click()
    expect(status).to_contain_text('현재 서버 상태 조회 완료')
    expect(price).to_have_value('9')
    expect(rate).to_have_value('0')
    expect(finance).to_have_count(0)
    calculate.click()
    expect(finance).to_be_visible()
    expect(compare).to_be_enabled()
    with page.expect_response(COMPARE) as compared:
        compare.click()
    response = compared.value.json()
    assert response['comparison']['state'] == 'comparable'
    a = page.request.get(origin + '/api/x1/sessions/' + response['baseline']['session_id']).json()
    b = page.request.get(origin + '/api/x1/sessions/' + response['alternative']['session_id']).json()
    assert a['view']['snapshot_id'] == b['view']['snapshot_id']
    assert a['view']['request']['plan']['site_id'] == b['view']['request']['plan']['site_id']
    delta = b['view']['result']['closing_cash'] - a['view']['result']['closing_cash']
    expect(pair.get_by_role('row', name='최종 현금', exact=False).locator('td').last).to_have_text(f'{delta:,}')
    page.screenshot(path=evidence / 'react-current-comparison.png', full_page=True)

    def wrong_comparison(route):
        response = route.fetch()
        reply = response.json()
        reply['comparison']['identities'][0]['binding']['plan_id'] = 'foreign-plan'
        route.fulfill(response=response, json=reply)

    page.route(COMPARE, wrong_comparison, times=1)
    compare.click()
    expect(status).to_contain_text('작업 실패')
    expect(pair).to_have_count(0)
    expect(page.get_by_role('table', name='판단에 사용한 A/B 수지 (원)')).to_have_count(0)
    expect(finance).to_be_visible()
    undo.click()
    expect(price).to_have_value(old_price)
    expect(rate).to_have_value(old_rate)
    expect(finance).to_have_count(0)
    print('PASS Composition/Undo, interrupted commit/refresh, React Finance → A/B and invalid delta suppression', flush=True)

    for field, reason in [
        ('rental', '환급성 금액 미지원'), ('construction', '금융비 포함 비용 구조 미지원'),
        ('tax', 'missing_financial_inputs'),
    ]:
        def unsafe_input(route):
            data = route.request.post_data_json
            assert data['operation'] == 'edit'
            request = data['request']
            if field == 'rental':
                for key in ('economic_total', 'cash_total'):
                    request['budget']['revenues']['rental'][key]['value'] = 1
                request['semantic_scope']['revenue_kinds']['rental'] = 'refundable'
            elif field == 'construction':
                request['semantic_scope']['cost_finance']['construction']['includes_finance'] = True
            else:
                request['budget']['costs']['tax']['economic_total'].update(value=None, status='unknown')
            route.fulfill(response=route.fetch(post_data=data))

        page.route(COMMANDS, unsafe_input, times=1)
        edit.click()
        expect(status).to_contain_text('조건 적용 완료')
        calculate.click()
        expect(page.get_by_text('not_calculable · ' + reason, exact=False)).to_have_count(2)
        expect(finance).to_have_count(0)
        expect(compare).to_be_disabled()
        undo.click()
        expect(status).to_contain_text('직전 대안 입력 복원')

    page.get_by_label('계약 Fixture').select_option('missing_area')
    select.click()
    expect(status).to_contain_text('후보 선택 완료')
    calculate.click()
    expect(finance).to_be_visible()
    expect(page.locator('.claim-warning').first).to_contain_text('법적 적용 여부 미확인 · 전문가 검토 필요')
    expect(page.get_by_text('scenario_only · 명시 가정 계산', exact=False)).to_be_visible()

    # Abort before the write reaches X1. A refresh of the unchanged session must not revive numbers.
    page.route(COMMANDS, lambda route: route.abort(), times=1)
    edit.click()
    expect(status).to_contain_text('작업 실패')
    expect(finance).to_have_count(0)
    refresh.click()
    expect(status).to_contain_text('현재 서버 상태 조회 완료')
    expect(finance).to_have_count(0)
    expect(compare).to_be_disabled()

    # Recreate a real recorded fallback selection and persist user changes on that same source.
    use_source.click()
    expect(status).to_contain_text('Plan·Finance 연결 완료')
    rate.fill('0')
    edit.click()
    expect(status).to_contain_text('조건 적용 완료')
    note = page.get_by_label('검토 메모')
    decision = page.get_by_label('수동 판단')
    decision.select_option('hold')
    note.fill('verified offline note')
    note.blur()
    page.get_by_role('button', name='직전 판단·메모 되돌리기').click()
    expect(note).to_have_value('')
    note.fill('persisted fallback note')
    calculate.click()
    expect(finance).to_be_visible()
    page.reload()
    expect(note).to_have_value('persisted fallback note')
    expect(decision).to_have_value('hold')
    expect(finance).to_have_count(0)
    draft = page.evaluate("JSON.parse(sessionStorage.getItem('urban-review-react-context'))")
    page.evaluate("""draft => sessionStorage.setItem('urban-review-react-context',
        JSON.stringify({ ...draft, sourceSnapshot: 'f'.repeat(64) }))""", draft)
    page.reload()
    restore.click()
    expect(status).to_have_text('원천 자료가 변경됐습니다. 현재 근거와 판본을 다시 확인하세요.')
    expect(finance).to_have_count(0)
    expect(note).to_have_value('persisted fallback note')
    page.evaluate("""draft => {
        sessionStorage.removeItem('urban-review-react-context');
        sessionStorage.setItem('urban-review-context', JSON.stringify(draft));
    }""", draft)
    page.reload()
    expect(note).to_have_value('persisted fallback note')
    with page.expect_response('**/api/review/sessions') as restored:
        restore.click()
    rebuilt = restored.value.json()
    assert rebuilt['session_id'] != original['session_id']
    assert rebuilt['source_selection'] == original['source_selection']
    expect(status).to_contain_text('입력·메모 복원 완료')
    expect(rate).to_have_value('0')
    expect(finance).to_have_count(0)
    expect(pair).to_have_count(0)
    for evidence_class in ('Observed', 'Assumed', 'Derived', 'Unknown'):
        expect(page.get_by_text(evidence_class + ' ·', exact=False).last).to_be_visible()
    calculate.click()
    expect(finance).to_be_visible()
    compare.click()
    expect(pair).to_be_visible()

    def wrong_refresh(route):
        response = route.fetch()
        payload = response.json()
        request = payload['view']['request']
        request['plan']['plan_id'] = request['scenario']['plan_id'] = 'foreign-plan'
        route.fulfill(response=response, json=payload)

    page.route('**/api/x1/sessions/' + rebuilt['session_id'], wrong_refresh, times=1)
    refresh.click()
    expect(status).to_contain_text('작업 실패')
    expect(edit).to_be_disabled()
    expect(finance).to_have_count(0)
    expect(note).to_have_value('persisted fallback note')
    refresh.click()
    expect(status).to_contain_text('현재 서버 상태 조회 완료')
    expect(finance).to_have_count(0)
    page.screenshot(path=evidence / 'react-restored-brief.png', full_page=True)
    print('PASS unsupported Finance, Brief/Undo, prior draft, exact source, corrupt snapshot and invalid refresh', flush=True)


def review_state_workflow(page, origin, evidence):
    page.goto(origin)
    assert page.evaluate('window.innerWidth') == 1440
    page.get_by_role('button', name='가정 경제성 바로 시작', exact=True).click()
    edit = page.get_by_role('button', name='조건 적용 · 이전 결과 숨기기')
    calculate = page.get_by_role('button', name='명시적 가정 연결 · 재계산', exact=True)
    calculate_again = page.get_by_role('button', name='다시 계산', exact=True)
    compare = page.get_by_role('button', name='현재 대안으로 A/B 비교')
    status = page.locator('#message')
    comparison = page.get_by_role('region', name='기준 A와 대안 B')
    pair = comparison.get_by_role('table', name='A/B 비교 (원)')
    ledger = page.locator(FINANCE_TABLE)
    footprint = page.locator('input[name=footprint]')
    rate = page.locator('input[name=rate]')
    note = page.get_by_label('검토 메모')
    historical = page.get_by_text('이전 조건에서 기록한 판단', exact=True)
    reconfirm = page.get_by_role('button', name='현재 조건으로 재확인', exact=True)
    finance_cost = pair.get_by_role('row').filter(has=page.get_by_role('rowheader', name='금융비용', exact=True)).locator('td')
    profit_delta = pair.get_by_role('row').filter(has=page.get_by_role('rowheader', name='범위 내 이익', exact=True)).locator('td').last
    brief = page.get_by_role('table', name='판단에 사용한 A/B 수지 (원)')
    brief_cash = brief.get_by_role('row', name='최종 현금', exact=False).locator('td')

    # Use a partial-accounting offline fixture so one row is unavailable while the
    # same calculation on both sides yields a valid zero in the other row.
    def partial_budget(route):
        data = route.request.post_data_json
        if data['operation'] == 'edit':
            data['request']['budget']['coverage'] = 'partial'
            route.fallback(post_data=data)
        else:
            route.fallback()

    page.route(COMMANDS, partial_budget)
    edit.click()
    expect(status).to_contain_text('조건 적용 완료')
    calculate.click()
    expect(ledger).to_be_visible()
    compare.click()
    expect(finance_cost.last).to_have_text('0')
    expect(brief_cash.last).to_have_text('0')
    expect(profit_delta).to_have_text('미산정 · 일부 비용 범위')
    page.unroute(COMMANDS, partial_budget)
    comparison.screenshot(path=evidence / 'ux-01-zero-and-unavailable.png')

    page.get_by_label('수동 판단').select_option('hold')
    note.fill('공사비 기준과 자금 부족 재검토')
    original_footprint = footprint.input_value()
    footprint.fill('-1')
    expect(footprint).to_have_attribute('aria-invalid', 'true')
    expect(footprint).to_have_accessible_description('건축면적을 0㎡보다 크게 입력하세요.')
    expect(ledger).to_have_count(0)
    expect(finance_cost.first).not_to_have_text('미산정')
    expect(finance_cost.nth(1)).to_have_text('미산정')
    footprint.locator('xpath=ancestor::form').screenshot(path=evidence / 'ux-02-negative-footprint.png')
    footprint.fill('0')
    expect(footprint).to_have_attribute('aria-invalid', 'true')
    expect(footprint).to_have_accessible_description('건축면적을 0㎡보다 크게 입력하세요.')
    assert footprint.evaluate('(input) => input.validity.rangeUnderflow')
    expect(ledger).to_have_count(0)
    footprint.fill(original_footprint)
    expect(footprint).not_to_have_attribute('aria-invalid', 'true')
    assert footprint.evaluate('(input) => input.validity.valid')
    expect(ledger).to_be_visible()

    original_a = finance_cost.first.inner_text()
    next_rate = str(int(rate.input_value()) + 1200)
    rate.fill(next_rate)
    expect(comparison.get_by_text('B안 금리가 바뀌었습니다.', exact=True)).to_have_count(1)
    expect(historical).to_be_visible()
    expect(reconfirm).to_have_count(0)
    expect(finance_cost.first).to_have_text(original_a)
    expect(finance_cost.nth(1)).to_have_text('미산정')
    expect(finance_cost.last).to_have_text('미산정')
    expect(brief_cash.first).not_to_have_text('미산정')
    expect(brief_cash.nth(1)).to_have_text('미산정')
    expect(brief_cash.last).to_have_text('미산정')
    expect(comparison.get_by_text('대안 B 건축연면적 가정', exact=False)).to_be_visible()
    expect(comparison.get_by_role('table', name='월별 차이 (원)')).to_have_count(0)
    footprint.fill('-1')
    expect(calculate_again).to_have_count(0)
    footprint.fill(original_footprint)
    comparison.screenshot(path=evidence / 'ux-03-rate-before-recalculation.png')
    with page.expect_response(COMPARE) as recalculated:
        calculate_again.click()
    actual = recalculated.value.json()['comparison']
    assert actual['state'] == 'comparable'
    assert actual['metrics']['finance_cost']['delta'] == 5
    expect(finance_cost.last).to_have_text('5')
    expect(comparison.get_by_text('B안 금리가 바뀌었습니다.', exact=True)).to_have_count(0)
    expect(historical).to_be_visible()
    expect(note).to_have_value('공사비 기준과 자금 부족 재검토')
    comparison.screenshot(path=evidence / 'ux-04-rate-after-recalculation.png')
    historical.locator('xpath=ancestor::fieldset').screenshot(path=evidence / 'ux-05-historical-judgment.png')
    reconfirm.click()
    expect(historical).to_have_count(0)
    current = page.get_by_text('현재 조건에서 확인한 판단', exact=True)
    expect(current).to_be_visible()
    expect(note).to_have_value('공사비 기준과 자금 부족 재검토')
    current.locator('xpath=ancestor::fieldset').screenshot(path=evidence / 'ux-06-reconfirmed-judgment.png')

    # The product exposes no control for changing the quantity definition. Exercise
    # the exact server contract by editing the offline request before it reaches X1.
    def other_basis(route):
        data = route.request.post_data_json
        assert data['operation'] == 'edit'
        plan = data['request']['plan']
        plan.update(construction_basis='explicit', construction_basis_area_m2='28000')
        route.fulfill(response=route.fetch(post_data=data))

    page.route(COMMANDS, other_basis, times=1)
    with page.expect_response(lambda response: response.url.endswith('/commands')
                              and response.request.method == 'POST') as edit_reply:
        edit.click()
    assert edit_reply.value.ok, edit_reply.value.status
    saved_plan = edit_reply.value.json()['view']['request']['plan']
    assert saved_plan['construction_basis'] == 'explicit', saved_plan['construction_basis']
    assert saved_plan['construction_basis_area_m2'] == '28000', saved_plan['construction_basis_area_m2']
    expect(status).to_contain_text('조건 적용 완료')
    with page.expect_response(COMPARE) as blocked:
        calculate.click()
    blocked_reply = blocked.value.json()
    actual = blocked_reply['comparison']
    if actual['reason'] != 'incompatible_definition_unit_or_horizon':
        observed = {'state': actual['state'], 'reason': actual['reason'], 'runs': {}}
        for side in ('baseline', 'alternative'):
            session_id = blocked_reply[side]['session_id']
            view = page.request.get(f'{origin}/api/x1/sessions/{session_id}').json()['view']
            plan = view['request']['plan']
            observed['runs'][side] = {
                'calculation_state': view['calculation_state'],
                'result_status': (view.get('result') or {}).get('status'),
                'construction_basis': plan.get('construction_basis'),
                'construction_basis_area_m2': plan.get('construction_basis_area_m2'),
            }
        assert actual['reason'] == 'incompatible_definition_unit_or_horizon', observed
    assert actual['metrics'] is None
    cost = pair.get_by_role('row').filter(has=page.get_by_role('rowheader', name='금융 전 비용', exact=True))
    expect(cost.locator('td').last).to_have_text('공사비 기준면적이 다릅니다.')
    expect(comparison.get_by_role('table', name='월별 차이 (원)')).to_have_count(0)
    comparison.get_by_text('비교 기준 보기', exact=True).click()
    definitions = comparison.get_by_role('row', name='면적 정의', exact=False)
    expect(definitions).to_contain_text('건축연면적')
    expect(definitions).to_contain_text('별도 입력한 공사비 기준면적')
    expect(comparison.get_by_role('row', name='적용 면적 (㎡)', exact=False)).to_contain_text('28000')
    expect(comparison.get_by_role('row', name='근거 상태', exact=False)).to_contain_text('가정')
    comparison.screenshot(path=evidence / 'ux-07-incompatible-area-basis.png')
    print('PASS 1440px React comparison, local footprint validation, recalculation, basis disclosure and judgment lifecycle', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    with review_server(), sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='chrome')
        print(f'Chrome {browser.version}', flush=True)
        with browser.new_context() as context:
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            origin = 'http://127.0.0.1:8767'
            production_smoke(page, origin)
            react_workflow(page, origin, args.evidence)
            assert not errors, errors
        from tests.dev6_browser import pipeline_workflow
        from tests.dev7_browser import assumed_finance_workflow
        from tests.dev67_browser import integrated_workflow
        # DEV6 injects storage denial. Isolate its init script from later replays.
        for workflow in (review_state_workflow, pipeline_workflow, assumed_finance_workflow, integrated_workflow):
            with browser.new_context(viewport={"width": 1440, "height": 1000}) as context:
                page = context.new_page()
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                workflow(page, origin, args.evidence)
                assert not errors, errors
        browser.close()


if __name__ == '__main__':
    main()
