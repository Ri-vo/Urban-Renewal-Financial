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
        url = "http://127.0.0.1:5193/d13.html"
        await_server(url)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(url)
            page.evaluate("document.fonts.ready")
            assert page.evaluate("document.fonts.check('16px \"D13 Preview Korean\"', '근거')")
            assert page.locator(".d13-grid .d13-claim").count() == 7
            assert page.get_by_text("법적 Rule OFF").count() >= 1
            assert page.get_by_text("0 원", exact=True).count() == 1
            assert page.get_by_text("표시 보류", exact=True).count() >= 1
            assert page.locator(".d13-badge").filter(has_text="정상 조회 · 결과 0건").count() == 1
            assert page.locator(".d13-badge").filter(has_text="원천 장애").count() == 1
            assert page.locator("body").evaluate("el => el.scrollWidth <= window.innerWidth")
            assert page.locator('.d13-app.d13-variant-b').count()==1
            assert page.get_by_text('peak',exact=True).count()==1
            assert page.locator('.d13-axis-list li').count()==7
            assert page.locator('.d13-grid .d13-row-expand[open]').count()==0
            page.screenshot(path=str(output / "d13-b-mono-1440-react.png"), full_page=True)
            page.locator('.d13-grid .d13-row-expand summary').first.click()
            assert page.locator('.d13-grid .d13-row-expand[open]').count()==1
            assert page.get_by_text('다음 행동').count()>=1
            opener = page.get_by_role('button', name='법적 적용 근거 상세')
            opener.focus(); opener.click()
            dialog = page.get_by_role('dialog',name='법적 적용성 근거 상세')
            assert dialog.is_visible()
            page.keyboard.press('Escape')
            assert not dialog.is_visible()
            assert opener.evaluate('el => document.activeElement === el')
            confirm = page.get_by_role('button', name='검토 메모로 이동')
            assert confirm.is_disabled()
            page.get_by_role('checkbox', name='미확인 근거를 확인했습니다').check()
            assert confirm.is_enabled()
            assert page.get_by_role('heading',name='공통 컨트롤 · 합성 동작 예시').is_visible()
            page.screenshot(path=str(output / "d13-b-expanded-exception-1440-react.png"), full_page=True)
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
    print("D13 built React 1440px A/B and state smoke PASS")
