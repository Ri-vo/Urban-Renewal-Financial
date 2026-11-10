"""Browser acceptance for React Risk over the real Review API and offline RS1."""
import argparse
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from services.review_ui.server import Handler
from services.x1_consumer.pipeline import Pipeline

COMMANDS = '**/api/x1/sessions/*/commands'


def workflow(page, origin, evidence):
    page.add_init_script("""(() => {
        const send = window.fetch.bind(window);
        window.fetch = async (path, options) => {
            if (!window.fs2Hold || !String(path).endsWith('/risk/result')) return send(path, options);
            window.fs2Hold = false;
            const reply = await send(path, { ...options, signal: undefined });
            if (!reply.ok) throw new Error('Expected a valid pending FS2 reply');
            return new Promise(resolve => { window.fs2Deliver = () => resolve(reply); });
        };
    })()""")
    page.goto(origin)
    page.get_by_role('button', name='가정 경제성 바로 시작', exact=True).click()
    calculate = page.get_by_role('button', name='명시적 가정 연결 · 재계산')
    finance = page.get_by_role('button', name='Finance', exact=True)
    risk = page.get_by_role('button', name='Risk / 민감도', exact=True)
    region = page.get_by_role('region', name='Risk / 단변량 민감도')
    table = region.get_by_role('table')
    results = region.get_by_role('region', name='민감도 계산 결과')
    run = region.get_by_role('button', name='민감도 계산', exact=True)
    edit = page.get_by_role('button', name='조건 적용 · 이전 결과 숨기기')
    undo = page.get_by_role('button', name='입력 Undo')

    def fill(values):
        region.get_by_role('textbox', name='실험 조건', exact=False).fill(values)

    calculate.click()
    expect(page.get_by_role('region', name='현재 가정 경제성 요약')).to_be_visible()
    risk.focus()
    page.keyboard.press('Enter')
    expect(risk).to_have_attribute('aria-pressed', 'true')
    expect(region.get_by_text('Assumed · scenario_only', exact=False)).to_be_visible()
    expect(region.get_by_text('현재 기준값 · 10 원/세대')).to_be_visible()
    region.get_by_label('목표 지표 (선택)').select_option('project_profit')
    region.get_by_label('목표 금액 (원)').fill('500')
    fill('9, 10, 8, 11, 9')
    run.click()
    expect(table.get_by_role('row')).to_have_count(6)
    rows = table.locator('tbody tr')
    expect(rows.nth(0)).to_contain_text('562 / 462 / -100')
    expect(rows.nth(1)).to_contain_text('562 / 562 / 0')
    expect(rows.nth(1)).to_contain_text('부족 없음 / 부족 없음')
    expect(rows.nth(2)).to_contain_text('calculation_timeout')
    expect(rows.nth(2)).to_contain_text('미산정')
    expect(rows.nth(3)).to_contain_text('562 / 662 / 100')
    expect(rows.nth(4)).to_contain_text('duplicate_point')
    expect(results.get_by_text('유일한 경계 후보', exact=False)).to_be_visible()
    assert results.get_by_role('img').first.locator('g').nth(2).locator('rect,circle').count() == 0
    fill('11, 9')
    run.click()
    expect(results.get_by_text('경계 후보 · 조건 2 ↔ 1', exact=False)).to_be_visible()
    expect(table.locator('tbody tr').first).to_contain_text('충족')
    expect(table.locator('tbody tr').last).to_contain_text('미충족')

    region.get_by_label('변수', exact=True).select_option('construction_cost')
    region.get_by_label('입력 방식').select_option('percent')
    fill('50, 0')
    expect(region.get_by_text('실행 순서 (원/㎡) · 0.03 → 0.02')).to_be_visible()
    run.click()
    expect(table.get_by_role('row').nth(1)).to_contain_text('562 / 272 / -290')
    expect(table.get_by_role('row').nth(1)).to_contain_text('0 / 118 / 118')
    expect(table.get_by_role('row').nth(1)).to_contain_text('부족 없음 / 2026-11')
    region.screenshot(path=evidence / 'fs2-construction.png')

    region.get_by_label('변수', exact=True).select_option('interest_rate')
    region.get_by_label('입력 방식').select_option('basis_points')
    fill('-1200, 1200, 0')
    expect(region.get_by_text('실행 순서 (bp/년) · 0 → 2400 → 1200')).to_be_visible()
    run.click()
    expect(table.get_by_role('row').nth(1)).to_contain_text('562 / 567 / 5')
    expect(table.get_by_role('row').nth(2)).to_contain_text('562 / 557 / -5')
    expect(table.get_by_role('row').nth(3)).to_contain_text('562 / 562 / 0')

    # Deliver a valid HTTP reply after edit, even though the UI aborted its fetch.
    page.evaluate('window.fs2Hold = true')
    run.click()
    page.wait_for_function("() => typeof window.fs2Deliver === 'function'")

    def partial_edit(route):
        body = route.request.post_data_json
        assert body['operation'] == 'edit'
        body['request']['budget']['coverage'] = 'partial'
        route.continue_(post_data=body)

    page.route(COMMANDS, partial_edit, times=1)
    edit.click()
    expect(table).to_have_count(0)
    expect(region.get_by_text('기준 Run 미산정 또는 만료', exact=False)).to_be_visible()
    page.evaluate('window.fs2Deliver()')
    expect(table).to_have_count(0)
    calculate.click()
    expect(region.get_by_text('미산정 · partial_coverage', exact=True)).to_be_visible()
    fill('0, 10')
    run.click()
    expect(table.get_by_role('row').nth(1)).to_contain_text('미산정 · partial_coverage')
    expect(table.get_by_role('row').nth(1)).to_contain_text('0 / 808 / 808')
    expect(table.get_by_role('row').nth(1)).to_contain_text('부족 없음 / 2026-11')
    expect(results.get_by_role('img')).to_have_count(1)
    page.set_viewport_size({'width': 390, 'height': 844})
    scroll = results.get_by_role('region', name='스크롤 가능한 민감도 결과 표')
    scroll.focus()
    expect(scroll).to_be_focused()
    assert scroll.evaluate('(node) => node.scrollWidth > node.clientWidth')
    assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
    region.screenshot(path=evidence / 'fs2-partial-narrow.png')
    page.set_viewport_size({'width': 1280, 'height': 720})

    undo.click()
    expect(table).to_have_count(0)
    expect(region.get_by_text('기준 Run 미산정 또는 만료', exact=False)).to_be_visible()
    finance.click()
    expect(region).to_have_count(0)
    calculate.click()
    page.get_by_role('button', name='현재 대안으로 A/B 비교').click()
    expect(page.get_by_role('table', name='A/B 비교 (원)')).to_be_visible()
    note = page.get_by_label('검토 메모')
    note.fill('FS2 browser note')
    risk.click()
    expect(region.get_by_text('현재 기준값 · 10 원/세대')).to_be_visible()
    expect(table).to_have_count(0)
    expect(note).to_have_value('FS2 browser note')
    print('PASS FS2 browser: 3 axes, zero, timeout gap, duplicate, goal, partial, delayed edit/Undo, keyboard/narrow, Finance/A-B/Brief', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    execute = Pipeline.execute

    def execute_with_timeout(ticket, screening_service):
        price = ticket['finance']['request']['scenario']['price_rows'][0]['price_krw']
        if price == 8:
            raise TimeoutError('injected independent point timeout')
        return execute(ticket, screening_service)

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server, \
            patch.object(Pipeline, 'execute', side_effect=execute_with_timeout), sync_playwright() as playwright:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            browser = playwright.chromium.launch(channel='chrome')
            print(f'Chrome {browser.version}', flush=True)
            with browser.new_context() as context:
                page = context.new_page()
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                workflow(page, f'http://127.0.0.1:{server.server_port}', args.evidence)
                assert not errors, errors
            browser.close()
        finally:
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    main()
