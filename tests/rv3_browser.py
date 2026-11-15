"""Run the built React Review against RV3 over actual same-origin HTTP."""
import argparse
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from services.review_ui.server import Handler
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionStore
from tests.test_rv3_r5_risk import PDF, pipeline, report, with_semantics


def workflow(page, origin, evidence):
    page.goto(origin)
    page.get_by_label('원천 조회 모드').select_option('recorded')
    page.get_by_role('button', name='원천 조회 / 재조회', exact=True).click()
    use = page.get_by_role('button', name='이 사업지로 Plan·Finance 연결')
    page.get_by_role('checkbox').check()
    with page.expect_response('**/api/review/sessions') as selected:
        use.click()
    assert selected.value.status == 201
    candidate = selected.value.json()
    assert candidate['view']['mapping']['plan_site_id'] == 'gocheok4'
    assert candidate['source_selection']['site_id'] != 'gocheok4'
    status = page.locator('#message')
    expect(status).to_contain_text('작업 실패 · 연결과 현재 입력을 확인한 뒤 다시 시도하세요.')
    expect(page.get_by_text('계약 속도·중도금 수납 시차 비교', exact=True)).to_have_count(0)
    selection_message = status.inner_text()

    # Test-only create factory enters the actual Risk workspace with the same R5
    # request, keeping the B1 and R5 IDs distinct. The recorded selection above
    # tests the real client binding guard independently.
    with page.expect_response('**/api/x1/sessions') as direct:
        page.get_by_role('button', name='가정 경제성 바로 시작', exact=True).click()
    assert direct.value.status == 201
    session = direct.value.json()
    view = session['view']
    assert view['mode'] == 'recorded' and view['mapping_verified'] is False
    assert view['actual_project_verified'] is False and view['legal_status'] == 'needs_expert'
    assert view['request']['budget']['base_evidence']['general_sale']['source_ref'].endswith(PDF)
    page.get_by_text('비편집 가정·기간·회계 범위 원문', exact=True).click()
    expect(page.get_by_text(PDF, exact=False).first).to_be_visible()
    page.get_by_role('button', name='Risk / 민감도', exact=True).click()
    risk = page.get_by_role('region', name='Risk / 단변량 민감도')
    expect(risk.get_by_text('Assumed · scenario_only', exact=False)).to_be_visible()
    expect(risk.get_by_text('미산정 · partial_coverage', exact=True)).to_be_visible()
    expect(risk.get_by_text('현재 기준값 · 957700000 원/세대', exact=True)).to_be_visible()

    run = risk.get_by_role('button', name='민감도 계산', exact=True)
    values = risk.get_by_role('textbox', name='실험 조건', exact=False)
    table = risk.get_by_role('table')
    risk.get_by_label('입력 방식').select_option('percent')
    values.fill('10')
    with page.expect_response('**/risk/result') as returned:
        run.click()
    point, = returned.value.json()['points']
    assert point['value'] == 1_053_470_000 and point['state'] == 'calculated'
    expect(table.locator('tbody tr').first).to_contain_text('미산정 · partial_coverage')
    expect(table).to_contain_text('0 / 0 / 0')
    price_label = risk.get_by_label('변수', exact=True).locator('option:checked').inner_text()
    caption = table.locator('caption').inner_text()
    price_text = risk.inner_text()
    first_row_disclosed = any(term in price_text for term in ('첫 가격 행', '첫 번째 가격 행', '첫 행'))
    assert first_row_disclosed, price_text
    risk.screenshot(path=evidence / 'price-scope.png')

    risk.get_by_label('변수', exact=True).select_option('interest_rate')
    values.fill('500, 700, 701')
    run.click()
    expect(table.locator('tbody tr')).to_have_count(3)
    expect(table.locator('tbody tr').last).to_contain_text('calculation_timeout')
    expect(table.locator('tbody tr').last).to_contain_text('미산정')
    risk.screenshot(path=evidence / 'timeout.png')
    # Composition requires a footprint for form edits, and the R5 footprint is unknown.
    # Submit the existing request as an X1 edit, then refresh via the real Review UI.
    edit = page.request.post(f"{origin}/api/x1/sessions/{session['session_id']}/commands", data=dict(
        operation='edit', operation_id='rv3-browser-edit', revision=view['revision'], request=view['request']))
    assert edit.ok, edit.text()
    page.get_by_role('button', name='현재 세션 다시 조회').click()
    expect(table).to_have_count(0)
    expect(risk.get_by_text('기준 Run 미산정 또는 만료', exact=False)).to_be_visible()
    page.get_by_role('button', name='입력 Undo').click()
    expect(table).to_have_count(0)
    expect(risk.get_by_text('기준 Run 미산정 또는 만료', exact=False)).to_be_visible()
    assert page.evaluate('innerWidth') == 1440
    return dict(http_react='PASS', recorded_selection='BLOCKED', selection_message=selection_message,
                price_scope_disclosure='PASS' if first_row_disclosed else 'FAIL',
                selected_price_label=price_label, price_result_caption=caption,
                first_row_disclosed=first_row_disclosed, viewport_width=1440,
                checks=['recorded evidence and assumptions', 'partial and unavailable profit',
                        'percent to first-row absolute value', 'point error and null metrics',
                        'edit and Undo hide stale result'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    execute = Pipeline.execute

    def selected(source):
        result = pipeline(with_semantics(report('baseline_input')))
        assert result.response['snapshot_id'] == source['snapshot_id']
        return result

    def timed_out(ticket, service):
        if ticket['finance']['request']['finance']['loan']['annual_rate_bps']['value'] == 701:
            raise TimeoutError('RV3 injected point timeout')
        return execute(ticket, service)

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server, \
            patch('services.review_ui.selection.build_selected', side_effect=selected), \
            patch.object(Pipeline, 'execute', side_effect=timed_out), sync_playwright() as playwright:
        server.sessions = SessionStore(lambda _: pipeline(with_semantics(report('baseline_input'))))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            browser = playwright.chromium.launch(channel='chrome')
            with browser.new_context(viewport={'width': 1440, 'height': 900}) as context:
                page = context.new_page()
                page.set_default_timeout(10000)
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                result = workflow(page, f'http://127.0.0.1:{server.server_port}', args.evidence)
                assert not errors, errors
                result['chrome_version'] = browser.version
            browser.close()
        finally:
            server.shutdown()
            thread.join()
    (args.evidence / 'browser.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=True))


if __name__ == '__main__':
    main()
