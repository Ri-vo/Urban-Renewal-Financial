"""RV2 real React + offline Review API, 1440px. Not a human/NVDA observation."""
import json
import os
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from functools import partial
from threading import Thread
from playwright.sync_api import sync_playwright, expect
from services.review_ui import server as review

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tmp/rv2'

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    before = os.environ.get('RV2_BASELINE') == '1'
    if os.environ.get('RV2_DIST'):
        review.REACT_BUILD = Path(os.environ['RV2_DIST']).resolve()
    server = ThreadingHTTPServer(('127.0.0.1', 0), review.Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{server.server_port}'
    preview = ThreadingHTTPServer(('127.0.0.1', 0), partial(SimpleHTTPRequestHandler, directory=str(review.REACT_BUILD)))
    Thread(target=preview.serve_forever, daemon=True).start()
    prefix = 'before' if before else 'after'
    report = {'fixture': 'offline mock/recorded and failure cases; no external acquisition',
              'width': 1440, 'human_observation': 'not_run', 'checks': [], 'axe': [], 'errors': []}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get('D4_CHROMIUM_EXECUTABLE') or None,
                                    args=['--no-sandbox', '--disable-dev-shm-usage'])
        page = browser.new_page(viewport={'width': 1440, 'height': 1000}, reduced_motion='reduce')
        page.on('pageerror', lambda e: report['errors'].append(str(e)))
        def capture(name, locator=None):
            (locator if locator is not None else page).screenshot(path=str(OUT / f'{prefix}-{name}.png'))
        def audit(name):
            page.evaluate((ROOT / 'frontend/node_modules/axe-core/axe.min.js').read_text())
            result = page.evaluate("""async()=>{const r=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});return {violations:r.violations.map(v=>({id:v.id,nodes:v.nodes.map(n=>n.target)})),incomplete:r.incomplete.map(v=>({id:v.id,nodes:v.nodes.map(n=>n.target)}))}}""")
            report['axe'].append({'screen': name, **result})
            assert not result['violations'], result
        query_name = '원천 조회 / 재조회' if before else '자료 조회 / 다시 조회'
        connect_name = '이 사업지로 Plan·Finance 연결' if before else '이 사업지로 계획·수지 검토 시작'
        try:
            page.goto(url)
            page.get_by_role('button', name='후보를 새로 찾기', exact=True).click()
            mode = page.get_by_label('원천 조회 모드')
            query = page.get_by_role('button', name=query_name, exact=True)
            mode.select_option('mock'); query.click()
            atlas = page.locator('.d4-atlas-layout')
            expect(atlas).to_be_visible()
            consent = atlas.get_by_role('checkbox')
            connect = page.get_by_role('button', name=connect_name, exact=True)
            expect(connect).to_be_disabled()
            capture('atlas', atlas)
            consent.press('Space'); expect(connect).to_be_enabled()
            if not before:
                # Selecting a different candidate must still require explicit consent.
                buttons = page.get_by_role('list', name='검토할 사업지').get_by_role('button')
                if buttons.count() > 1:
                    buttons.nth(1).click(); expect(consent).not_to_be_checked(); expect(connect).to_be_disabled()
                    buttons.first.click(); consent.check()
                report['checks'].append('connection requires explicit assumption consent; multi-candidate reset also covered by design_layout_browser')
            connect.press('Enter')
            screening = page.locator('.d4-screening-layout').first
            expect(screening).to_be_visible()
            capture('screening', screening)
            if not before:
                expect(screening.locator('.claim-overview > div')).to_have_count(7)
                expect(screening.locator('.claim-warning')).to_contain_text('법적 적용 여부 미확인')
                expect(screening.locator('.d4-axis-guidance')).not_to_have_count(0)
                for item in screening.locator('.d4-axis-guidance').all(): expect(item).to_be_visible()
                expect(screening.locator('.claim-overview details[open]')).to_have_count(0)
                expect(page.locator('.d4-judgment:not(.d4-screening-layout) .d4-axis-guidance')).to_have_count(0)
                audit('screening')
                note = page.get_by_role('textbox', name='검토 메모', exact=True)
                note.fill('RV2 복귀 보존 검사')
                stored = page.evaluate('JSON.stringify(sessionStorage)')
                for name in ['검토 근거 보기', 'Inspector 근거·판본 열람', 'Brief 근거·판본 열람']:
                    opener = page.get_by_role('button', name=name, exact=True)
                    opener.press('Enter'); expect(page.get_by_role('dialog')).to_be_visible()
                    page.keyboard.press('Tab')
                    assert page.get_by_role('dialog').evaluate('(e)=>e.contains(document.activeElement)')
                    page.keyboard.press('Escape'); expect(opener).to_be_focused()
                    expect(note).to_have_value('RV2 복귀 보존 검사')
                    assert page.evaluate('JSON.stringify(sessionStorage)') == stored
                report['checks'].append('seven independent axes, visible blocking guidance, three Reader returns, note/storage unchanged')
                # Source errors cannot become successful empty results; no old candidate leaks.
                for state, text in [('empty', '조회 결과가 없습니다.'), ('auth_error', '자료 조회 인증에 문제가 있습니다.'),
                                    ('timeout', '자료 조회 시간이 초과되었습니다.'), ('source_failure', '자료를 불러오지 못했습니다.'),
                                    ('stale', '자료 기준일을 확인해야 합니다.'), ('version_changed', '자료 버전이 변경되었습니다.')]:
                    mode.select_option(state); query.click()
                    expect(page.get_by_text(text, exact=False).first).to_be_visible()
                    expect(page.locator('.d4-atlas-layout')).to_have_count(0)
                    capture(state)
                report['checks'].append('empty/auth/timeout/failure/stale/version_changed remain distinct; old candidates hidden')
                mode.select_option('mock'); query.click()
                search = page.get_by_role('searchbox')
                search.fill('없는후보'); search.press('Enter')
                expect(page.get_by_text('검색 조건에 맞는 후보가 없습니다. 검색어를 바꾸거나 초기화하세요.', exact=True)).to_be_visible()
                expect(connect).to_be_disabled()
                page.get_by_role('button', name='초기화', exact=True).click()
                expect(page.get_by_role('list', name='검토할 사업지')).to_be_visible()
                audit('atlas')
                report['checks'].append('local empty search, reset and connection guard')
            # The independent design preview is also a real built React screen.
            page.goto(f'http://127.0.0.1:{preview.server_port}/d4.html')
            page.get_by_role('button', name='상도 A 검토 후보', exact=False).click()
            capture('preview-atlas')
            page.get_by_role('button', name='02　사전 검토', exact=True).click()
            capture('preview-screening')
            if not before:
                expect(page.locator('.axis-guidance')).to_have_count(7)
                audit('preview-screening')
                page.locator('.lab summary').click()
                page.get_by_label('상태', exact=True).select_option('stale')
                expect(page.locator('[data-testid=area]')).to_have_count(2)
                page.locator('.observation-disclosure summary').click()
                expect(page.locator('[data-testid=area]')).to_have_text(['이전 값 숨김', '이전 값 숨김'])
                report['checks'].append('React A preview keeps seven reasons visible; stale numeric value hidden')
            assert not report['errors'], report['errors']
            report['status'] = 'pass'
        finally:
            (OUT / f'{prefix}-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
            browser.close(); server.shutdown(); server.server_close(); preview.shutdown(); preview.server_close()
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == '__main__': main()
