"""Desktop acceptance replay against the built app and the real Review HTTP handler."""
import argparse
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from services.review_ui.server import Handler
from services.x1_consumer.sessions import SessionStore
from tests.test_p33_product import fixture
from domain.finance import p33_underwriting


def workflow(browser, server, site, output):
    origin=f'http://127.0.0.1:{server.server_port}'
    page=browser.new_page(viewport={'width':1440,'height':900})
    page.set_default_timeout(10000)
    errors=[]
    page.on('pageerror',lambda error:errors.append(str(error)))
    page.goto(origin+'/#/finance')
    with page.expect_response('**/api/x1/sessions') as opening:
        page.get_by_role('button',name='가정 분석 열기',exact=True).click()
    baseline=opening.value.json()
    assert opening.value.status==201
    # P33 B안 · 투자조건 역산은 개발안 검토 아래 전용 화면
    nav=page.get_by_role('navigation',name='peak 작업 흐름')
    def open_reverse():
        nav.get_by_role('link',name='목표 충족 조건 찾기',exact=True).click()
    def open_finance_risk():
        nav.get_by_role('link',name='사업수지·자금',exact=True).click()
        advanced=page.locator('details.peak-advanced')
        if advanced.get_attribute('open') is None:
            page.get_by_text('추가 검토 · 민감도·정비사업',exact=True).click()
        page.get_by_role('button',name='Risk / 민감도',exact=True).click()
    open_reverse()
    reverse=page.get_by_role('region',name='목표 충족 조건 찾기',exact=True)
    expect(reverse.get_by_label('역산 변수')).to_be_visible()
    if site=='sindang':
        reverse.get_by_label('역산 변수').select_option('construction_total_krw')
        middle=616_808_000_000
    else:
        middle=957_700_000
    reverse.get_by_label('최솟값').fill(str(middle-1))
    reverse.get_by_label('최댓값').fill(str(middle+1))
    entered, released = Event(), Event()
    original_search = p33_underwriting.search
    def delayed(*args, **kwargs):
        entered.set()
        assert released.wait(5)
        return original_search(*args, **kwargs)
    with patch.object(p33_underwriting,'search',delayed):
        try:
            reverse.get_by_role('button',name='투자조건 계산',exact=True).click()
            assert entered.wait(3)
            with page.expect_response('**/reverse/cancel') as cancelled:
                reverse.get_by_role('button',name='역산 취소',exact=True).click()
            assert cancelled.value.json()['status']=='cancelled'
            expect(reverse.get_by_text('계산을 취소했습니다.',exact=False)).to_be_visible()
        finally:
            released.set()
    reverse.get_by_label('목표값',exact=True).fill('999999999999999')
    reverse.get_by_role('button',name='투자조건 계산',exact=True).click()
    expect(reverse.get_by_text('평가 격자에 조건을 충족하는 지점이 없습니다.',exact=False)).to_be_visible()
    reverse.get_by_label('목표값',exact=True).fill('0')
    reverse.get_by_role('button',name='투자조건 계산',exact=True).click()
    expect(reverse.get_by_text('평가한 모든 지점이 조건을 충족했습니다.',exact=False)).to_be_visible()
    reverse.get_by_label('목표값',exact=True).fill('193534500000' if site=='sindang' else '84753303655')
    reverse.get_by_role('button',name='투자조건 계산',exact=True).click()
    expect(reverse.get_by_text(f'검증 후보 {middle}',exact=False)).to_be_visible()
    open_finance_risk()
    open_reverse()
    expect(reverse.get_by_text(f'검증 후보 {middle}',exact=False)).to_be_visible()
    reverse.get_by_role('button',name='대안 적용 검토').click()
    reverse.get_by_role('button',name='적용 취소',exact=True).click()
    assert server.sessions.get(baseline['session_id'])['view']['request']==baseline['view']['request']
    reverse.screenshot(path=output/(site+'-reverse.png'))
    reverse.get_by_role('button',name='대안 적용 검토').click()
    with page.expect_response('**/api/x1/compare') as pair:
        reverse.get_by_role('button',name='대안 생성 확인').click()
    reply=pair.value.json()
    assert reply['comparison']['state']=='comparable'
    assert reply['baseline']['session_id']==baseline['session_id']
    assert reply['alternative']['session_id']!=baseline['session_id']
    expect(page.locator('#message')).to_contain_text('역산 결과를 수정안으로 만들었습니다.')
    retained=page.request.get(f"{origin}/api/x1/sessions/{baseline['session_id']}").json()
    assert retained['event_version']==baseline['event_version'] and retained['view']==baseline['view']
    page.route('**/reverse/baseline',lambda route: route.fulfill(status=503,json={'error':'p33_evaluation_capacity'}))
    # Navigation retains the same baseline. Change the Run before asserting a
    # failed baseline reload rather than expecting a redundant navigation read.
    nav.get_by_role('link',name='사업수지·자금',exact=True).click()
    with page.expect_response('**/commands'):
        page.get_by_role('button',name='재계산',exact=True).click()
    open_reverse()
    expect(reverse.get_by_role('alert')).to_contain_text('실행 한도를 넘었습니다')
    open_finance_risk()
    expect(page.get_by_role('button',name='민감도 계산',exact=True)).to_be_visible()
    page.unroute('**/reverse/baseline')
    # Explicit recovery is now shown only for uncertain mutations. A browser
    # reload exercises the normal session refresh/invalidation path.
    page.reload()
    open_reverse()
    expect(page.get_by_text('목표 충족 조건을 찾으려면 먼저 기준안의 사업수지를 계산해 주세요.',exact=True)).to_be_visible()
    assert page.evaluate('innerWidth')==1440
    assert not errors, errors
    page.close()
    return {'site':site,'viewport':1440,'no_page_errors':True,'ab_comparison':reply['comparison']['state'],
            'verified_candidate':middle,'origin_preserved':True,'cancelled':True,
            'same_run_return_restored':True,'refresh_requires_calculation':True,'optional_unavailable_risk_visible':True}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    results=[]
    with sync_playwright() as play:
        browser=play.chromium.launch(channel='chrome')
        for site in ('gocheok','sindang'):
            with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
                server.sessions=SessionStore(lambda _: fixture(site))
                thread=Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    results.append(workflow(browser,server,site,args.output))
                finally:
                    server.shutdown()
                    thread.join()
        browser.close()
    (args.output/'browser.json').write_text(json.dumps(results,indent=2)+'\n',encoding='utf8')
    print(results)

if __name__=='__main__':
    main()
