"""Built D11 TSX design preview: Chrome 1440px, synthetic P22 contract only."""
import argparse
from pathlib import Path
import subprocess
import time
import urllib.request
from playwright.sync_api import sync_playwright


def wait_server(url: str) -> None:
    for _ in range(150):
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, TimeoutError):
            pass
        time.sleep(.2)
    raise RuntimeError('D11 Vite preview unavailable')


def verify(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parents[1]
    process = subprocess.Popen(['npm','run','preview','--','--host','127.0.0.1','--port','5194'],
                               cwd=root/'frontend',stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT)
    try:
        url='http://127.0.0.1:5194/redevelopment-review.html'
        wait_server(url)
        with sync_playwright() as p:
            browser=p.chromium.launch(channel='chrome')
            page=browser.new_page(viewport={'width':1440,'height':900},device_scale_factor=1)
            errors=[]
            page.on('pageerror',lambda error: errors.append(str(error)))
            page.goto(url)
            page.evaluate('document.fonts.ready')
            assert 'Pretendard' in page.locator('.d11-app').evaluate('e => getComputedStyle(e).fontFamily')
            assert 'Pretendard' in page.get_by_role('button',name='상태 시안 적용').evaluate('e => getComputedStyle(e).fontFamily')
            assert page.locator('.d11-app').evaluate('e => getComputedStyle(e).backgroundColor') == 'rgb(11, 13, 17)'
            assert page.locator('body').evaluate('e => getComputedStyle(e).marginLeft') == '0px'
            assert page.get_by_role('navigation',name='업무 관점').get_by_role('button').count()==5
            assert page.get_by_role('navigation',name='주 메뉴').get_by_text('Deal Studio').count()==1
            assert page.get_by_text('peak',exact=True).count()==1
            assert page.get_by_role('button',name='상태 시안 적용').evaluate('e => getComputedStyle(e).color')=='rgb(11, 13, 17)'
            assert page.get_by_role('navigation',name='업무 관점').get_by_role('button',name='프로젝트 수지').get_attribute('aria-current')=='page'
            assert page.locator('.d11-a .d11-metric').count()==3
            assert page.locator('.d11-a .d11-field').count()==5
            assert page.locator('.d11-a .d11-field__value strong').filter(has_text='0 억 원').count()==1
            assert page.locator('body').evaluate('el => el.scrollWidth <= innerWidth')
            page.screenshot(path=str(out/'d11-a-project-1440-react.png'),full_page=True)
            page.get_by_role('button',name='상태 시안 적용').hover()
            assert page.get_by_role('button',name='상태 시안 적용').evaluate('e => getComputedStyle(e).color')=='rgb(11, 13, 17)'
            page.get_by_role('navigation',name='업무 관점').get_by_role('button',name='조합·권리').click()
            assert page.get_by_text('열람 제한').count()>=1
            assert page.locator('.d11-a .d11-field').filter(has_text='비례율').locator('.d11-field__value strong').inner_text()=='값 미확인'
            assert page.locator('.d11-a .d11-field').filter(has_text='개별 권리가액·분담금').locator('.d11-field__value strong').inner_text()=='열람 제한'
            opener=page.get_by_role('button',name='F10 개별 권리가액·분담금 근거 보기').first
            opener.focus();opener.click()
            assert page.get_by_role('dialog',name='F10 근거 상세').is_visible()
            page.keyboard.press('Escape')
            assert not page.get_by_role('dialog',name='F10 근거 상세').is_visible()
            assert opener.evaluate('el => document.activeElement === el')
            page.get_by_role('navigation',name='업무 관점').get_by_role('button',name='프로젝트 수지').click()
            page.get_by_label('검토할 상태').select_option('stale')
            page.get_by_role('button',name='상태 시안 적용').click()
            assert page.locator('.d11-a .d11-field__value strong').filter(has_text='표시 보류').count()>=3
            page.screenshot(path=str(out/'d11-a-stale-1440-react.png'),full_page=True)
            page.get_by_label('검토할 상태').select_option('source_error')
            page.get_by_role('button',name='상태 시안 적용').click()
            page.get_by_role('navigation',name='업무 관점').get_by_role('button',name='조합·권리').click()
            assert page.locator('.d11-a .d11-field__value .d13-badge').filter(has_text='원천 장애').count()>=1
            page.screenshot(path=str(out/'d11-a-source-error-1440-react.png'),full_page=True)
            page.get_by_role('button',name='기본으로 복귀').click()
            page.get_by_role('navigation',name='업무 관점').get_by_role('button',name='관점 비교').click()
            assert page.get_by_role('navigation',name='업무 관점').get_by_role('button',name='관점 비교').get_attribute('aria-current')=='page'
            assert page.locator('.d11-app.d11-variant-b .d11-column').count()==4
            assert page.locator('.d11-column .d13-badge').count()==16
            assert page.locator('body').evaluate('el => el.scrollWidth <= innerWidth')
            page.screenshot(path=str(out/'d11-b-four-views-1440-react.png'),full_page=True)
            assert not errors,errors
            browser.close()
    finally:
        process.terminate()
        try:process.wait(timeout=5)
        except subprocess.TimeoutExpired:process.kill()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('output',type=Path)
    verify(parser.parse_args().output)
    print('D11 built TSX 1440px A/B, stale, dialog and font PASS')

