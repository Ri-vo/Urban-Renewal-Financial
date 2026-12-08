"""peak v0.4: design-first routes and offline Review API browser regression.

Run after npm --prefix frontend ci && npm --prefix frontend run build:
    python -m tests.peak_design_browser
Artifacts: tmp/peak-design-v04/*.png. No external acquisition is used.
"""
from contextlib import nullcontext
import os
from pathlib import Path
from playwright.sync_api import expect, sync_playwright
from tests.rt6_browser import review_server


def workflow(page, origin, out):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(origin + '/')
    expect(page.get_by_role('heading', level=1)).to_contain_text('정비사업 후보 탐색부터')
    expect(page.get_by_role('heading', name='근거가 허용하는 만큼만 보여줍니다')).to_be_visible()
    logo = page.request.get(f'{origin}/design/peak-v04/peak-logo.png')
    assert logo.ok and logo.headers['x-content-type-options'] == 'nosniff'
    expect(page.get_by_role('img', name='낡은 저층 주택에서 개발안 가정, 공사, 새 아파트 분양으로 이어지는 정비사업 과정을 그린 선화')).to_be_visible()
    assert page.request.get(f'{origin}/design/peak-v04/unlisted.png').status == 404
    page.screenshot(path=str(out / '01-landing.png'), full_page=True)
    # O6=B: #165 Landing intentionally has no product-entry CTA.
    expect(page.get_by_role('navigation', name='제품 소개').get_by_role('link', name='업무 홈')).to_have_count(0)
    page.goto(origin + '/#/home')
    expect(page.get_by_role('heading', level=1)).to_have_text('업무 시작하기')
    page.screenshot(path=str(out / '02-workspace-home.png'), full_page=True)
    page.get_by_role('button', name='가정 분석 열기', exact=True).click()
    expect(page.locator('#message')).to_contain_text('가정 경제성')
    expect(page.get_by_role('heading', level=1)).to_have_text('사업수지와 월별 자금 흐름')
    page.get_by_role('button', name='재계산', exact=True).click()
    result = page.get_by_role('region', name='현재 가정 경제성 요약')
    expect(result).to_be_visible()
    ledger = page.get_by_role('table', name='월별 원장 (원)', exact=True)
    expect(ledger.locator('tbody tr')).to_have_count(3)
    price = page.get_by_label('일반분양 단가 (원/세대)', exact=True)
    applied_price = price.input_value()
    rate = page.get_by_label('연 금리 (bps, 0 허용)', exact=True)
    rate.fill('0')
    expect(ledger).not_to_be_visible()
    nav = page.get_by_role('navigation', name='peak 작업 흐름')
    nav.get_by_role('link', name='물량 편집·A/B 비교', exact=True).click()
    expect(page.get_by_role('heading', level=1)).to_have_text('물량 편집·기준안과 수정안 비교')
    expect(page.get_by_label('일반분양 세대수', exact=True)).to_have_attribute('readonly', '')
    nav.get_by_role('link', name='사업수지·자금', exact=True).click()
    expect(rate).to_have_value('0')
    page.get_by_role('button', name='재계산', exact=True).click()
    expect(result).to_be_visible()
    page.screenshot(path=str(out / '06-finance.png'), full_page=True)
    # Unsaved drafts survive navigation; zero is a valid value, blank is not.
    price.fill('')
    expect(ledger).not_to_be_visible()
    page.get_by_role('button', name='재계산', exact=True).click()
    expect(price).to_have_value('')
    expect(ledger).not_to_be_visible()
    price.fill(applied_price)
    page.get_by_role('button', name='재계산', exact=True).click()
    expect(result).to_be_visible()
    nav.get_by_role('link', name='물량 편집·A/B 비교', exact=True).click()
    footprint = page.get_by_label('건축면적 (m²)', exact=True)
    before = footprint.input_value()
    footprint.fill(str(int(float(before)) + 1))
    page.get_by_role('button', name='B안에 적용', exact=True).click()
    expect(page.locator('#message')).to_contain_text('조건 적용 완료')
    expect(footprint).to_have_value(str(int(float(before)) + 1))
    expect(page.get_by_role('heading', name='물량 결과 · A와 B 비교')).to_be_visible()
    page.screenshot(path=str(out / '05-spatial-studio.png'), full_page=True)
    nav.get_by_role('link', name='사업수지·자금', exact=True).click()
    expect(ledger).not_to_be_visible()
    page.get_by_role('button', name='재계산', exact=True).click()
    expect(result).to_be_visible()
    page.get_by_role('button', name='현재 대안으로 A/B 비교', exact=True).click()
    expect(page.get_by_role('table', name='A/B 비교 (원)', exact=True)).to_be_visible()
    nav.get_by_role('link', name='판단 보고서', exact=True).click()
    expect(page.get_by_role('heading', level=1)).to_have_text('판단 보고서')
    page.get_by_role('radio', name='보류', exact=False).check()
    memo = page.get_by_role('textbox', name='판단 메모', exact=True)
    memo.fill('비용 범위와 원문 판본을 추가 확인')
    page.get_by_role('button', name='판단 저장', exact=True).click()
    page.screenshot(path=str(out / '07-decision-brief.png'), full_page=True)
    nav.get_by_role('link', name='업무 홈', exact=True).click()
    nav.get_by_role('link', name='판단 보고서', exact=True).click()
    expect(memo).to_have_value('비용 범위와 원문 판본을 추가 확인')
    page.reload()
    expect(memo).to_have_value('비용 범위와 원문 판본을 추가 확인')
    expect(page.get_by_text('이전 조건에서 기록한 판단입니다', exact=True)).to_be_visible()
    expect(page.get_by_text('입력이 바뀌면 이전 결과를 현재 결과로 표시하지 않습니다', exact=True)).to_be_visible()
    expect(page.get_by_role('button', name='이어서 검토하기')).to_be_visible()
    nav.get_by_role('link', name='후보 목록·지도', exact=True).click()
    connect = page.get_by_role('button', name='이 사업지로 Plan·Finance 연결', exact=True)
    expect(connect).to_be_visible()
    expect(connect).to_be_disabled()
    page.screenshot(path=str(out / '03-atlas.png'), full_page=True)
    page.get_by_role('checkbox', name='원천은 식별·근거로만 쓰고', exact=False).check()
    connect.click()
    expect(page.get_by_role('heading', level=1)).to_have_text('자료 확인')
    expect(page.get_by_text('법적 적용 미판정 · 전문가 검토 필요', exact=True).first).to_be_visible()
    row = page.locator('.cv-claim-details').filter(has_text='공간 범위')
    row.locator('summary').click()
    expect(row).to_have_attribute('open', '')
    expect(row).to_contain_text('다음 할 일')
    row.get_by_role('button', name='공간 범위 근거 열람으로 이동').click()
    expect(page.get_by_role('heading', name='항목별 근거 열람하기')).to_be_focused()
    expect(page.get_by_role('group', name='확인할 항목').get_by_role('button', name='공간 범위', exact=False)).to_have_attribute('aria-pressed', 'true')
    reader = page.get_by_role('button', name='검토 자료 열람', exact=True)
    reader.click()
    expect(page.get_by_role('dialog')).to_be_visible()
    page.get_by_role('dialog').get_by_role('button', name='Screening으로 돌아가기', exact=True).click()
    expect(reader).to_be_focused()
    page.screenshot(path=str(out / '04-screening.png'), full_page=True)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Page overflows at 1440px'
    assert not errors, errors


def proposal_workflow(page, origin, out):
    page.goto(origin + '/#/home')
    page.get_by_role('tab', name='기존 제안 검토', exact=True).click()
    for name in ['독립 제안 A', '독립 제안 B']:
        field = page.get_by_role('textbox', name='제안 이름', exact=True)
        field.fill(name)
        page.get_by_role('button', name='화면에 제안 추가', exact=True).click()
    rows = page.locator('.v165-proposal-list > ul > li')
    expect(rows).to_have_count(2)
    page.locator('.v165-proposal-row').filter(has_text='독립 제안 A').click()
    detail = page.get_by_role('region', name='선택한 제안', exact=True)
    expect(detail).to_contain_text('독립 제안 A')
    detail.get_by_role('button', name='이 제안으로 재개', exact=True).click()
    page.get_by_text('독립 제안 A · 독립 제안 검토', exact=True).click()
    page.get_by_role('button', name='이 제안의 가정 Finance 시작', exact=True).click()
    expect(page.locator('#message')).to_contain_text('가정 경제성')
    nav = page.get_by_role('navigation', name='peak 작업 흐름')
    nav.get_by_role('link', name='판단 보고서', exact=True).click()
    page.get_by_role('radio', name='보류', exact=False).check()
    page.get_by_role('textbox', name='판단 메모', exact=True).fill('독립 제안 A 메모')
    page.get_by_role('button', name='판단 저장', exact=True).click()
    nav.get_by_role('link', name='업무 홈', exact=True).click()
    detail.get_by_role('button', name='보관', exact=True).click()
    expect(rows).to_have_count(1)
    page.get_by_role('button', name='보관함 보기', exact=False).click()
    expect(rows).to_have_count(1)
    detail.get_by_role('button', name='보관 해제', exact=True).click()
    nav.get_by_role('link', name='판단 보고서', exact=True).click()
    expect(page.get_by_role('textbox', name='판단 메모', exact=True)).to_have_value('독립 제안 A 메모')
    nav.get_by_role('link', name='업무 홈', exact=True).click()
    page.get_by_role('button', name='현재 검토 대상 보기', exact=True).click()
    page.locator('.v165-proposal-row').filter(has_text='독립 제안 B').click()
    nav.get_by_role('link', name='판단 보고서', exact=True).click()
    expect(page.get_by_role('textbox', name='판단 메모', exact=True)).to_have_value('')
    page.screenshot(path=str(out / '02-independent-proposals.png'), full_page=True)


def main():
    out = Path('tmp/peak-design-v04')
    out.mkdir(parents=True, exist_ok=True)
    origin = os.environ.get('PEAK_BASE_URL', 'http://127.0.0.1:8767').rstrip('/')
    with nullcontext() if os.environ.get('PEAK_BASE_URL') else review_server():
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.environ.get('PEAK_CHROMIUM'))
            page = browser.new_page(viewport={'width': 1440, 'height': 1100})
            try:
                workflow(page, origin, out)
                with browser.new_context(viewport={'width': 1440, 'height': 1100}) as context:
                    proposal_workflow(context.new_page(), origin, out)
            finally:
                page.screenshot(path=str(out / 'last-state.png'), full_page=True)
                browser.close()


if __name__ == '__main__':
    main()
