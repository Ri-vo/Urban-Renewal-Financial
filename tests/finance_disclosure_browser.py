"""Reproduce the D3 qualitative observation without changing the finance engine."""
import json
import os
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.review_ui.server import Handler

def main():
    out = ROOT / 'tmp/finance-disclosure'
    out.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(('127.0.0.1', 8767), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    report = {'fixture': 'offline synthetic; user-entered four values', 'axe': [], 'errors': []}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.environ.get('D4_CHROMIUM_EXECUTABLE') or None)
            page = browser.new_page(viewport={'width': 1440, 'height': 1000}, reduced_motion='reduce')
            page.on('pageerror', lambda e: report['errors'].append(str(e)))
            def audit(label):
                page.evaluate((ROOT / 'frontend/node_modules/axe-core/axe.min.js').read_text())
                result = page.evaluate("""async()=>{let r=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});return {violations:r.violations.map(v=>({id:v.id,nodes:v.nodes.map(n=>n.target)})),incomplete:r.incomplete.map(v=>({id:v.id,nodes:v.nodes.map(n=>n.target)}))}}""")
                report['axe'].append({'screen': label, **result})
                assert not result['violations'], result
            page.goto('http://127.0.0.1:8767/')
            page.get_by_role('button', name='새 가정 경제성 검토', exact=True).click()
            notice = page.get_by_role('complementary', name='계산 전 고정 가정 확인')
            expect(notice).to_be_visible()
            expect(notice).to_contain_text('2026-11 ~ 2027-01 · 3개월')
            expect(notice).to_contain_text('500원 (가정)')
            expect(notice).to_contain_text('자동으로 바뀌지 않습니다')
            notice.screenshot(path=str(out / 'fixed-assumptions-1440.png'))
            audit('before-calculation')
            for label, value in [('일반분양 단가 (원/세대)', '650000000'),
                                 ('공사비 단가 (원/㎡)', '2450000'),
                                 ('연 금리 (bps, 0 허용)', '650'),
                                 ('기준 건축면적 가정 (㎡)', '3500')]:
                page.get_by_label(label, exact=True).fill(value)
            page.get_by_role('button', name='조건 적용 · 이전 결과 숨기기', exact=True).click()
            page.get_by_role('button', name='명시적 가정 연결 · 재계산', exact=True).click()
            table = page.get_by_role('table', name='대안 월별 수지 (원)', exact=True)
            expect(table).to_be_visible()
            expect(table.get_by_role('columnheader', name='원금 상환액 (원)', exact=True)).to_be_visible()
            expect(table.get_by_role('columnheader', name='월말 차입잔액 (원)', exact=True)).to_be_visible()
            expect(table.get_by_role('columnheader', name='월말 부족액 (원)', exact=True)).to_be_visible()
            last = table.locator('tbody tr').last
            expect(last).to_contain_text('2027-01')
            cells = last.locator('th,td').all_text_contents()
            assert cells[-2] == '0' and cells[-1] == '6,050,000,226', cells
            expect(page.get_by_text('현재 함께 발생한 모델 경고: 월말 자금 부족', exact=True).first).to_be_visible()
            help = page.get_by_role('region', name='월별 금액 읽는 방법')
            expect(help).to_contain_text('마지막 표시 월을 만기로 추정하지')
            page.get_by_text('금융 전 비용의 구성 확인 · 공사비와 구분', exact=True).press('Enter')
            costs = page.get_by_role('table', name='현재 계산의 금융 전 비용 구성 (원)', exact=True)
            expect(costs).to_contain_text('직접공사비')
            expect(costs).to_contain_text('세금')
            expect(costs).to_contain_text('71,050,000,000')
            page.locator('section.card').filter(has=page.get_by_role('heading',name='대안의 조건',exact=True)).screenshot(path=str(out/'calculated-finance-1440.png'))
            audit('calculated-and-cost-breakdown')
            report.update(status='PASS', last_month=cells[0], closing_debt=cells[-2], cash_deficit=cells[-1])
            assert not report['errors'], report['errors']
            print(json.dumps(report,ensure_ascii=False))
            browser.close()
    finally:
        server.shutdown();server.server_close()
        (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))

if __name__ == '__main__':
    main()
