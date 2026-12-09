"""Production-build Chrome acceptance for the current Atlas candidate screen (reduced scope, #247).

Runs in the explicit `file` source mode with deterministic synthetic inputs only (a synthetic market snapshot file).
In this mode the server has no catalog and no registered-project evidence: the registered project 고척4 is listed from
the recorded file registry, `/api/review/project-source` answers 404 and `/api/atlas/catalog` answers 503. The test checks
that the screen reports exactly that and never offers to start a review without evidence.

Not covered here (needs a PostgreSQL/PostGIS database with approved source data, never available to routine CI):
the registered-project evidence flow (project-source, session creation from a catalog candidate, spatial/finance/decision
stages for 고척4·신당10). Those server contracts stay covered by `tests/test_review_ui.py` and related pytest modules.
"""
import argparse
import os
import re
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from services.market_intelligence.analysis import OBS_FIELDS
from services.market_intelligence.snapshot import write_snapshot
from services.review_ui.server import create_server


def run(page, directory):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    detail = page.get_by_role('region', name='사업지 상세')
    market = page.get_by_test_id('market-panel')
    compare = page.get_by_role('checkbox', name='고척4 비교 선택')

    def candidate(name):
        page.get_by_role('button', name=re.compile(f'^{name}')).first.click()

    # 서버 응답 그대로: 파일 모드에는 카탈로그와 검토 근거가 없으므로 위치가 확인된 사업지만 목록에 나온다.
    expect(page.get_by_role('button', name=re.compile('^고척4'))).to_have_count(1)
    expect(page.get_by_text('사업지 카탈로그를 불러오지 못해 지도 위치가 확인된 사업지만 표시합니다.')).to_be_visible()
    expect(page.get_by_role('button', name='다시 조회', exact=True)).to_be_visible()
    removed = ['합성 예시 및 상태 시험', '자료 조회 및 원천 설정', '행정구 참고 지도',
               '문의용 자료 번호', '문의용 계산 설정 보기', '독립 검토에 사업지를 연결하는 방법',
               '공식 사업 식별 미확인', '3D 미표시', '데이터·권리 미확인']
    for label in removed:
        expect(page.get_by_text(label, exact=True)).to_have_count(0)
    page.screenshot(path=directory / 'after-atlas-product.png', full_page=True)

    # 비교 선택은 상세 열기·닫기 전후로 유지되고 같은 사업지의 중복 행을 만들지 않는다(#328).
    compare.check()
    expect(page.get_by_role('button', name='사업지 비교 (1)')).to_be_visible()

    # 검토 자료 조회가 실패하면 연결 버튼 없이 실패를 알리고, 다시 조회하면 서버의 실제 응답(404)을 반영한다.
    page.route('**/api/review/project-source?*',
               lambda route: route.fulfill(status=503, json={'error': 'project_evidence_unavailable'}), times=1)
    candidate('고척4')
    expect(detail.get_by_role('heading', name='고척4')).to_be_visible()
    expect(detail).to_contain_text('사업지 검토 자료를 불러오지 못했습니다.')
    expect(detail.get_by_role('button', name='이 사업지 검토 시작')).to_have_count(0)
    page.screenshot(path=directory / 'after-atlas-failed.png')
    detail.get_by_role('button', name='검토 자료 다시 조회').click()
    expect(detail).to_contain_text('검토 입력 미연결 · 카탈로그 기록과 필지 근거를 열람할 수 있습니다.')
    expect(detail.get_by_role('button', name='이 사업지 검토 시작')).to_have_count(0)
    expect(detail.get_by_role('button', name='이 사업지로 검토 변경')).to_have_count(0)
    expect(detail).to_contain_text('구로구')
    expect(detail).to_contain_text('주택정비형 재개발')
    page.screenshot(path=directory / 'after-atlas-detail.png')

    # 시장 분석 패널: 합성 시장 자료 파일이 있어도 자동 채택 없이 열람만 되고, 닫으면 상세로 돌아온다.
    detail.get_by_role('button', name='시장 분석', exact=True).click()
    expect(market).to_be_visible()
    expect(market).to_contain_text('고척4')
    expect(market.get_by_test_id('market-adoption')).to_have_count(0)
    page.screenshot(path=directory / 'after-market.png')
    market.get_by_role('button', name='검토 화면으로 돌아가기').click()
    expect(market).to_have_count(0)
    expect(detail.get_by_role('heading', name='고척4')).to_be_visible()

    detail.get_by_role('button', name='상세 닫기').click()
    expect(detail).to_have_count(0)
    expect(compare).to_be_checked()
    expect(page.get_by_role('button', name='사업지 비교 (1)')).to_be_visible()
    assert not errors, errors


def legacy_restore(page, origin):
    source = page.request.get(origin + '/api/review/source?case=recorded').json()['response']
    site_id = source['records'][0]['site_id']
    legacy = page.request.post(origin + '/api/review/sessions', data={
        'source_case': 'recorded', 'source_snapshot': source['snapshot_id'], 'site_id': site_id,
        'use_fallback': False, 'confirm_assumptions': True,
    })
    assert legacy.status == 201, legacy.text()
    reply = legacy.json()
    legacy_input = reply['view']['request']
    page.goto(origin + '/#/finance')
    page.evaluate("draft => sessionStorage.setItem('urban-review-react-context', JSON.stringify(draft))", {
        'version': 'review-ui-1', 'case': 'gocheok_hold', 'entryMode': 'candidate',
        'baseline': legacy_input, 'alternative': legacy_input, 'sourceSelection': reply['source_selection'],
        'sourceSnapshot': source['snapshot_id'], 'decision': 'hold', 'note': '과거 가정 검토',
    })
    page.reload()
    with page.expect_response(lambda response: response.url.endswith('/commands') and
                              '"operation":"restore"' in (response.request.post_data or '')) as restored:
        page.get_by_role('button', name='이어서 검토하기').click()
    assert restored.value.status == 200, restored.value.text()
    view = restored.value.json()['view']
    # 복원은 저장된 입력의 근거 상태를 그대로 보존하고 관측값으로 승격하지 않는다.
    assert view['request']['plan']['evidence_status'] == legacy_input['plan']['evidence_status'] != 'observed'
    assert view['request']['scenario']['price_rows'] == legacy_input['scenario']['price_rows']
    assert view['mapping']['site_id'] == site_id and view['snapshot_id'] == source['snapshot_id']
    assert 'project_review' not in view['source']
    expect(page.locator('#message')).to_contain_text('복원 완료')
    page.get_by_role('link', name='판단 보고서', exact=True).click()
    expect(page.get_by_role('textbox', name='판단 메모', exact=True)).to_have_value('과거 가정 검토')


def market_fixture(path):
    sites = {}
    for key, name, official, district in (
        ('gocheok4', '고척4', '530900000056X73', '11530'),
        ('sindang10', '신당10', '140900000749O48', '11140'),
    ):
        sites[key] = {
            'site': {'key': key, 'names': [name], 'official_ref': ['seoul_cleanup', official], 'sources': []},
            'indicators': {'resale_market': {'state': 'observed'}},
            'finance': {'status': 'evidence_only', 'automatic_application': False},
            '_observations': {
                'fields': list(OBS_FIELDS), 'district': district, 'contract_end': '2026-10-31', 'has_anchor': True,
                'rows': [['2026-10-01', district, '60', '1200000', 2010, 'test-A', 'test-A', 700]],
                'complex_names': {'test-A': '시험 비교 단지 A'},
                'district_months': {district: ['202511', '202512', *[f'2026{m:02d}' for m in range(1, 11)]]},
                'districts_by_radius': {'1000': [district]},
            },
        }
    write_snapshot(path, {'schema_version': 1, 'sites': sites})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    parser.add_argument('--market-file', type=Path)
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    if not args.market_file:
        args.market_file = args.directory / 'synthetic-market.json'
        market_fixture(args.market_file)
    # 합성 자료 시험이므로 file 모드를 명시한다(#247). 제품 서버의 기본은 postgres다.
    os.environ['URF_SOURCE_GEO_MODE'] = 'file'
    os.environ['URF_ENABLE_SOURCE_FIXTURES'] = '1'
    os.environ['P32_MARKET_SNAPSHOT'] = str(args.market_file.resolve(strict=True))
    server = create_server('127.0.0.1', 0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as playwright:
            chrome = playwright.chromium.launch(channel='chrome')
            page = chrome.new_page(viewport={'width': 1440, 'height': 1100})
            origin = f'http://127.0.0.1:{server.server_port}'
            page.goto(origin + '/#/atlas')
            run(page, args.directory)
            legacy_restore(chrome.new_page(viewport={'width': 1440, 'height': 1100}), origin)
            print(f'Chrome {chrome.version} · 1440×1100 · file · PASS')
            chrome.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(3)


if __name__ == '__main__':
    main()
