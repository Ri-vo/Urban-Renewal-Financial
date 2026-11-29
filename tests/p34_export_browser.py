"""P34 desktop workflow on the built React UI and the loopback provider."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from openpyxl import load_workbook
from playwright.sync_api import expect, sync_playwright


@contextmanager
def server():
    with subprocess.Popen([sys.executable, '-m', 'services.review_ui.server', '--port', '0'],
                          stdout=subprocess.PIPE, text=True, encoding='utf-8') as child:
        try:
            line = child.stdout.readline()
            assert line.startswith('Review UI: '), line
            yield line.removeprefix('Review UI: ').strip().rstrip('/')
        finally:
            child.terminate()
            child.wait(timeout=10)


def run(origin, page, output):
    page.goto(origin + '/#/home')
    page.get_by_role('button', name='가정 분석 열기').click()
    page.get_by_role('button', name='재계산', exact=True).click()
    open_export = page.get_by_role('button', name='투자 검토 Excel 내보내기', exact=True)
    open_export.click()
    dialog = page.get_by_role('region', name='투자 검토 Excel')
    dialog.get_by_label('이 파일에 담을 검토 판단 (선택)').select_option('hold')
    dialog.get_by_label('이 파일에 담을 검토 메모').fill('=2+2')
    dialog.get_by_role('checkbox', name='대안 비교').uncheck()
    generate = '**/api/x1/sessions/*/investment-export/generate'

    failed = []
    def fail_once(route):
        failed.append(route.request.post_data_json)
        route.fulfill(status=503, json={'error': 'export_generation_failed'})

    page.route(generate, fail_once, times=1)
    dialog.get_by_role('button', name='Excel 파일 생성').click()
    expect(dialog.get_by_role('status')).to_contain_text('실패')
    with page.expect_response(generate) as response:
        dialog.get_by_role('button', name='생성 다시 시도').click()
    assert response.value.ok, response.value.text()
    assert response.value.request.post_data_json == failed[0]
    finance = response.value.json()
    expect(dialog.get_by_role('status')).to_contain_text('파일이 준비되었습니다')
    if output:
        output.mkdir(parents=True, exist_ok=True)
        dialog.screenshot(path=output / 'finance-export-ready.png')
    with page.expect_download() as pending:
        dialog.get_by_role('button', name='XLSX 다운로드').click()
    downloaded = pending.value
    assert downloaded.suggested_filename == finance['filename']
    assert sha256(downloaded.path().read_bytes()).hexdigest() == finance['sha256']
    with downloaded.path().open('rb') as stream:
        book = load_workbook(stream)
        assert '대안 비교' not in book.sheetnames
        assert any(cell.value == '=2+2' and cell.data_type != 'f'
                   for row in book['심사 요약'] for cell in row)
    expect(dialog.get_by_role('status')).to_contain_text('브라우저 다운로드로 전달')

    page.evaluate("location.hash = '/decision'")
    open_export.click()
    expect(dialog.get_by_label('이 파일에 담을 검토 판단 (선택)')).to_have_value('')
    with page.expect_response(generate) as response:
        dialog.get_by_role('button', name='Excel 파일 생성').click()
    assert response.value.ok, response.value.text()
    brief = response.value.json()
    assert finance['run_id'] == brief['run_id']
    assert finance['target'] == brief['target']
    assert brief['scope'] == 'decision_brief'
    assert finance['snapshot_hash'] != brief['snapshot_hash']
    if output:
        dialog.screenshot(path=output / 'decision-export-ready.png')

    # Cancel before a delayed generate arrives at the router. The same operation must stay cancelled.
    dialog.get_by_role('button', name='내보내기 취소').click()
    delayed = []
    page.route(generate, lambda route: delayed.append(route), times=1)
    with page.expect_request(generate):
        dialog.get_by_role('button', name='Excel 파일 생성').click()
    with page.expect_response('**/investment-export/cancel') as cancelled:
        dialog.get_by_role('button', name='내보내기 취소').click()
    assert cancelled.value.ok
    assert delayed and len(delayed) == 1
    late_request = delayed[0].request
    delayed_response = page.request.post(late_request.url, data=late_request.post_data_json,
                                         headers={'Origin': origin})
    assert delayed_response.status == 409
    assert delayed_response.json()['error'] == 'export_cancelled'
    delayed[0].fulfill(response=delayed_response)
    expect(dialog.get_by_role('status')).to_contain_text('취소했습니다')
    expect(dialog.get_by_role('button', name='XLSX 다운로드')).to_have_count(0)

    page.evaluate("location.hash = '/finance'")
    open_export.click()
    expect(dialog).to_be_visible()
    # P34 A안 · 내보내기는 모달이라 입력을 바꾸려면 먼저 닫는다
    page.keyboard.press('Escape')
    expect(dialog).to_have_count(0)
    active_review = page.locator('[data-workspace-page="finance"]')
    active_review.locator('.cv-finance-inputs input[name="rate"]:enabled').fill('501', timeout=5000)
    expect(page.get_by_text('Excel 내보내기에는 현재 조건의 계산 결과가 필요합니다.')).to_be_visible()
    expect(open_export).to_have_count(0)
    generate_url = f"{origin}/api/x1/sessions/{finance['target']['session_id']}/investment-export/generate"
    assert page.request.post(generate_url, data=failed[0], headers={'Origin': 'https://untrusted.example'}).status == 403
    assert page.request.post(generate_url, data=failed[0]).status == 403
    expect(page.get_by_role('heading', name='사업수지와 월별 자금 흐름')).to_be_visible()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--screenshots', type=Path)
    args = parser.parse_args()
    with server() as origin, sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='chrome')
        try:
            run(origin, browser.new_page(viewport={'width': 1440, 'height': 980}, accept_downloads=True), args.screenshots)
            print(f'PASS Chrome {browser.version} at 1440 CSS px')
        finally:
            browser.close()
