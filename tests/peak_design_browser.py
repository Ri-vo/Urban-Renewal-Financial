"""peak v0.4: eight-screen presentation against the real offline Review API.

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
    page.screenshot(path=str(out / '01-landing.png'), full_page=True)
    page.get_by_role('link', name='업무 시작하기', exact=True).click()
    expect(page).to_have_url(origin + '/#/home')
    expect(page.get_by_role('heading', level=1)).to_have_text('업무 시작하기')
    page.screenshot(path=str(out / '02-workspace-home.png'), full_page=True)
    page.get_by_role('button', name='가정 분석 열기', exact=True).click()
    expect(page.locator('#message')).to_contain_text('가정 경제성')
    expect(page.get_by_role('heading', level=1)).to_have_text('사업수지와 월별 자금 흐름')
    page.get_by_role('button', name='재계산', exact=True).click()
    result = page.get_by_role('region', name='현재 가정 경제성 요약')
    expect(result).to_be_visible()
    ledger = page.get_by_role('table', name='대안 월별 수지 (원)', exact=True)
    expect(ledger.locator('tbody tr')).to_have_count(3)
    price = page.get_by_label('일반분양 단가 (원/세대)', exact=True)
    applied_price = price.input_value()
    rate = page.get_by_label('연 금리 (bps, 0 허용)', exact=True)
    rate.fill('0')
    expect(ledger).not_to_be_visible()
    nav = page.get_by_role('navigation', name='peak 작업 흐름')
    nav.get_by_role('link', name='물량 편집·A/B 비교', exact=True).click()
    expect(page.get_by_role('heading', level=1)).to_have_text('물량 편집')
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
    page.screenshot(path=str(out / '05-spatial-studio.png'), full_page=True)
    nav.get_by_role('link', name='사업수지·자금', exact=True).click()
    expect(ledger).not_to_be_visible()
    page.get_by_role('button', name='재계산', exact=True).click()
    expect(result).to_be_visible()
    page.get_by_role('button', name='현재 대안으로 A/B 비교', exact=True).click()
    expect(page.get_by_role('table', name='A/B 비교 (원)', exact=True)).to_be_visible()
    nav.get_by_role('link', name='판단 보고서', exact=True).click()
    expect(page.get_by_role('heading', level=1)).to_have_text('판단과 근거')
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
    expect(page.get_by_text('현재 입력의 결과 미산정', exact=False)).to_be_visible()
    expect(page.get_by_role('button', name='저장 입력으로 세션 재구성')).to_be_visible()
    nav.get_by_role('link', name='후보 목록·지도', exact=True).click()
    connect = page.get_by_role('button', name='이 사업지로 Plan·Finance 연결', exact=True)
    expect(connect).to_be_visible()
    expect(connect).to_be_disabled()
    page.screenshot(path=str(out / '03-atlas.png'), full_page=True)
    page.get_by_role('checkbox', name='원천은 사업지 식별과 근거로만 씁니다.', exact=False).check()
    connect.click()
    expect(page.get_by_role('heading', level=1)).to_have_text('확인 항목 점검')
    expect(page.get_by_text('법적 적용 미판정 · 전문가 검토 필요', exact=True).first).to_be_visible()
    reader = page.get_by_role('button', name='근거·판본 열람', exact=True)
    reader.click()
    expect(page.get_by_role('dialog')).to_be_visible()
    page.get_by_role('dialog').get_by_role('button', name='Screening으로 돌아가기', exact=True).click()
    expect(reader).to_be_focused()
    page.screenshot(path=str(out / '04-screening.png'), full_page=True)
    for width in [1440, 1024, 768, 375]:
        page.set_viewport_size({'width': width, 'height': 1000})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'Page overflow at {width}px'
    page.set_viewport_size({'width': 1440, 'height': 1100})
    assert not errors, errors


def manage_workflow(page, origin, out):
    page.goto(origin + '/#/home')
    expect(page.get_by_role('heading', name='관리 중인 사업')).to_be_visible()
    page.get_by_role('link', name='관리 페이지', exact=True).click()
    expect(page.get_by_role('heading', level=1)).to_have_text('정비 사업 관리')
    page.screenshot(path=str(out / '08-1-manage-schedule.png'), full_page=True)
    page.get_by_role('tab', name='위험·조치').click()
    page.get_by_role('button', name='담당·기한 지정', exact=True).click()
    expect(page.get_by_role('tab', name='위험·조치')).not_to_contain_text('1')
    page.screenshot(path=str(out / '08-2-manage-risk.png'), full_page=True)
    page.get_by_role('tab', name='경제성·자금').click()
    expect(page.get_by_text('재계산 필요', exact=True)).to_be_visible()
    page.get_by_role('button', name='최신 전망 재계산', exact=True).click()
    expect(page.get_by_text('재계산 필요', exact=True)).not_to_be_visible()
    page.screenshot(path=str(out / '08-3-manage-fund.png'), full_page=True)
    page.get_by_role('button', name='당시 판단 다시 열기', exact=True).click()
    region = page.get_by_role('region', name='당시 판단')
    expect(region).to_be_visible()
    region.get_by_role('button', name='닫고 돌아가기', exact=True).click()
    expect(page.get_by_role('button', name='당시 판단 다시 열기', exact=True)).to_be_focused()


def proposal_workflow(page, origin, out):
    page.goto(origin + '/#/home')
    page.get_by_role('button', name='기존 제안 검토', exact=True).click()
    for name in ['독립 제안 A', '독립 제안 B']:
        field = page.get_by_role('textbox', name='제안 이름', exact=True)
        if not field.is_visible():
            page.locator('summary:text-is("화면에 제안 추가")').click()
        field.fill(name)
        page.get_by_role('button', name='화면에 제안 추가', exact=True).click()
    rows = page.locator('.peak-proposal-list > li')
    expect(rows).to_have_count(2)
    page.get_by_role('button', name='독립 제안 A · 제안', exact=True).click()
    detail = page.get_by_role('complementary', name='현재 제안 상세', exact=True)
    expect(detail).to_contain_text('독립 제안 A')
    detail.get_by_role('button', name='이 제안으로 재개', exact=True).click()
    page.get_by_role('button', name='가정 분석 열기', exact=True).click()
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
    expect(rows).to_have_count(2)
    detail.get_by_role('button', name='보관 해제', exact=True).click()
    nav.get_by_role('link', name='판단 보고서', exact=True).click()
    expect(page.get_by_role('textbox', name='판단 메모', exact=True)).to_have_value('독립 제안 A 메모')
    nav.get_by_role('link', name='업무 홈', exact=True).click()
    page.get_by_role('button', name='독립 제안 B · 제안', exact=True).click()
    nav.get_by_role('link', name='판단 보고서', exact=True).click()
    expect(page.get_by_role('textbox', name='판단 메모', exact=True)).to_have_value('')
    page.screenshot(path=str(out / '02-independent-proposals.png'), full_page=True)


def main():
    out = Path('tmp/peak-design-v04')
    out.mkdir(parents=True, exist_ok=True)
    origin = os.environ.get('PEAK_BASE_URL', 'http://127.0.0.1:8767').rstrip('/')
    with nullcontext() if os.environ.get('PEAK_BASE_URL') else review_server():
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={'width': 1440, 'height': 1100})
            try:
                workflow(page, origin, out)
                with browser.new_context(viewport={'width': 1440, 'height': 1100}) as context:
                    proposal_workflow(context.new_page(), origin, out)
                with browser.new_context(viewport={'width': 1440, 'height': 1100}) as context:
                    manage_workflow(context.new_page(), origin, out)
            finally:
                page.screenshot(path=str(out / 'last-state.png'), full_page=True)
                browser.close()


if __name__ == '__main__':
    main()
