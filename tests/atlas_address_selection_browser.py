"""Synthetic address/parcel HTTP + built React acceptance, never Juso Live evidence.
Run: PYTHONPATH=.test-deps python -m tests.atlas_address_selection_browser --output .test-tmp/atlas-address
"""
import argparse
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from threading import Event, Thread
from urllib.parse import parse_qs, urlsplit
from urllib.error import HTTPError

from playwright.sync_api import expect, sync_playwright
from tests.atlas_parcel_fixture import FixtureHandler, GYEONGGI, RELATED

ROAD = '경기도 광명시 예시로 20'

class AddressHandler(FixtureHandler):
    mode = ''
    entered = Event()
    release = Event()
    requests = []

    def log_message(self, *_):
        pass

    def atlas_address_search(self, keyword, page=1):
        if keyword.endswith(('예시로 30', '예시로 31')):
            if page == 2 and self.mode == 'page_failure':
                raise TimeoutError('synthetic page failure')
            rows = [dict(roadAddr=keyword.replace('예시로', '다른로'), jibunAddr=f'합성 지번 {i}')
                    for i in range(20)] if page == 1 else [
                dict(roadAddr=keyword, jibunAddr='경기도 광명시 하안동 123-5',
                     admCd='4121010300', mtYn='0', lnbrMnnm='123', lnbrSlno='5')]
            if page == 1:
                rows[0] = dict(roadAddr=keyword, jibunAddr='경기도 광명시 하안동 123-4',
                               admCd='4121010300', mtYn='0', lnbrMnnm='123', lnbrSlno='4')
            total = 21
            if page == 2 and keyword.endswith('31'):
                rows, total = [], 20
            return {'results': {'common': dict(errorCode='0', totalCount=total, currentPage=page,
                                               countPerPage=20), 'juso': rows}}
        if keyword.endswith('예시로 93'):
            raise RuntimeError('synthetic missing credentials')
        if keyword.endswith('예시로 21'):
            self.entered.set()
            self.release.wait(8)
        if keyword.endswith('예시로 97'):
            raise HTTPError('https://fixture.invalid', 429, 'fixture', None, None)
        if keyword.endswith('예시로 96'):
            raise HTTPError('https://fixture.invalid', 403, 'fixture', None, None)
        if keyword.endswith('예시로 95'):
            return {'results': {'common': {'errorCode': '0', 'currentPage': page, 'countPerPage': 20, 'totalCount': 1}, 'juso': [dict(roadAddr=keyword, jibunAddr='합성 지번', admCd='bad')]}}
        if keyword.endswith('예시로 94'):
            return {'results': {'common': {'errorCode': '0', 'currentPage': page, 'countPerPage': 20, 'totalCount': 1}, 'juso': [dict(roadAddr='경기도 광명시 다른로 94', jibunAddr='합성 지번', admCd='4121010300', mtYn='0', lnbrMnnm='123', lnbrSlno='4')]}}
        if keyword.endswith(('예시로 20', '예시로 21', '예시로 19')):
            subs = ['4'] if keyword.endswith('19') else ['4', '5']
            return {'results': {'common': {'errorCode': '0', 'currentPage': page, 'countPerPage': 20, 'totalCount': len(subs)}, 'juso': [dict(roadAddr=keyword, jibunAddr=f'경기도 광명시 하안동 123-{sub}', admCd='4121010300', mtYn='0', lnbrMnnm='123', lnbrSlno=sub) for sub in subs]}}
        return super().atlas_address_search(keyword, page)

    def do_GET(self):
        parsed = urlsplit(self.path)
        params = parse_qs(parsed.query)
        if parsed.path.startswith('/api/atlas/'):
            self.requests.append(self.path)
        if parsed.path.endswith('/address-search') and 'pnu' in params:
            if self.mode == 'delay' and params['pnu'] == [GYEONGGI]:
                self.entered.set()
                self.release.wait(8)
            if self.mode == 'inventory':
                return self.respond(503, {'error': 'inventory_unconfigured'})
        if parsed.path.endswith('/parcel-details') and self.mode == 'stale':
            return self.respond(409, {'error': 'edition_conflict'})
        return super().do_GET()


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(('127.0.0.1', 0), AddressHandler) as server, sync_playwright() as p:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = p.chromium.launch(channel='chrome', headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        origin = f'http://127.0.0.1:{server.server_port}'
        page.goto(origin + '/#/atlas')
        field = page.get_by_role('searchbox', name='사업명, 지역, 주소 또는 PNU 검색', exact=True)
        expect(field).to_be_visible()
        section = page.get_by_role('region', name='Atlas', exact=True)
        address = page.get_by_role('region', name='주소·PNU 필지 검색')
        choices = address.get_by_role('list', name='도로명 주소 후보')
        status = address.get_by_role('status')
        submit = page.get_by_role('form', name='사업지·주소·PNU 통합 검색').get_by_role('button', name='검색', exact=True)
        cancel = address.get_by_role('button', name='주소 검색 닫기', exact=True)
        def search(query=ROAD):
            field.fill(query)
            submit.click()
        selected_details = section.locator('details.cv-parcel')
        def selected(pnu):
            return selected_details.get_by_text(pnu, exact=True)
        def unselected():
            expect(selected_details).to_have_count(0)
        next_page = address.get_by_role('button', name='다음 주소 후보')
        previous_page = address.get_by_role('button', name='이전 주소 후보')
        search('경기도 광명시 예시로 30')
        expect(address.get_by_text('주소 후보 전체 21건', exact=False)).to_be_visible()
        expect(choices.get_by_role('button')).to_have_count(20)
        assert not any('page=2' in request or 'pnu=' in request for request in AddressHandler.requests)
        AddressHandler.mode = 'page_failure'
        next_page.click()
        expect(status).to_contain_text('조회 실패')
        expect(choices.get_by_role('button')).to_have_count(20)
        AddressHandler.mode = ''
        next_page.click()
        expect(choices.get_by_role('button')).to_have_count(1)
        expect(next_page).to_be_disabled()
        previous_page.click()
        expect(choices.get_by_role('button')).to_have_count(20)
        next_page.click()
        expect(choices.get_by_role('button')).to_have_count(1)
        choices.get_by_role('button').click()
        expect(selected(RELATED)).to_have_count(1)
        section.get_by_role('button', name='선택 해제', exact=True).click()
        search('경기도 광명시 예시로 31')
        next_page.click()
        expect(status).to_contain_text('남은 주소 후보가 없습니다')
        expect(previous_page).to_be_enabled()
        initial_requests = len(AddressHandler.requests)
        search()
        expect(choices.get_by_role('button')).to_have_count(2)
        for button in choices.get_by_role('button').all():
            assert button.evaluate('(el) => el.scrollHeight <= el.clientHeight')
        assert not any('pnu=' in x for x in AddressHandler.requests[initial_requests:])
        unselected()
        section.scroll_into_view_if_needed()
        page.screenshot(path=str(output / 'fixture-candidates-1440.png'))
        choices.get_by_role('button').nth(1).click()
        expect(selected(RELATED)).to_have_count(1)
        expect(selected(GYEONGGI)).to_have_count(0)
        expect(section.get_by_text('1필지', exact=True)).to_be_visible()
        section.scroll_into_view_if_needed()
        page.screenshot(path=str(output / 'fixture-selected-1440.png'))
        search('경기도 광명시 예시로 19')
        expect(selected(GYEONGGI)).to_have_count(1)
        expect(choices).to_have_count(0)
        search()
        expect(choices).to_be_visible()
        cancel.click()
        expect(choices).to_have_count(0)
        expect(selected(RELATED)).to_have_count(1)
        expect(selected(GYEONGGI)).to_have_count(1)
        section.get_by_role('button', name='선택 해제', exact=True).click()
        unselected()
        # Late provider response after re-search.
        AddressHandler.entered.clear(); AddressHandler.release.clear()
        search('경기도 광명시 예시로 21')
        assert AddressHandler.entered.wait(5)
        search('경기도 광명시 예시로 25')
        expect(status).to_contain_text('0건')
        AddressHandler.release.set()
        page.wait_for_timeout(300)
        expect(choices).to_have_count(0)
        expect(status).to_contain_text('0건')
        # Late chosen-PNU response after cancel.
        search(); expect(choices).to_be_visible()
        AddressHandler.mode = 'delay'
        AddressHandler.entered.clear(); AddressHandler.release.clear()
        choices.get_by_role('button').first.click()
        assert AddressHandler.entered.wait(5)
        cancel.click()
        AddressHandler.release.set()
        page.wait_for_timeout(300)
        unselected(); expect(choices).to_have_count(0)
        AddressHandler.mode = ''
        # A second candidate supersedes the first even if its HTTP response is late.
        search(); expect(choices).to_be_visible()
        AddressHandler.mode = 'delay'
        AddressHandler.entered.clear(); AddressHandler.release.clear()
        choices.get_by_role('button').first.click()
        assert AddressHandler.entered.wait(5)
        choices.get_by_role('button').nth(1).click()
        expect(selected(RELATED)).to_have_count(1)
        AddressHandler.release.set()
        page.wait_for_timeout(300)
        expect(selected(RELATED)).to_have_count(1)
        expect(selected(GYEONGGI)).to_have_count(0)
        AddressHandler.mode = ''
        section.get_by_role('button', name='선택 해제', exact=True).click()
        for number, message in [(99, '조회 실패'), (98, '서비스 사용 불가'), (97, '호출 제한'), (96, '인증 실패'), (95, '선택 가능한 정확 후보가 없습니다'), (94, '선택 가능한 정확 후보가 없습니다'), (93, '인증 키 미설정')]:
            search(f'경기도 광명시 예시로 {number}')
            expect(status).to_contain_text(message)
            unselected()
            if number in (95, 94):
                expect(choices.get_by_role('button')).to_be_disabled()
        for mode, message in [('inventory', '현재 지적 자료가 연결되지 않아'), ('stale', '판본 불일치')]:
            if mode == 'stale':
                # Exercise the provider conflict with a fresh parcel detail cache.
                page.reload()
                expect(field).to_be_visible()
            AddressHandler.mode = mode
            search(); expect(choices).to_be_visible()
            choices.get_by_role('button').first.click()
            expect(status).to_contain_text(message)
            unselected()
            if mode == 'stale':
                section.scroll_into_view_if_needed()
                page.screenshot(path=str(output / 'fixture-stale-1440.png'))
        # Retry the retained choice after the server becomes available.
        AddressHandler.mode = ''
        choices.get_by_role('button').first.focus()
        page.keyboard.press('Enter')
        expect(selected(GYEONGGI)).to_have_count(1)
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert not errors, errors
        (output / 'summary.json').write_text(json.dumps({'evidence': 'synthetic HTTP + built React, not Live', 'viewport': [1440,1000], 'passed': ['21 results and no prefetch or early selection', 'page retry', 'previous and next', 'later-page PNU selection', 'page exhaustion', 'multiple explicit selection', 'unique automatic selection', 'PNU selection isolation', 'cancel', 're-search stale response', 'cancel stale PNU', 'candidate race', 'zero', 'provider failure', '429', '403', 'missing PNU', 'different road', 'missing credentials', 'inventory 503', 'edition 409', 'retry keyboard', 'multiline candidate layout'], 'page_errors': errors, 'atlas_requests': AddressHandler.requests}, ensure_ascii=False, indent=2), encoding='utf-8')
        browser.close()
        server.shutdown()
        print('PASS Atlas address selection: 23 browser checks; synthetic HTTP, 1440px; no page errors')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=Path('.test-tmp/atlas-address'))
    run(parser.parse_args().output)
