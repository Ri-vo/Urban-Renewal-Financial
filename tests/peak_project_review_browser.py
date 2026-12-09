"""현재 Atlas 핵심 시나리오의 Chrome 인수 시험 (#247, 정책 P4: 시험 내부 합성 데이터 주입).

서버는 명시적 `file` 모드로 시험 프로세스 안에서 뜬다. 등록 사업지의 검토 근거(카탈로그 연결·검토 패킷)는
PostgreSQL에만 있으므로, 시험이 서버의 조회 계층(`services.review_ui.project_review`가 쓰는
`database_mode`·`connection`·`reviewed_site_backlinks`·`project_evidence`)에 합성 레코드를 끼워 넣는다.
`tests/test_finance_data_integration.py`·`tests/test_project_catalog_backlink_238.py`와 같은 이음매다.
합성 자료는 이 파일 안에만 있고 제품 런타임 경로는 건드리지 않는다. 주입 전후에는 제품 서버가
합성 사업지 근거를 공급하지 않음(404)을 같은 시험에서 확인한다.

범위
1. 주입 없음(file 모드 실응답): 목록, 카탈로그 미연결 안내, 비교 선택, 검토 자료 조회 실패·재조회(404), 시장 분석.
2. 합성 레코드 주입: 등록 사업지 선택 → 근거 표시 → 세션 생성 → 자료 확인 → 물량 → 금융 입력·재산정
   (`blocked_missing_inputs`와 미산정 사유) → 판단 저장 → 비교 선택 유지 → 새로고침 뒤 저장 초안 복원.
3. 과거 형식 저장 초안 복원(`legacy_restore`, 보존 기록만 사용).

합성 자료의 한계
- 등록 후보 행(고척4의 이름·관할·유형·단계)은 보존 파일 등록부의 실제 응답이다. 그 행에 붙인 검토 근거
  (고시·공고·세대수·면적·가격)는 전부 합성이며, 실제 고척4 수치로 오인되지 않도록 등록부와 다른 값을 쓴다.
- 조회 계층의 함수 경계에서 끼우므로 SQL·판본 범위·패킷 해시 검증은 지나지 않는다(그 검증은 DSN이 필요한
  `tests/test_redevelopment_postgres.py`·`tests/test_review_ui.py`의 PostgreSQL 시험이 맡는다).
- `/api/atlas/catalog`는 처리기가 프로세스 전역 `database_mode()`로 파일 모드를 막아(`server.py`의 카탈로그 분기)
  같은 방식으로 열 수 없다. 전역 모드를 바꾸면 등록부·필지·식별 조회까지 PostgreSQL을 찾게 되므로
  이 시험은 카탈로그 503 안내(실응답)만 확인하고 카탈로그 목록 행 자체는 다루지 않는다.
- 운영 PostgreSQL/PostGIS 실측을 대신하지 않는다(#425).
"""
import argparse
import os
import re
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from urllib.parse import urlencode

from playwright.sync_api import expect, sync_playwright

from services.data_adapter.service import digest
from services.market_intelligence.analysis import OBS_FIELDS
from services.market_intelligence.snapshot import write_snapshot
from services.review_ui import project_review
from services.review_ui.server import create_server
from services.review_ui.sources import inspect
from services.source_geo.redevelopment_ingest import fact, notice_summary
from services.source_geo.redevelopment_seed import observation

# --- 합성 레코드 -----------------------------------------------------------------------------------------------
# 판본·문서 해시는 아래 문자열의 SHA-256이다. 실재하는 판본·문서가 아니며 주소는 예약 도메인(.example)이다.
EDITION = 'molit:15160169:' + sha256('peak_project_review_browser 합성 카탈로그 판본'.encode()).hexdigest()
CATALOG_ID = EDITION + ':2'
OFFICIAL = 'SYNTHETIC-0001'
IDENTITY_URL = 'https://synthetic.example/projects/' + OFFICIAL
NOTICE = '합성시험 고시 제2026-1호'
NOTICE_DAY = '2026-01-15'
NOTICE_URL = 'https://synthetic.example/notices/2026-1'
NOTICE_SHA = sha256(NOTICE.encode()).hexdigest()
SALE = '합성시험 입주자모집공고'
SALE_DAY = '2026-03-02'
SALE_URL = 'https://synthetic.example/sale/2026-03'
SALE_SHA = sha256(SALE.encode()).hexdigest()
# 산술을 눈으로 검산할 수 있게 고른 값: 일반분양 200 + 임대 50 + 조합원·보류지 150 = 전체 400세대.
UNITS = dict(total=400, general_sale=200, rental=50, member=150)
AREAS = dict(site='10000.00', footprint='2500.00', gross='40000.00')
# (주택형, 세대수, 전용·공용·공급·기타공용·계약 면적, 분양가). 세대수 합 120 + 80 = 일반분양 200.
TYPES = (('59A', 120, ('59.00', '21.00', '80.00', '40.00', '120.00'), 800_000_000),
         ('84A', 80, ('84.00', '26.00', '110.00', '60.00', '170.00'), 1_100_000_000))
REVENUE = 184_000_000_000        # 120 × 800,000,000 + 80 × 1,100,000,000
ASSUMED_RATE = 3_000_000         # 시험이 화면에 입력하는 공사비 단가 가정(원/㎡)
DIRECT_COST = 120_000_000_000    # 총연면적 40,000㎡ × 3,000,000원/㎡
MARGIN = 64_000_000_000          # REVENUE − DIRECT_COST
NOTE = '합성 자료 검토 후 실사'


def synthetic_project():
    """보존 등록부의 등록 후보 한 건에 붙일 합성 카탈로그 행과 검토 패킷(`_read_project`의 반환 형태)."""
    registry = inspect('recorded')['response']
    site, = registry['records']
    raw = {'시도': '서울특별시', '시군구': '구로구', '구역명칭': '합성시험구역', '현 사업추진단계': '7)착공',
           '사업유형': '1)재개발(주택정비)', '사업시행자': '1)조합', '공급 예정 세대수': str(UNITS['total'])}
    row = dict(raw_fields=raw, reference_date='2026-05-18', url='https://synthetic.example/catalog.csv')

    # 저장된 시작 입력. 금융·일정은 미확인으로 두어 서버가 값을 지어내지 않는지 본다.
    request = project_review.catalog_only_request(site['site_id'], SALE_DAY, CATALOG_ID)
    plan = request['plan']
    plan.update(evidence_status='observed', source_version='synthetic-review-v1', evidence_ids=[SALE_SHA, NOTICE],
                total_units=UNITS['total'],
                allocations=dict(general_sale=UNITS['general_sale'], rental=UNITS['rental'],
                                 member_including_reserved=UNITS['member']),
                products=[dict(type_id=name, permit_type_id=name, units=units, private_m2=area[0], common_m2=area[1],
                               supply_m2=area[2], other_common_m2=area[3], contract_m2=area[4],
                               allocation='general_sale') for name, units, area, _ in TYPES])
    plan['areas'].update(legal_site_area_m2=AREAS['site'], building_footprint_m2=AREAS['footprint'],
                         observed_total_gfa_m2=AREAS['gross'])
    request['scenario']['price_rows'] = [dict(row_id=f'SYN-{index}', type_id=name, floor='전층', units=units, price_krw=price)
                                         for index, (name, units, _, price) in enumerate(TYPES, 1)]
    request['budget']['base_evidence']['general_sale'].update(
        status='observed', source_ref=SALE_URL, as_of=SALE_DAY, vat_basis='included',
        note='Synthetic published general-sale prices; browser test fixture only.')

    def approved(label, field, value):
        return observation(label, value, '㎡', NOTICE, NOTICE_DAY, NOTICE_URL, NOTICE_SHA, applied=True, field=field)

    def published(label, field, value, unit='세대', status='observed'):
        return observation(label, value, unit, SALE, SALE_DAY, SALE_URL, SALE_SHA, applied=True, status=status, field=field)

    spatial = [approved('대지면적', 'site_area_m2', AREAS['site']),
               approved('건축면적', 'building_footprint_m2', AREAS['footprint']),
               approved('총연면적', 'gross_floor_area_m2', AREAS['gross']),
               published('총세대수', 'total_units', UNITS['total']),
               published('일반분양', 'general_sale_units', UNITS['general_sale']),
               published('임대', 'rental_units', UNITS['rental']),
               published('조합원·보류지', 'member_units_including_reserved', UNITS['member'])]
    finance = [published('최초 공고 분양대금 합계', 'general_sale_nominal_total', REVENUE, unit='원', status='derived')]
    observations = [fact('development_plan', label, value, unit, document=NOTICE, reference=NOTICE_DAY, url=NOTICE_URL,
                         sha=NOTICE_SHA, scope='합성 시험 고시의 건축계획', kind='approved_plan')
                    for label, value, unit in (('대지면적', AREAS['site'], '㎡'), ('건축면적', AREAS['footprint'], '㎡'),
                                               ('총연면적', AREAS['gross'], '㎡'), ('총세대수', str(UNITS['total']), '세대'))]
    notices = [notice_summary(NOTICE, NOTICE_DAY, NOTICE_URL, NOTICE_SHA, '합성시험 인가청', 'original_obtained',
                              observations=dict(site_area_m2=AREAS['site'], building_footprint_m2=AREAS['footprint'],
                                                gross_floor_area_m2=AREAS['gross']), published_on=NOTICE_DAY)]
    fields = dict(site=deepcopy(site), source_version=registry['source_version'], request=request,
                  spatial=spatial, finance=finance)
    binding = dict(site_id=site['site_id'], official_project_id=OFFICIAL,
                   official_authority='synthetic-test-registry', identity_url=IDENTITY_URL,
                   catalog_raw_digest=digest(raw))
    # 제품이 binding['review_key']로 읽는 근거 묶음 이름(합성 표지 문자열).
    binding['review_key'] = 'synthetic-browser'
    binding['evidence_snapshot'] = 'redevelopment:review:' + digest(dict(
        official=OFFICIAL, fields=fields, observations=observations, notices=notices, contracts=[]))
    return site, row, dict(binding=binding, fields=fields, observations=observations, notices=notices)


@contextmanager
def synthetic_records():
    """이 블록 안에서만 서버의 사업지 근거 조회가 합성 레코드를 돌려준다. 벗어나면 file 모드 실응답으로 돌아간다."""
    site, row, evidence = synthetic_project()

    @contextmanager
    def connection():
        yield object()

    def backlinks(_db, site_id):
        return [(CATALOG_ID,)] if site_id == site['site_id'] else []

    def evidence_for(catalog_id):
        return (deepcopy(row), deepcopy(evidence)) if catalog_id == CATALOG_ID else (None, None)

    with patch.multiple(project_review, database_mode=lambda: True, connection=connection,
                        reviewed_site_backlinks=backlinks, project_evidence=evidence_for):
        yield site


def won(value):
    return f'{value:,}원'


# --- 시나리오 --------------------------------------------------------------------------------------------------
def run(page, directory, origin):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    nav = page.get_by_role('navigation', name='peak 작업 흐름')
    detail = page.get_by_role('region', name='사업지 상세')
    market = page.get_by_test_id('market-panel')
    compare = page.get_by_role('checkbox', name='고척4 비교 선택')
    confirm = detail.get_by_role('checkbox', name='기록된 사업지와 검토 자료의 범위를 확인했습니다.')
    start = detail.get_by_role('button', name='이 사업지 검토 시작')
    context = page.get_by_role('region', name='현재 검토 대상')
    memo = page.get_by_role('textbox', name='판단 메모', exact=True)

    def candidate(name):
        page.get_by_role('button', name=re.compile(f'^{name}')).first.click()

    def stage(label):
        nav.get_by_role('link', name=label, exact=True).click()

    def project_source():
        site_id = page.request.get(origin + '/api/review/source?case=recorded').json()['response']['records'][0]['site_id']
        return page.request.get(origin + '/api/review/project-source?' + urlencode({'site_id': site_id}))

    # 1. 주입 없음. 서버 응답 그대로: 파일 모드에는 카탈로그와 검토 근거가 없으므로 등록 후보만 목록에 나온다.
    assert project_source().status == 404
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
    expect(start).to_have_count(0)
    page.screenshot(path=directory / 'after-atlas-failed.png')
    detail.get_by_role('button', name='검토 자료 다시 조회').click()
    expect(detail).to_contain_text('검토 입력 미연결 · 카탈로그 기록과 필지 근거를 열람할 수 있습니다.')
    expect(start).to_have_count(0)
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

    # 2. 합성 레코드 주입: 등록 사업지의 근거·세션·계산 흐름.
    with synthetic_records() as site:
        # 근거 표시. 범위 확인 전에는 검토를 시작할 수 없다.
        candidate('고척4')
        expect(confirm).to_be_visible()
        expect(start).to_be_disabled()
        observed = detail.get_by_role('region', name='사업 상세 정보')
        expect(observed).to_contain_text('400 세대')
        expect(observed).to_contain_text('200 세대')
        expect(observed).to_contain_text('10,000.00 ㎡')
        expect(observed.get_by_role('link', name='대지면적 출처')).to_have_attribute('href', NOTICE_URL)
        expect(detail.get_by_role('region', name='관련 문서')).to_contain_text('인허가·고시 1건')
        expect(detail).to_contain_text('공식 사업지 연결 확인')
        expect(detail.get_by_role('link', name='공식 연결 출처 ↗')).to_have_attribute('href', IDENTITY_URL)
        page.screenshot(path=directory / 'after-atlas-evidence.png')

        # 세션 생성: 카탈로그 연결로 만들고, 저장되지 않은 금융 조건은 미확인으로 남는다.
        confirm.check()
        with page.expect_response('**/api/review/sessions') as created:
            start.click()
        assert created.value.status == 201, created.value.text()
        first = created.value.json()
        assert first['source_selection']['catalog_id'] == CATALOG_ID
        assert first['view']['mapping']['site_id'] == site['site_id']
        assert first['view']['source']['project_review']['official_project_id'] == OFFICIAL
        assert first['view']['request']['finance']['loan']['annual_rate_bps']['value'] is None
        assert first['view']['request']['scenario']['periods'] is None
        assert sum(row['units'] * row['price_krw'] for row in first['view']['request']['scenario']['price_rows']) == REVENUE

        # 자료 확인(Screening).
        expect(page.get_by_role('heading', name='자료 확인', level=1)).to_be_visible()
        expect(context).to_contain_text('고척4')
        overview = page.get_by_role('region', name='사업지 개요 및 근거 열람')
        expect(overview.get_by_role('link', name=OFFICIAL)).to_have_attribute('href', IDENTITY_URL)
        secured = page.get_by_role('region', name='확보 자료 및 확인 사항')
        expect(secured).to_contain_text('인가·변경 고시')
        expect(secured).to_contain_text('사업지 전체 경계 확인')
        page.screenshot(path=directory / 'after-screening.png')

        # 물량: 합성 패킷의 개발계획이 시작 입력으로 들어온다.
        stage('물량 편집·기준안과 수정안 비교')
        expect(page.get_by_role('heading', name='개발안 물량 검토', level=1)).to_be_visible()
        summary = page.get_by_role('region', name='핵심 개발 물량 요약')
        expect(summary).to_contain_text('400 세대')
        expect(summary).to_contain_text('40,000 ㎡')
        expect(page.get_by_role('textbox', name='59A 일반분양 세대수')).to_have_value('120')
        expect(page.get_by_role('textbox', name='84A 일반분양 세대수')).to_have_value('80')
        expect(page.get_by_role('textbox', name='조합원 배정')).to_have_value('150')
        expect(page.get_by_role('textbox', name='임대 배정')).to_have_value('50')
        page.screenshot(path=directory / 'after-spatial.png')

        # 금융: 공사비 단가 가정을 입력해 재산정한다. 기간·수납·금융 일정이 없어 전체 산정은 막히고(계약상 정상)
        # 확인된 범위의 금액과 미산정 사유만 나온다.
        stage('사업수지·자금')
        evidence = page.get_by_role('region', name='사업지 금융 근거')
        expect(evidence).to_contain_text('184,000,000,000 원')
        expect(evidence.get_by_role('link', name=SALE)).to_have_attribute('href', SALE_URL)
        rate = page.get_by_role('textbox', name='공사비 단가 (원/㎡)', exact=True)
        rate.fill(str(ASSUMED_RATE))
        expect(context).to_contain_text('재산정 필요')
        with page.expect_response(lambda r: r.url.endswith('/commands') and
                                  '"operation":"calculate"' in (r.request.post_data or '')) as calculated:
            page.locator('.pf-primary').click()
        assert calculated.value.status == 200, calculated.value.text()
        result = calculated.value.json()['view']['result']
        assert result['status'] == 'blocked_missing_inputs'
        assert result['periods'] is None and result['economics'] is None
        assert {'scenario.periods', 'finance.schedule', 'opening_cash'} <= set(result['missing_inputs'])
        assert result['scoped_metrics']['revenue'] == REVENUE
        assert result['scoped_metrics']['cost_before_finance'] == DIRECT_COST
        assert result['scoped_metrics']['scoped_margin_before_finance'] == MARGIN
        assert {'finance_cost', 'scoped_margin_after_finance', 'periods'} <= set(result['unavailable_metrics'])
        assert all(item['reason'] and item['missing_inputs'] for item in result['unavailable_metrics'].values())
        expect(context).to_contain_text('부분 산정')
        outcome = page.get_by_role('region', name='Finance 계산 결과')
        for amount in (REVENUE, DIRECT_COST, MARGIN):
            expect(outcome.get_by_role('definition').filter(has_text=re.compile(f'^{won(amount)}$'))).to_have_count(1)
        expect(outcome).to_contain_text(f'미산정 지표 및 누락 입력 ({len(result["unavailable_metrics"])}건)')
        expect(outcome).to_contain_text('금융비용(F)')
        expect(outcome).to_contain_text('월별 잔액 미산정')
        page.screenshot(path=directory / 'after-finance.png', full_page=True)

        # 판단 보고서: 부분 결과와 판단·메모.
        stage('판단 보고서')
        expect(context).to_contain_text('총 400세대')
        expect(page.get_by_role('region', name='사업수지 결과')).to_contain_text(won(REVENUE))
        page.get_by_role('radio', name='보류', exact=False).check()
        memo.fill(NOTE)
        page.get_by_role('button', name='판단 저장').click()
        page.screenshot(path=directory / 'after-decision.png', full_page=True)

        # 후보 목록으로 돌아와도 비교 선택은 유지되고, 연결된 사업지는 새 검토 대신 이어 보기를 제안한다.
        stage('후보 목록·지도')
        expect(compare).to_be_checked()
        expect(page.get_by_role('button', name='사업지 비교 (1)')).to_be_visible()
        candidate('고척4')
        expect(detail.get_by_role('button', name='자료 확인 계속')).to_be_visible()
        expect(start).to_have_count(0)

        # 저장 초안 복원: 새로고침 뒤 같은 카탈로그 연결로 사업지를 다시 확인하고 입력·판단·메모를 되살린다.
        stage('판단 보고서')
        page.reload()
        with page.expect_response('**/api/review/sessions') as reselected:
            page.get_by_role('button', name='이어서 검토하기').click()
        assert reselected.value.status == 201, reselected.value.text()
        restored = reselected.value.json()
        assert restored['source_selection']['catalog_id'] == CATALOG_ID
        assert restored['view']['snapshot_id'] == first['view']['snapshot_id']
        # 판단 보고서는 일상적인 복원 완료 문구를 띄우지 않고, 복원한 판단이 이전 조건의 것임을 알린다.
        expect(context).to_contain_text('고척4')
        expect(memo).to_have_value(NOTE)
        expect(page.get_by_role('radio', name='보류', exact=False)).to_be_checked()
        expect(page.get_by_role('region', name='판단 요약')).to_contain_text('이전 조건에서 기록한 판단')
        stage('사업수지·자금')
        expect(page.locator('#message')).to_contain_text('복원 완료')
        expect(rate).to_have_value(f'{ASSUMED_RATE:,}')
        page.screenshot(path=directory / 'after-restore.png', full_page=True)

    # 주입을 걷으면 제품 서버는 다시 합성 사업지 근거를 공급하지 않는다(#247).
    assert project_source().status == 404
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
            run(page, args.directory, origin)
            legacy_restore(chrome.new_page(viewport={'width': 1440, 'height': 1100}), origin)
            print(f'Chrome {chrome.version} · 1440×1100 · file + 합성 레코드 주입 · PASS')
            chrome.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(3)


if __name__ == '__main__':
    main()
