"""D10 built React preview: Chrome 1440px and explicit edit/compare boundaries."""
from pathlib import Path
import argparse
import subprocess
import time
import urllib.request
from playwright.sync_api import sync_playwright

def run(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    root=Path(__file__).resolve().parents[1]
    process=subprocess.Popen(['npm','run','preview','--','--host','127.0.0.1','--port','5195'],cwd=root/'frontend',stdout=subprocess.DEVNULL)
    try:
        url='http://127.0.0.1:5195/spatial-studio.html'
        for _ in range(120):
            try:
                if urllib.request.urlopen(url,timeout=1).status==200:break
            except (OSError, TimeoutError):time.sleep(.25)
        else:raise RuntimeError('preview unavailable')
        with sync_playwright() as p:
            browser=p.chromium.launch(channel='chrome')
            page=browser.new_page(viewport={'width':1440,'height':900})
            errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto(url)
            page.evaluate('document.fonts.ready')
            assert 'Pretendard' in page.locator('.d10-preview').evaluate('e=>getComputedStyle(e).fontFamily')
            assert 'Pretendard' in page.get_by_role('spinbutton',name='PF 금리').evaluate('e=>getComputedStyle(e).fontFamily')
            assert page.locator('.d10-preview').evaluate('e=>getComputedStyle(e).backgroundColor')=='rgb(11, 13, 17)'
            assert page.get_by_role('navigation',name='주 메뉴').is_visible()
            assert page.get_by_text('peak',exact=True).count()==1
            assert page.get_by_role('button',name='Spatial Studio').get_attribute('aria-pressed')=='true'
            assert page.get_by_role('spinbutton',name='기준 건축면적 (가정)').is_visible()
            assert page.get_by_text('금융 가정의 기준 건축면적은 가운데 Plan 물량표의 건축면적과 별개입니다.').is_visible()
            assert page.get_by_role('heading',name='면적·물량을 먼저 봅니다').is_visible()
            assert page.locator('.planTable table').is_visible()
            assert page.locator('.planTable table tbody tr').count()==3
            assert page.locator('.guard').get_by_text('QuantityOutputs 미연결').is_visible()
            assert page.locator('body').evaluate('e=>getComputedStyle(e).marginLeft')=='0px'
            assert page.locator('body').evaluate('e=>e.scrollWidth<=innerWidth')
            page.screenshot(path=str(out/'d10-a-edit-1440.png'),full_page=True)
            page.get_by_role('spinbutton',name='일반분양 세대수').fill('0')
            assert page.get_by_text('0 세대').count()>=1
            assert page.get_by_text('Run stale',exact=False).count()>=1
            page.get_by_role('button',name='Undo',exact=True).click()
            assert page.get_by_role('spinbutton',name='일반분양 세대수').input_value()=='138'
            page.get_by_role('button',name='Plan A/B 비교 보기').click()
            assert page.get_by_role('button',name='Alternatives').get_attribute('aria-pressed')=='true'
            assert page.get_by_role('table').get_by_text('+18 세대').is_visible()
            page.screenshot(path=str(out/'d10-b-compare-1440.png'),full_page=True)
            page.get_by_label('상태 Fixture').select_option('crossSite')
            assert page.get_by_text('서로 다른 Site: 물량 Δ를 표시할 수 없습니다.').is_visible()
            assert page.get_by_role('table').get_by_text('비교 보류').count()==2
            page.screenshot(path=str(out/'d10-b-cross-site-1440.png'),full_page=True)
            page.get_by_label('상태 Fixture').select_option('missing')
            assert page.get_by_role('table').get_by_text('미입력').count()==1
            page.get_by_label('상태 Fixture').select_option('unsupported')
            assert page.get_by_text('C1 지원 범위 밖: 물량 Δ를 계산하지 않습니다.').is_visible()
            page.get_by_label('상태 Fixture').select_option('normal')
            page.get_by_role('button',name='Plan B 편집으로 복귀').click()
            assert page.get_by_role('spinbutton',name='PF 금리').is_visible()
            page.get_by_role('spinbutton',name='PF 금리').fill('6.0')
            page.get_by_role('button',name='Plan A/B 비교 보기').click()
            assert page.get_by_text('금융 가정만 변경: Plan 물량 Δ는 바뀌지 않습니다.').is_visible()
            assert page.locator('body').evaluate('e=>e.scrollWidth<=innerWidth')
            assert not errors,errors
            browser.close()
    finally:
        process.terminate()
        try:process.wait(timeout=5)
        except subprocess.TimeoutExpired:process.kill()

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('output',type=Path);run(parser.parse_args().output)
