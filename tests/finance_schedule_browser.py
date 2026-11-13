"""Edit a complete finance schedule through the existing API; verify stale output is hidden."""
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
    out = ROOT / 'tmp/finance-schedule'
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
            toggle = page.get_by_text('기간·월별 차입·상환 가정 수정', exact=True)
            toggle.focus(); toggle.press('Enter')
            expect(page.get_by_label('대출 한도 (원)',exact=True)).to_have_value('500')
            page.get_by_label('계산 종료 월',exact=True).fill('2027-02')
            page.get_by_role('button',name='월별 입력란 갱신',exact=True).click()
            expect(page.get_by_label('2027-02 원금 상환 (원)',exact=True)).to_have_value('')
            confirm = page.get_by_role('checkbox',name='변경 기간에도 기존 수입 분류',exact=False)
            confirm.check()
            page.get_by_role('button',name='기간·금융 가정 적용 · 이전 결과 숨기기',exact=True).click()
            expect(page.get_by_role('alert').filter(has_text='배분 비중')).to_be_visible()
            expect(table).to_be_visible()  # An invalid draft was not applied.
            page.get_by_label('2027-02 자본 투입 (원)',exact=True).fill('123')
            page.get_by_role('button',name='2027-02 빈칸 모두 0 입력',exact=True).focus()
            page.keyboard.press('Enter')
            expect(page.get_by_role('status').filter(has_text='빈칸')).to_contain_text('아직 적용하지 않았습니다')
            expect(page.get_by_label('2027-02 자본 투입 (원)',exact=True)).to_have_value('123')
            expect(page.get_by_label('2026-12 원금 상환 (원)',exact=True)).to_have_value('100')
            page.get_by_label('2027-02 자본 투입 (원)',exact=True).fill('0')
            for label in ['차입','원금 상환','금융 수수료','분배금 지급']:
                expect(page.get_by_label('2027-02 '+label+' (원)',exact=True)).to_have_value('0')
            page.get_by_text('수납·비용별 지급 시점 배분 · 기간 변경 시 필수 확인',exact=True).press('Enter')
            for element in page.locator('input[aria-label$="2027-02 배분 비중"]').all():
                expect(element).to_have_value('0')
            for label,value in [('시작 현금 (원)','1000000000'),('대출 한도 (원)','10000'),
                                ('대출 만기 월','2027-02'),('2026-11 차입 (원)','10000'),
                                ('2026-12 원금 상환 (원)','2500'),('2027-01 원금 상환 (원)','7500')]:
                page.get_by_label(label,exact=True).fill(value)
            audit('schedule-expanded-draft')
            page.get_by_text('수납·비용별 지급 시점 배분 · 기간 변경 시 필수 확인',exact=True).press('Enter')
            page.get_by_role('group',name='기간과 자금 일정 · 미검증 가정',exact=True).screenshot(path=str(out/'schedule-editor-1440.png'))
            page.get_by_role('button',name='기간·금융 가정 적용 · 이전 결과 숨기기',exact=True).click()
            expect(table).not_to_be_visible()
            expect(notice).to_contain_text('2026-11 ~ 2027-02 · 4개월')
            expect(notice).to_contain_text('10,000원 (가정)')
            page.get_by_role('button',name='명시적 가정 연결 · 재계산',exact=True).click()
            expect(table.locator('tbody tr')).to_have_count(4)
            months = table.locator('tbody tr').all_text_contents()
            assert '2027-02' in months[-1], months
            nov=table.locator('tbody tr').nth(0).locator('th,td').all_text_contents()
            dec=table.locator('tbody tr').nth(1).locator('th,td').all_text_contents()
            jan=table.locator('tbody tr').nth(2).locator('th,td').all_text_contents()
            feb=table.locator('tbody tr').nth(3).locator('th,td').all_text_contents()
            assert nov[3]=='10,000' and dec[4]=='2,500' and jan[4]=='7,500', [nov,dec,jan]
            assert feb[-2]=='0' and jan[-2]=='0', [jan,feb]
            for header in table.locator('thead th').all_text_contents()[1:]: assert '(원)' in header,header
            audit('schedule-recalculated')
            table.screenshot(path=str(out/'monthly-schedule-recalculated-1440.png'))
            report.update(status='PASS', original_last_month=cells[0], new_last_month=feb[0], new_closing_debt=feb[-2], new_cash_deficit=feb[-1], new_month_blank=True, stale_result_hidden=True)
            assert not report['errors'], report['errors']
            print(json.dumps(report,ensure_ascii=False))
            browser.close()
    finally:
        server.shutdown();server.server_close()
        (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))

if __name__ == '__main__':
    main()
