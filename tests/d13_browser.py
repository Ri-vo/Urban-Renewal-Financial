"""Built React D13 preview smoke test; synthetic data only. Run on CI with Playwright."""

import argparse
from pathlib import Path
import subprocess
import time
import urllib.request

from playwright.sync_api import sync_playwright


def await_server(url: str, seconds: int = 30) -> None:
    for _ in range(seconds * 5):
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except (OSError, TimeoutError):
            pass
        time.sleep(.2)
    raise RuntimeError(f"preview server did not start: {url}")


def verify(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parents[1]
    server = subprocess.Popen(
        ["npm", "run", "preview", "--", "--host", "127.0.0.1", "--port", "5193"],
        cwd=root / "frontend", stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
    )
    try:
        url = "http://127.0.0.1:5193/evidence-and-claims.html"
        await_server(url)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(url)
            page.evaluate("document.fonts.ready")
            assert "Pretendard" in page.locator(".d13-product").evaluate("el => getComputedStyle(el).fontFamily")
            assert "Pretendard" in page.get_by_role("button", name="근거 보기").evaluate("el => getComputedStyle(el).fontFamily")
            assert page.get_by_role('heading', name='근거 상태').is_visible()
            assert page.get_by_role('navigation', name='주 메뉴').is_visible()
            assert page.get_by_role('table').count() == 1
            assert page.locator('.d13-claim-row').count() == 7
            assert page.get_by_role('button', name='시나리오 계산').count() == 1
            assert page.get_by_text('법적 Rule OFF').count() >= 1
            assert page.get_by_text('0 원', exact=True).count() >= 1
            assert page.locator('.d13-claim-row').first.get_by_text('공식 식별').count() == 1
            assert page.locator('.d13-expanded--open').count() == 0
            assert page.locator('.d13-judgment .d13-button:not(.d13-button--quiet)').count() == 1
            assert page.locator('body').evaluate('el => el.scrollWidth <= window.innerWidth')
            assert page.locator('.d13-product').evaluate('el => getComputedStyle(el).backgroundColor') == 'rgb(11, 13, 17)', page.locator('.d13-product').evaluate('el => getComputedStyle(el).backgroundColor')
            page.screenshot(path=str(output / 'd13-product-normal-1440-react.png'), full_page=True)
            page.get_by_role('button', name='시나리오 계산').click()
            assert page.locator('.d13-expanded--open').count() == 1
            assert page.get_by_text('필수 비용 누락 및 이전 판본 결과. Delta 표시 불가').count() >= 1
            page.screenshot(path=str(output / 'd13-product-expanded-1440-react.png'), full_page=True)
            opener = page.get_by_role('button', name='근거 상세 보기')
            opener.click()
            dialog = page.get_by_role('dialog', name='시나리오 계산 근거 상세')
            assert dialog.is_visible()
            page.keyboard.press('Escape')
            assert not dialog.is_visible()
            assert opener.evaluate('el => document.activeElement === el')
            page.goto(url + '?state=error')
            assert page.get_by_role('heading', name='원천 응답 확인 불가').is_visible()
            assert page.locator('.d13-claim-row').count() == 7
            assert page.locator('.d13-claim-row').first.get_by_text('원천 장애').count() == 1
            assert page.locator('.d13-expanded--open').count() == 1
            assert page.get_by_text('원천 호출 실패 · 결과 수를 확인할 수 없음').count() >= 1
            page.screenshot(path=str(output / 'd13-product-error-1440-react.png'), full_page=True)
            page.goto(url + '?state=empty')
            assert page.locator('.d13-claim-row').get_by_text('정상 조회 · 결과 0건').count() == 1
            assert page.locator('.d13-claim-row').get_by_text('0 건').count() == 1
            page.goto(url + '?view=components')
            assert page.get_by_role('heading', name='공통 컴포넌트').is_visible()
            assert page.get_by_role('checkbox', name='근거 확인 메모').count() == 1
            assert page.get_by_role('radio', name='재검토').count() == 1
            assert page.get_by_role('combobox', name='판본').count() == 1
            assert page.get_by_role('table').count() == 1
            assert not errors, errors
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    verify(parser.parse_args().output)
    print("D13 product React 1440px normal, expanded, error and components PASS")
