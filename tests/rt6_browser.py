"""Chrome acceptance against the built Review UI and real offline X1 provider."""
import argparse
from contextlib import contextmanager
import csv
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

from tests.rt5_browser import review_server


@contextmanager
def preview():
    with subprocess.Popen(['node', 'node_modules/vite/bin/vite.js', 'preview'], cwd='frontend') as server:
        try:
            for _ in range(50):
                try:
                    with urlopen('http://127.0.0.1:5174/', timeout=1):
                        break
                except OSError:
                    if server.poll() is not None:
                        raise
                    time.sleep(0.2)
            else:
                raise RuntimeError('Vite preview did not start')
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
        return [[row[key] if key in row else '0' for key in FINANCE_COLUMNS] for row in csv.DictReader(file)]


def rows(table):
    return [[cell.replace(',', '') for cell in row.locator('th, td').all_text_contents()]
            for row in table.locator('tbody tr').all()]


def legacy_reference(page, origin):
    page.goto(origin)
    page.locator('#select').click()
    expect(page.locator('#run')).to_contain_text('revision')
    expect(page.locator('#source')).to_contain_text('Rule OFF')
    page.locator('#calculate').click()
    finance = page.locator('#finance table')
    expect(finance).to_be_visible()
    assert rows(finance) == golden_rows()
    old_rate = page.locator('#rate').input_value()
    page.locator('#rate').fill('0')
    page.locator('#edit button[type=submit]').click()
    expect(page.locator('#message')).to_contain_text('조건 적용 완료')
    expect(finance).to_have_count(0)
    page.locator('#undo').click()
    expect(page.locator('#rate')).to_have_value(old_rate)
    page.locator('#note').fill('legacy baseline note')
    page.reload()
    expect(page.locator('#note')).to_have_value('legacy baseline note')
    expect(finance).to_have_count(0)
    print('PASS legacy control: DEV1 reference ledger, edit/Undo, note and input-only reload', flush=True)


def react_workflow(page, origin, evidence):
    page.goto(origin)
    status = page.locator('#message')
    finance = page.locator(FINANCE_TABLE)
    pair = page.get_by_role('table', name='A/B 비교 (원)')
    calculate = page.get_by_role('button', name='명시적 가정 연결 · 재계산')
    compare = page.get_by_role('button', name='현재 대안으로 A/B 비교')
    refresh = page.get_by_role('button', name='현재 세션 다시 조회')
    edit = page.get_by_role('button', name='조건 적용 · 이전 결과 숨기기')
    undo = page.get_by_role('button', name='입력 Undo')
    restore = page.get_by_role('button', name='저장 입력으로 세션 재구성')
    select = page.get_by_role('button', name='선택 / 새 검토')
    mode = page.get_by_label('원천 조회 모드')
    inspect = page.get_by_role('button', name='원천 조회 / 재조회')
    mode.select_option('empty')
    inspect.click()
    expect(page.get_by_text('정상 조회 0건', exact=False)).to_be_visible()
    mode.select_option('timeout')
    inspect.click()
    expect(page.get_by_text('조회 실패/미확인', exact=False)).to_be_visible()
    page.get_by_role('button', name='기록자료를 명시적으로 열기').click()
    expect(page.get_by_text('원 조회 timeout 유지', exact=False)).to_be_visible()
    use_source = page.get_by_role('button', name='이 사업지로 Plan·Finance 연결')
    expect(use_source).to_be_disabled()
    page.get_by_role('checkbox').check()
    with page.expect_response('**/api/review/sessions') as selected:
        use_source.click()
    original = selected.value.json()
    expect(status).to_contain_text('후보 선택 완료')
    expect(page.locator('dt')).to_have_count(14)
    expect(page.get_by_text('Rule OFF / 법적 상한 미확인', exact=False)).to_have_count(2)
    expect(page.get_by_text('geometry: Unknown', exact=False).first).to_be_visible()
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
    price.fill('-1')
    assert price.evaluate('(input) => input.validity.rangeUnderflow')
    edit.click()
    expect(finance).to_be_visible()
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
    expect(calculate).to_be_disabled()
    expect(finance).to_have_count(0)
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
    expect(status).to_contain_text('binding_mismatch')
    expect(pair).to_have_count(0)
    expect(page.get_by_text('최종 현금 변화', exact=False)).to_have_count(0)
    expect(finance).to_be_visible()
    undo.click()
    expect(price).to_have_value(old_price)
    expect(rate).to_have_value(old_rate)
    expect(finance).to_have_count(0)
    print('PASS Composition/Undo, interrupted commit/refresh, React Finance → A/B and invalid delta suppression', flush=True)

    for field, reason in [('rental', '환급성 금액 미지원'), ('construction', '금융비 포함 비용 구조 미지원')]:
        def unsafe_input(route):
            data = route.request.post_data_json
            assert data['operation'] == 'edit'
            request = data['request']
            if field == 'rental':
                for key in ('economic_total', 'cash_total'):
                    request['budget']['revenues']['rental'][key]['value'] = 1
                request['semantic_scope']['revenue_kinds']['rental'] = 'refundable'
            else:
                request['semantic_scope']['cost_finance']['construction']['includes_finance'] = True
            route.fulfill(response=route.fetch(post_data=data))

        page.route(COMMANDS, unsafe_input, times=1)
        edit.click()
        expect(status).to_contain_text('조건 적용 완료')
        calculate.click()
        expect(page.get_by_text('not_calculable · ' + reason, exact=False)).to_be_visible()
        expect(finance).to_have_count(0)
        expect(compare).to_be_disabled()
        undo.click()
        expect(status).to_contain_text('직전 대안 입력 복원')

    page.get_by_label('계약 Fixture').select_option('missing_area')
    select.click()
    expect(status).to_contain_text('후보 선택 완료')
    calculate.click()
    expect(finance).to_be_visible()
    expect(page.get_by_text('법규 needs_expert', exact=False)).to_be_visible()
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
    expect(status).to_contain_text('후보 선택 완료')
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

    def wrong_refresh(route):
        response = route.fetch()
        payload = response.json()
        request = payload['view']['request']
        request['plan']['plan_id'] = request['scenario']['plan_id'] = 'foreign-plan'
        route.fulfill(response=response, json=payload)

    page.route('**/api/x1/sessions/' + rebuilt['session_id'], wrong_refresh, times=1)
    refresh.click()
    expect(status).to_contain_text('binding_mismatch')
    expect(edit).to_be_disabled()
    expect(finance).to_have_count(0)
    expect(note).to_have_value('persisted fallback note')
    refresh.click()
    expect(status).to_contain_text('현재 서버 상태 조회 완료')
    expect(finance).to_have_count(0)
    page.screenshot(path=evidence / 'react-restored-brief.png', full_page=True)
    print('PASS unsupported Finance, Decision Brief evidence/Undo, note and exact source restore, invalid refresh', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    parser.add_argument('--production', action='store_true')
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    with review_server(8767), sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='chrome')
        print(f'Chrome {browser.version}', flush=True)
        if args.production:
            with browser.new_context() as context:
                react_workflow(context.new_page(), 'http://127.0.0.1:8767', args.evidence)
        else:
            with browser.new_context() as context:
                legacy_reference(context.new_page(), 'http://127.0.0.1:8767')
            with preview(), browser.new_context() as context:
                react_workflow(context.new_page(), 'http://127.0.0.1:5174', args.evidence)
        browser.close()


if __name__ == '__main__':
    main()
