"""1440px P32-FS desktop workflow on a retained market snapshot.

X1 uses the normal assumed-session path; market observations come from the
separately configured local snapshot. Browser follow-up requests are recorded.
"""
import argparse
from fractions import Fraction
from statistics import median
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import Error, expect, sync_playwright
from services.review_ui.server import Handler


def independent_actual_sample(snapshot, excluded=()):
    """Independent arithmetic for the captured May–October Gocheok 1 km cohort."""
    rows = snapshot['gocheok4']['_observations']['rows']
    district_scope = set(snapshot['gocheok4']['_observations']['districts_by_radius']['1000'])
    prices = [Fraction(price) for when, district, area, price, built, reb_id, _, meters in rows
              if district in district_scope and '2026-05-01' <= when <= '2026-10-31'
              and 59 <= Fraction(area) <= 85 and built >= 2000
              and reb_id and reb_id not in excluded and meters is not None and meters <= 1000]
    return len(prices), round(median(prices))


def workflow(page, origin, output, snapshot):
    page.set_default_timeout(10000)
    errors = []
    mutations = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(origin + '/#/finance')
    with page.expect_response('**/api/x1/sessions') as opening:
        page.get_by_role('button', name='가정 분석 열기', exact=True).click()
    assert opening.value.status == 201
    baseline = opening.value.json()
    page.on('request', lambda req: mutations.append(req.url)
            if '/api/x1/' in req.url and req.method in ('POST', 'PUT', 'PATCH', 'DELETE') else None)
    page.get_by_test_id('market-open-finance').click()
    panel = page.get_by_test_id('market-panel')
    expect(panel).to_be_visible()
    panel.get_by_test_id('market-reference-mode').click()
    panel.get_by_test_id('market-reference-site').select_option('gocheok4')
    summary = panel.get_by_test_id('market-summary')
    expect(summary).to_be_visible()
    expect(panel.get_by_test_id('market-adoption')).to_have_count(0)
    expect(panel.get_by_text('현재 사업수지에는 반영되지 않습니다.', exact=False)).to_be_visible()
    expect(panel.get_by_label('거래 기간')).to_have_value('12')

    with page.expect_response(lambda response: 'market-evidence' in response.url
                              and 'months=6' in response.url) as changed:
        panel.get_by_label('거래 기간').select_option('6')
        panel.get_by_test_id('market-filter-submit').click()
    assert changed.value.ok, changed.value.text()
    six = changed.value.json()['analysis']
    assert six['filters']['months'] == 6
    expected_count, expected_median = independent_actual_sample(snapshot)
    assert six['summary']['transaction_count'] == expected_count
    assert six['summary']['transaction_weighted_krw_per_exclusive_m2']['median'] == expected_median
    expect(panel.get_by_test_id('market-comparable-toggle')).to_have_count(0)
    panel.get_by_role('button', name='가격 집계에 포함할 단지 설정').click()
    toggle = panel.get_by_test_id('market-comparable-toggle').first
    expect(toggle).to_be_visible()
    with page.expect_response(lambda response: 'market-evidence' in response.url
                              and 'exclude=' in response.url) as excluded:
        toggle.select_option('exclude')
    assert excluded.value.ok, excluded.value.text()
    filtered = excluded.value.json()['analysis']
    expected_count, expected_median = independent_actual_sample(snapshot, filtered['filters']['exclude'])
    assert 0 < expected_count < six['summary']['transaction_count']
    assert filtered['summary']['transaction_count'] == expected_count
    assert filtered['summary']['transaction_weighted_krw_per_exclusive_m2']['median'] == expected_median
    assert page.evaluate('innerWidth') == 1440
    panel.evaluate('(dialog) => { dialog.scrollTop = 0; }')
    panel.screenshot(path=output / 'p32-reference.png')
    selector = panel.get_by_test_id('market-reference-site')
    held = []
    pattern = '**/api/p32/market-evidence?*site=yeouido_sibeom*'
    page.route(pattern, lambda route: held.append(route), times=1)
    with page.expect_request(lambda request: 'site=yeouido_sibeom' in request.url):
        selector.select_option('yeouido_sibeom')
    selector.select_option('gocheok4')
    expect(summary).to_contain_text('고척')
    if held:
        try:
            held[0].fulfill(status=503, json={'error': 'market_snapshot_unavailable'})
        except Error:
            # The old response may already be aborted by the browser.
            pass
    expect(summary).to_contain_text('고척')
    expect(panel.get_by_role('alert')).to_have_count(0)
    panel.get_by_test_id('market-return').click()
    expect(panel).not_to_be_visible()
    assert page.url.endswith('/#/finance')
    current = page.request.get(f"{origin}/api/x1/sessions/{baseline['session_id']}").json()
    assert current['view']['request'] == baseline['view']['request']
    assert current['event_version'] == baseline['event_version']
    assert not mutations, mutations
    page.evaluate("location.hash = '#/atlas'")
    page.get_by_text('자료 조회 및 원천 설정', exact=True).click()
    page.get_by_label('원천 조회 모드').select_option('mock')
    page.get_by_role('button', name='자료 조회 / 다시 조회', exact=True).click()
    inspector = page.get_by_role('complementary', name='선택한 사업지 상세')
    expect(inspector).to_be_visible()
    inspector.get_by_role('button', name='시장 근거', exact=True).click()
    expect(panel).to_be_visible()
    panel.get_by_test_id('market-return').click()
    expect(panel).not_to_be_visible()
    assert '/atlas' in page.url
    page.get_by_role('checkbox', name='원천은 사업지 식별과 근거로만 씁니다', exact=False).check()
    page.get_by_role('button', name='이 사업지로 Plan·Finance 연결', exact=True).click()
    market_tab = page.get_by_test_id('market-open-screening')
    market_tab.click()
    expect(panel).to_be_visible()
    market_tab.press('ArrowLeft')
    expect(page.get_by_role('tab', name='자료 상태')).to_be_focused()
    expect(panel).not_to_be_visible()
    assert page.url.endswith('/#/screening')
    assert not errors, errors
    return {'viewport_px': 1440, 'reference_site': 'gocheok4', 'default_months': 12,
            'period_and_exclusion_filter': True, 'adoption_disabled': True,
            'finance_round_trip_unchanged': True, 'superseded_response_discarded': True,
            'atlas_and_screening_return': True, 'no_page_errors': True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if not args.snapshot.is_file():
        raise ValueError('a prepared market snapshot is required')
    sites = json.loads(args.snapshot.read_text(encoding='utf8'))['sites']
    with patch.dict('os.environ', {'P32_MARKET_SNAPSHOT': str(args.snapshot.resolve())}):
        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with sync_playwright() as play:
                    browser = play.chromium.launch(channel='chrome')
                    page = browser.new_page(viewport={'width': 1440, 'height': 1000})
                    result = workflow(page, f'http://127.0.0.1:{server.server_port}', args.output, sites)
                    browser.close()
            finally:
                server.shutdown()
                thread.join()
    (args.output / 'browser.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf8')
    print(result)


if __name__ == '__main__':
    main()
