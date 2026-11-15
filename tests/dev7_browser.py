"""DEV7 browser acceptance using the actual offline X1 HTTP provider; no live project validation."""
from playwright.sync_api import expect

def assumed_finance_workflow(page, origin, evidence):
    page.goto(origin)
    page.evaluate('sessionStorage.clear()')
    page.reload()
    unexpected = []
    page.on('request', lambda request: unexpected.append(request.url) if '/api/review/source' in request.url else None)
    start = page.get_by_role('button', name='가정 경제성 바로 시작', exact=True)
    with page.expect_response('**/api/x1/sessions') as response:
        start.click()
    assert response.value.request.post_data_json == {'case': 'synthetic'}
    expect(page.locator('#message')).to_contain_text('가정 경제성')
    expect(page.get_by_text('C · 제한 Assumed Finance', exact=False)).to_be_visible()
    assert not unexpected, unexpected
    fields = ['일반분양 단가 (원/세대)', '공사비 단가 (원/㎡)', '연 금리 (bps, 0 허용)', '기준 건축면적 가정 (㎡)']
    calculate = page.get_by_role('button', name='명시적 가정 연결 · 재계산', exact=True).or_(
        page.get_by_role('button', name='다시 계산', exact=True))
    edit = page.get_by_role('button', name='조건 적용 · 이전 결과 숨기기')
    ledger = page.get_by_role('table', name='대안 월별 수지 (원)')
    summary = page.get_by_role('region', name='현재 가정 경제성 요약')
    calculate.click()
    expect(ledger).to_be_visible()
    expect(summary).to_be_visible()
    for label in fields:
        field = page.get_by_label(label, exact=True)
        original = field.input_value()
        field.fill(str(float(original) + 1) if '단가 (원/㎡)' in label or '건축면적' in label else str(int(original) + 1))
        edit.click()
        expect(ledger).to_have_count(0)
        expect(summary).to_have_count(0)
        calculate.click()
        expect(summary).to_be_visible()
        page.get_by_role('button', name='입력 Undo', exact=True).click()
        expect(ledger).to_have_count(0)
        calculate.click()
        expect(summary).to_be_visible()
    page.get_by_label('검토 메모').fill('DEV7 direct fixture note')
    page.get_by_label('수동 판단').select_option('hold')
    page.reload()
    expect(page.get_by_label('검토 메모')).to_have_value('DEV7 direct fixture note')
    expect(page.get_by_text('C · 제한 Assumed Finance', exact=False)).to_be_visible()
    expect(ledger).to_have_count(0)
    expect(summary).to_have_count(0)
    page.get_by_role('button', name='저장 입력으로 세션 재구성').click()
    expect(page.locator('#message')).to_contain_text('입력·메모 복원 완료')
    expect(summary).to_have_count(0)
    calculate.click()
    expect(summary).to_be_visible()
    page.get_by_role('button', name='현재 대안으로 A/B 비교').click()
    expect(page.get_by_role('table', name='A/B 비교 (원)')).to_be_visible()
    page.screenshot(path=evidence / 'dev7-direct-finance.png', full_page=True)
    print('PASS DEV7 direct entry, four edit/undo runs, summary/CF, same-tab draft and same-site A/B', flush=True)
