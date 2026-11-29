"""DEV6 real offline HTTP/browser checks; positive identity normalization is an offline contract test."""
from playwright.sync_api import expect

def pipeline_workflow(page, origin, evidence):
    page.goto(origin)
    page.evaluate('sessionStorage.clear()')
    page.reload()
    registry = page.get_by_role('region', name='Deal Pipeline', exact=True)
    name = page.get_by_label('제안명', exact=True)
    register = page.get_by_role('button', name='제안 등록', exact=True)
    start = page.get_by_role('button', name='이 제안의 가정 Finance 시작')
    restore = page.get_by_role('button', name='저장 입력으로 세션 재구성')
    ledger = page.get_by_role('table', name='대안 월별 수지 (원)')
    calculate = page.get_by_role('button', name='명시적 가정 연결 · 재계산')
    edit = page.get_by_role('button', name='조건 적용 · 이전 결과 숨기기')
    note = page.get_by_label('검토 메모')
    rate = page.get_by_label('연 금리 (bps, 0 허용)', exact=True)
    for title, value, memo in [('제안 A', '101', 'case A note'), ('제안 B', '202', 'case B note')]:
        name.fill(title)
        register.click()
        expect(page.get_by_role('heading', name=title + ' · 독립 제안 검토')).to_be_visible()
        expect(ledger).to_have_count(0)
        start.click()
        expect(page.locator('#message')).to_contain_text('가정 경제성')
        rate.fill(value)
        edit.click()
        expect(page.locator('#message')).to_contain_text('조건 적용 완료')
        note.fill(memo)
        page.get_by_label('수동 판단').select_option('hold')
        calculate.click()
        expect(ledger).to_be_visible()
    registry.get_by_role('button', name='제안 A · 열기', exact=True).click()
    expect(note).to_have_value('case A note')
    expect(ledger).to_have_count(0)
    restore.click()
    expect(page.locator('#message')).to_contain_text('입력·메모 복원 완료')
    expect(rate).to_have_value('101')
    expect(ledger).to_have_count(0)
    historical = page.get_by_text('이전 조건에서 기록한 판단', exact=True)
    reconfirm = page.get_by_role('button', name='현재 조건으로 재확인', exact=True)
    expect(historical).to_be_visible()
    expect(reconfirm).to_have_count(0)
    calculate.click()
    expect(ledger).to_be_visible()
    expect(historical).to_be_visible()
    reconfirm.click()
    expect(page.get_by_text('현재 조건에서 확인한 판단', exact=True)).to_be_visible()
    expect(note).to_have_value('case A note')
    first = registry.locator('li').filter(has=page.get_by_role('button', name='제안 A · 열기', exact=True))
    first.get_by_role('button', name='아카이브', exact=True).click()
    page.get_by_role('button', name='아카이브 포함', exact=True).click()
    expect(first.get_by_text(' · 보관함', exact=False)).to_be_visible()
    expect(note).to_have_value('case A note')
    first.get_by_role('button', name='다시 활성화', exact=True).click()
    expect(first.get_by_text(' · 현재 목록', exact=False)).to_be_visible()
    expect(first.get_by_role('button', name='아카이브', exact=True)).to_be_enabled()
    registry.get_by_role('button', name='제안 B · 열기', exact=True).click()
    expect(note).to_have_value('case B note')
    page.reload()
    expect(note).to_have_value('case B note')
    expect(ledger).to_have_count(0)
    restore.click()
    expect(page.locator('#message')).to_contain_text('입력·메모 복원 완료')
    expect(rate).to_have_value('202')
    expect(ledger).to_have_count(0)
    registry.get_by_role('button', name='Atlas · 기존 검토로 돌아가기', exact=True).click()
    page.get_by_role('button', name='선택 / 새 검토', exact=True).click()
    expect(page.locator('#message')).to_contain_text('후보 선택 완료')
    page.get_by_role('button', name='이 검토를 Pipeline에 보관', exact=True).click()
    details = page.get_by_role('complementary', name='현재 제안 상세')
    details.get_by_text('현재 제안의 출처·식별 상세', exact=True).click()
    expect(details.get_by_text('모의 후보의 공식 사업 식별 미확인 · 별도 관리', exact=True)).to_be_visible()
    expect(details.get_by_text('공식 Site ID: 미확인', exact=True)).to_be_visible()
    saved = page.evaluate("JSON.parse(sessionStorage.getItem('urban-deal-pipeline-v1'))")
    assert len(saved['cases']) == 3
    for case in saved['cases']:
        assert case['identity'] is None
        draft = page.evaluate("key => sessionStorage.getItem(key)", 'urban-deal-review-v1:' + case['local_deal_id'])
        assert draft is not None
        assert 'session_id' not in draft and '"result"' not in draft
    page.screenshot(path=evidence / 'dev6-case-isolation.png', full_page=True)
    # Explicitly mocked wire fixture for the positive identity gate, not real legal/official verification.
    def verified_identity_fixture(route):
        response = route.fetch()
        payload = response.json()
        view = payload['view']
        source, claim = view['source'], view['claim_boundary']
        assert view['mode'] == source['mode'] == claim['mode'] == 'recorded'
        claim['axes']['official_identity']['state'] = 'eligible'
        claim['axes']['administrative_edition']['state'] = 'eligible'
        record, = source['records']
        assert record['site_id'] == view['mapping']['site_id']
        evidence = {
            'site_id': record['site_id'],
            'site_version': record['version'],
            'source_version': source['source_version'],
            'source_snapshot': source['snapshot_id'],
            'official_site_id': 'fixture-official-site',
            'jurisdiction': 'fixture-jurisdiction',
            'business_scope': 'fixture-business-scope',
            'administrative_edition': 'fixture-edition',
            'source_refs': ['https://example.invalid/identity-contract-fixture'],
        }
        record['verified_site_identity'] = claim['verified_site_identity'] = evidence
        route.fulfill(response=response, json=payload)
    source_session = '**/api/review/sessions'
    page.route(source_session, verified_identity_fixture)
    for _ in range(2):
        registry.get_by_role('button', name='Atlas · 기존 검토로 돌아가기', exact=True).click()
        page.get_by_label('원천 조회 모드').select_option('recorded')
        page.get_by_role('button', name='자료 조회 / 다시 조회', exact=True).click()
        page.get_by_role('checkbox', name='이 자료는 사업지와 근거 확인에 사용', exact=False).check()
        with page.expect_response(source_session) as selected:
            page.get_by_role('button', name='이 사업지로 계획·수지 검토 시작', exact=True).click()
        assert selected.value.ok
        assert selected.value.json()['source_selection'] is not None
        expect(page.locator('#message')).to_contain_text('Plan·Finance 연결 완료')
        page.get_by_role('button', name='이 검토를 Pipeline에 보관', exact=True).click()
    rows = registry.get_by_role('listitem')
    expect(rows.get_by_text('동일 Site 참조 통합 · 제안별 기록 보존', exact=False)).to_have_count(2)
    normalized = page.evaluate("JSON.parse(sessionStorage.getItem('urban-deal-pipeline-v1'))")
    assert len(normalized['cases']) == 5
    assert len({case['local_deal_id'] for case in normalized['cases']}) == 5
    assert len([case for case in normalized['cases'] if case['identity'] is not None]) == 2
    page.unroute(source_session, verified_identity_fixture)
    print('PASS DEV6 mocked-wire identity fixture: one normalized Site reference, two preserved Cases (not real official verification)', flush=True)
    page.evaluate("raw => sessionStorage.setItem('urban-deal-pipeline-v1', raw)", '{"version":999}')
    page.reload()
    expect(registry).to_contain_text('저장 버전·형식 불일치')
    expect(register).to_be_disabled()
    assert page.evaluate("sessionStorage.getItem('urban-deal-pipeline-v1')") == '{"version":999}'
    # A blocked storage write keeps the previous saved registry and reports current-screen-only state.
    page.evaluate("value => sessionStorage.setItem('urban-deal-pipeline-v1', JSON.stringify(value))", normalized)
    page.add_init_script("Storage.prototype.setItem = function() { throw new DOMException('blocked', 'QuotaExceededError'); }")
    page.reload()
    name.fill('저장 실패 시험')
    register.click()
    expect(registry).to_contain_text('탭 저장 실패')
    assert page.evaluate("JSON.parse(sessionStorage.getItem('urban-deal-pipeline-v1')).cases.length") == 5
    print('PASS DEV6 manual/Atlas coexistence, archive/reopen, isolated inputs/notes, refresh, Unknown dedup rejection and incompatible-version preservation', flush=True)
