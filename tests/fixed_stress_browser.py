"""1440px offline fixed-stress browser acceptance using explicit synthetic inputs."""
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
import importlib
import json
from unittest.mock import patch
import services.x1_consumer.fixed_stress as stress

from playwright.sync_api import sync_playwright, expect
from services.review_ui.server import Handler
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.finance_input import fixture_scope
from services.x1_consumer.pipeline import Pipeline
from services.x1_consumer.sessions import SessionStore
from services.x1_consumer.api import decimal_json

cases = importlib.import_module('experiments.finance-combined-stress.cases')
oracle = importlib.import_module('experiments.finance-combined-stress.oracle')
output = Path('tmp/fixed-stress-acceptance')
output.mkdir(parents=True, exist_ok=True)
current_case = {'name': 'mixed_shared'}


def factory(_):
    template = build_pipeline()
    name = current_case['name']
    case = next(item for item in cases.all_cases() if item.name == ('mixed_shared' if name in ('partial', 'large') else name))
    request = case.request
    if name == 'partial':
        request['budget']['coverage'] = 'partial'
    if name == 'large':
        request['scenario']['construction_rate_krw_m2'] = None
        request['p33_construction_total'] = dict(value=9000000000000000, unit='KRW', status='assumed',
            note='synthetic large-value test', as_of='2026-11-28')
    request['semantic_scope'] = fixture_scope(request)
    mapping = dict(template.mapping, plan_site_id=request['plan']['site_id'])
    screening_mapping = dict(template.screening_mapping, plan_site_id=request['plan']['site_id'],
                             plan_version=request['plan']['version'])
    instance = Pipeline(template.response, request, mapping, template.screening_service)
    instance.attach_screening(instance.revision, template.screening_input, template.rule_id, screening_mapping)
    assert instance.accept(Pipeline.execute(instance.begin(), instance.screening_service))
    return instance


def main():
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        server.sessions = SessionStore(factory)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as play:
                browser = play.chromium.launch(channel='chrome')
                page = browser.new_page(viewport={'width': 1440, 'height': 900})
                page.set_default_timeout(10000)
                errors = []
                requests = []
                page.on('request', lambda request: requests.append(request.url) if request.url.endswith('/fixed-stress') else None)
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.goto(f'http://127.0.0.1:{server.server_port}/#/finance')
                with page.expect_response('**/api/x1/sessions') as opened:
                    page.get_by_role('button', name='가정 분석 열기', exact=True).click()
                origin = opened.value.json()
                panel = page.locator('#finance-scenario')
                expect(panel.get_by_text('기준 Run', exact=False)).not_to_contain_text('확인 중')
                panel.get_by_label('일반분양', exact=False).check()
                panel.get_by_label('상가', exact=False).check()
                panel.get_by_label('기존 시작월').nth(0).fill('2026-11')
                panel.get_by_label('기존 시작월').nth(1).fill('2026-11')
                panel.get_by_label('조합원·임대·기타 수입은 지연되지 않음을 확인합니다.').check()
                panel.get_by_label('대출·상환·출자 등 자금 일정은 고정됨을 확인합니다.').check()
                with page.expect_response('**/fixed-stress') as response:
                    panel.get_by_role('button', name='스트레스 계산', exact=True).click()
                data = response.value.json()
                assert data['result']['state'] == 'calculated', data
                expect(panel.get_by_text(data['result']['run_id'], exact=False)).to_be_visible()
                independent = oracle.expected(cases.synthetic(), '29000', ('general_sale', 'commercial'), True, True)
                for key in ('revenue', 'direct_construction', 'cost_before_finance', 'project_profit',
                            'finance_cost', 'maximum_cash_deficit', 'peak_debt_before_repayment', 'closing_cash'):
                    assert data['result']['stress'][key] == str(independent['metrics'][key])
                expect(panel.get_by_role('row', name='최대 월말 부족액')).to_contain_text('966원')
                panel.get_by_text('월별 원장과 수납 배분', exact=True).click()
                expect(panel.get_by_role('columnheader', name='스트레스 상환')).to_be_visible()
                scroll = panel.get_by_role('region', name='월별 현금흐름 가로 스크롤')
                assert scroll.get_attribute('tabindex') == '0'
                scroll.focus()
                assert scroll.evaluate('(element) => document.activeElement === element')
                expect(panel.get_by_role('columnheader', name='만기 미상환')).to_be_visible()
                panel.screenshot(path=output/'finance.png')
                panel.get_by_label('상가', exact=False).uncheck()
                expect(panel.get_by_text('입력 중인 가정이 마지막 계산과 다릅니다.', exact=False)).to_be_visible()
                panel.get_by_label('상가', exact=False).check()
                panel.get_by_label('기존 시작월').nth(1).fill('2026-11')
                page.get_by_text('판단 보고서', exact=True).click()
                decision = page.locator('section[aria-labelledby="dc-result"]')
                expect(decision.get_by_text(data['result']['run_id'], exact=False)).to_be_visible()
                expect(decision.get_by_role('row', name='최대 월말 부족액').last).to_contain_text('966원')
                decision.screenshot(path=output/'decision.png')
                page.get_by_text('사업수지·자금', exact=True).click()
                expect(panel.get_by_text(data['result']['run_id'], exact=False)).to_be_visible()
                assert len(requests) == 1
                retained = server.sessions.get(origin['session_id'])
                assert retained['event_version'] == origin['event_version']
                assert json.loads(json.dumps(retained['view'], default=decimal_json)) == origin['view']
                assert page.evaluate('innerWidth') == 1440
                page.get_by_text('기간·월별 차입·상환 가정 수정', exact=True).click()
                cash = page.get_by_label('시작 현금 (원)', exact=True)
                cash.fill('11')
                expect(page.get_by_text('입력이 바뀌었습니다.', exact=False)).to_be_visible()
                expect(page.get_by_text(data['result']['run_id'], exact=False)).to_have_count(0)
                page.get_by_label('변경 기간에도 기존 수입 분류', exact=False).check()
                with page.expect_response('**/commands') as edit:
                    page.get_by_role('button', name='기간·금융 가정 적용 · 이전 결과 숨기기').click()
                assert edit.value.json()['view']['calculation_state'] == 'stale'
                with page.expect_response('**/commands') as undo:
                    page.locator('section[aria-labelledby=finance-inputs]').get_by_role('button', name='되돌리기', exact=True).last.click()
                assert undo.value.json()['view']['calculation_state'] == 'stale'
                with page.expect_response('**/commands'):
                    page.get_by_role('button', name='재계산', exact=True).click()
                expect(panel.get_by_label('일반분양', exact=False)).not_to_be_checked()
                expect(panel.get_by_label('대출·상환·출자 등 자금 일정은 고정됨을 확인합니다.')).not_to_be_checked()
                expect(page.get_by_text(data['result']['run_id'], exact=False)).to_have_count(0)
                page.get_by_text('업무 홈', exact=True).click()
                page.get_by_role('button', name='제안 목록 열기', exact=True).click()
                page.get_by_label('제안 이름').fill('독립 검증 제안')
                page.get_by_role('button', name='화면에 제안 추가').click()
                page.get_by_role('button', name='독립 검증 제안').click()
                page.get_by_role('button', name='이 제안으로 재개').click()
                expect(page.get_by_text(data['result']['run_id'], exact=False)).to_have_count(0)
                with page.expect_response('**/api/x1/sessions'):
                    page.get_by_role('button', name='가정 분석 열기').click()
                expect(panel.get_by_label('일반분양', exact=False)).not_to_be_checked()
                expect(panel.get_by_label('대출·상환·출자 등 자금 일정은 고정됨을 확인합니다.')).not_to_be_checked()
                assert not errors, errors
                (output/'results.json').write_text(json.dumps({
                    'viewport': 1440, 'fixture': 'synthetic 6 month explicit tail', 'baseline': data['baseline'],
                    'run_id': data['result']['run_id'], 'metrics': data['result']['stress'],
                    'screenshots': ['finance.png', 'decision.png'], 'page_errors': errors,
                }, indent=2), encoding='utf8')
                outcomes = {}
                for name, streams, expected in (
                    ('overflow_mixed', ('general_sale', 'commercial'), 'receipt_horizon_overflow'),
                    ('mixed_shared', ('general_sale',), 'shared_weights_cannot_isolate_stream'),
                    ('rate_precision_exponent', ('general_sale',), 'rate_precision_unrepresentable'),
                    ('no_sales', ('general_sale',), 'no_eligible_sales_cash'),
                    ('partial', ('general_sale', 'commercial'), 'calculated'),
                    ('large', ('general_sale', 'commercial'), 'calculated'),
                    ('gocheok_p33_aligned_tail', ('general_sale',), 'calculated'),
                    ('sindang_p33_aligned_tail', ('general_sale',), 'calculated'),
                ):
                    current_case['name'] = name
                    candidate = browser.new_page(viewport={'width': 1440, 'height': 900})
                    candidate.set_default_timeout(10000)
                    candidate.on('pageerror', lambda error: errors.append(str(error)))
                    candidate.goto(f'http://127.0.0.1:{server.server_port}/#/finance')
                    candidate.get_by_role('button', name='가정 분석 열기', exact=True).click()
                    area = candidate.locator('#finance-scenario')
                    for stream in streams:
                        area.get_by_label('일반분양' if stream == 'general_sale' else '상가', exact=False).check()
                    start = (next(item for item in cases.all_cases() if item.name == name).request['scenario']['periods'][0]
                             if name.endswith('_aligned_tail') else '2026-11')
                    for item in area.get_by_label('기존 시작월').all():
                        item.fill(start)
                    area.get_by_label('조합원·임대·기타 수입은 지연되지 않음을 확인합니다.').check()
                    area.get_by_label('대출·상환·출자 등 자금 일정은 고정됨을 확인합니다.').check()
                    with candidate.expect_response('**/fixed-stress') as result:
                        area.get_by_role('button', name='스트레스 계산', exact=True).click()
                    envelope = result.value.json()
                    reply = envelope['result']
                    assert reply.get('reason') == expected or reply.get('state') == expected, (name, reply)
                    explanations = {
                        'receipt_horizon_overflow': '지연된 수납이 분석기간을 벗어납니다',
                        'shared_weights_cannot_isolate_stream': '일부만 지연하는 일정은 현재 지원하지 않습니다',
                        'rate_precision_unrepresentable': '현재 정밀도로 표현할 수 없습니다',
                        'no_eligible_sales_cash': '지연할 판매 수납이 없습니다',
                    }
                    if expected in explanations:
                        expect(area.get_by_text(explanations[expected], exact=False)).to_be_visible()
                        expect(area.get_by_text('결과 ID', exact=False)).to_have_count(0)
                    if name.endswith('_aligned_tail'):
                        site_case = next(item for item in cases.all_cases() if item.name == name)
                        expected_site = oracle.expected(site_case.request, site_case.area, site_case.linked, True, True)
                        assert reply['stress']['project_profit'] == str(expected_site['metrics']['project_profit'])
                        assert reply['stress']['maximum_cash_deficit'] == str(expected_site['metrics']['maximum_cash_deficit'])
                    if name == 'partial':
                        expect(area.get_by_text('부분 회계 범위로 전체 사업이익은 미산정입니다.')).to_be_visible()
                    if name == 'large':
                        expect(area.get_by_role('row', name='직접 공사비')).to_contain_text('9,900,000,000,000,000원')
                        area.screenshot(path=output/'large.png')
                    if name == 'overflow_mixed':
                        expect(area.get_by_text('일반분양 · 2027-04 · 600원')).to_be_visible()
                        area.screenshot(path=output/'overflow.png')
                    outcomes[name + '-' + expected] = dict(
                        state=reply['state'], reason=reply.get('reason'), baseline_run_id=envelope['baseline']['run_id'],
                        input_hash=envelope['baseline']['run']['binding']['input_hash'],
                        result_id=reply.get('run_id'), sales_start=start,
                        screenshot={'large': 'large.png', 'overflow_mixed': 'overflow.png'}.get(name))
                    candidate.close()
                current_case['name'] = 'mixed_shared'
                pending_page = browser.new_page(viewport={'width': 1440, 'height': 900})
                pending_page.set_default_timeout(10000)
                pending_page.on('pageerror', lambda error: errors.append(str(error)))
                pending_page.goto(f'http://127.0.0.1:{server.server_port}/#/finance')
                pending_page.get_by_role('button', name='가정 분석 열기', exact=True).click()
                pending_panel = pending_page.locator('#finance-scenario')
                pending_panel.get_by_label('일반분양', exact=False).check()
                pending_panel.get_by_label('상가', exact=False).check()
                for item in pending_panel.get_by_label('기존 시작월').all():
                    item.fill('2026-11')
                pending_panel.get_by_label('조합원·임대·기타 수입은 지연되지 않음을 확인합니다.').check()
                pending_panel.get_by_label('대출·상환·출자 등 자금 일정은 고정됨을 확인합니다.').check()
                entered, released = Event(), Event()
                original = stress.run
                operations = []
                pending_page.on('request', lambda req: operations.append(req.post_data_json['operation_id'])
                                if req.url.endswith('/fixed-stress') else None)
                def delay(*args):
                    entered.set()
                    assert released.wait(8)
                    return original(*args)
                with patch.object(stress, 'run', delay):
                    try:
                        pending_panel.get_by_role('button', name='스트레스 계산', exact=True).click()
                        assert entered.wait(3)
                        expect(pending_panel.get_by_role('button', name='스트레스 계산')).to_be_disabled()
                        with pending_page.expect_response('**/fixed-stress') as pending_reply:
                            pending_panel.get_by_role('button', name='진행 중인 계산 확인').click()
                        assert pending_reply.value.json()['result']['state'] == 'calculating'
                        assert len(operations) == 2 and operations[0] == operations[1]
                    finally:
                        released.set()
                expect(pending_panel.get_by_text('결과 ID', exact=False)).to_be_visible()
                def fail(*args):
                    raise RuntimeError('synthetic failure')
                with patch.object(stress, 'run', fail):
                    with pending_page.expect_response('**/fixed-stress') as failure:
                        pending_panel.get_by_role('button', name='스트레스 계산', exact=True).click()
                    assert failure.value.json()['result']['state'] == 'error'
                    expect(pending_panel.get_by_text('계산에 실패했습니다.', exact=False)).to_be_visible()
                with pending_page.expect_response('**/fixed-stress') as recovery:
                    pending_panel.get_by_role('button', name='스트레스 계산', exact=True).click()
                assert recovery.value.json()['result']['state'] == 'calculated'
                assert operations[-1] != operations[-2]
                entered2, released2 = Event(), Event()
                def delayed_after_edit(*args):
                    entered2.set()
                    assert released2.wait(8)
                    return original(*args)
                with patch.object(stress, 'run', delayed_after_edit):
                    try:
                        pending_panel.get_by_role('button', name='스트레스 계산', exact=True).click()
                        assert entered2.wait(3)
                        pending_page.get_by_text('기간·월별 차입·상환 가정 수정', exact=True).click()
                        pending_page.get_by_label('시작 현금 (원)', exact=True).fill('11')
                        expect(pending_page.get_by_text('입력이 바뀌었습니다.', exact=False)).to_be_visible()
                        expect(pending_page.get_by_text('결과 ID', exact=False)).to_have_count(0)
                    finally:
                        released2.set()
                pending_page.wait_for_timeout(500)
                expect(pending_page.get_by_text('결과 ID', exact=False)).to_have_count(0)
                pending_page.close()
                outcomes['late_after_draft_edit'] = 'hidden'
                assert not errors, errors
                outcomes['navigation_without_recalculation'] = 'one request'
                outcomes['edit_undo_new_run_reset'] = 'passed'
                outcomes['project_switch_reset'] = 'passed'
                outcomes['keyboard_scroll_focus'] = 'passed'
                outcomes['pending_replay'] = 'same operation'
                outcomes['error_recovery'] = 'new operation'
                saved = json.loads((output/'results.json').read_text(encoding='utf8'))
                saved['cases'] = outcomes
                (output/'results.json').write_text(json.dumps(saved, indent=2), encoding='utf8')
                browser.close()
        finally:
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    main()
