"""Finance workspace smoke test against the built frontend and real local API."""
from pathlib import Path
from http.server import ThreadingHTTPServer
from threading import Thread
import os
from playwright.sync_api import sync_playwright, expect
from services.review_ui.server import Handler

def main():
    out = Path(os.environ.get("PF_UX_OUTPUT", "../finance-ux-review"))
    out.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 18771), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.environ.get("D4_CHROMIUM_EXECUTABLE") or None)
            page = browser.new_page(viewport={"width": 1440, "height": 1000})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto("http://127.0.0.1:18771/#/finance")
            page.locator(".cv-finance-modes button").nth(1).click()
            expect(page.locator(".pf-action-row")).to_be_visible(timeout=30000)
            page.locator(".pf-summary-controls details summary").click()
            page.on("dialog", lambda dialog: dialog.accept())
            page.locator(".pf-summary-controls details button").click()
            expect(page.locator('.pf-analysis-grid').locator('form')).to_be_visible(timeout=30000)
            page.wait_for_timeout(1500)
            if not page.locator('#finance-summary').is_visible():
                button = page.locator('.pf-primary')
                if button.is_enabled():
                    button.click()
            expect(page.locator("#finance-summary")).to_be_visible(timeout=30000)
            print(page.locator("body").inner_text()[:5000])
            page.screenshot(path=str(out / "01-business.png"), full_page=True)
            rate = page.locator('.pf-analysis-grid input[name=rate]')
            old_rate = int(rate.input_value())
            rate.fill(str(old_rate + 100))
            expect(page.locator('#finance-summary')).to_be_hidden()
            page.locator('.pf-primary').click()
            expect(page.locator('#finance-summary')).to_be_visible(timeout=30000)
            expect(rate).to_have_value(str(old_rate + 100))
            page.locator(".pf-tabs button").nth(1).click()
            expect(page.locator(".peak-cashflow-chart")).to_be_visible()
            month = page.locator(".peak-cashflow-chart svg [role=button]").nth(15)
            month.click()
            expect(month).to_have_attribute("aria-pressed", "true")
            expect(page.locator(".peak-finance-ledger tr.pf-selected")).to_be_visible()
            page.locator(".peak-finance-ledger tr.pf-selected button").click()
            expect(page.locator(".cv-ledger-detail")).to_be_visible()
            page.screenshot(path=str(out / "02-cashflow.png"), full_page=True)
            page.locator(".pf-tabs button").nth(2).click()
            expect(page.locator(".pf-scenario-select select")).to_be_visible()
            compare = page.locator('.pf-workspace button').filter(has_text='기준안과 수정안 비교하기')
            expect(compare).to_be_enabled(timeout=30000)
            compare.click()
            expect(page.get_by_role("table", name="월별 차이 (원)")).to_be_visible(timeout=30000)
            page.screenshot(path=str(out / "03-scenario.png"), full_page=True)
            page.locator(".pf-scenario-select select").select_option("reverse")
            expect(page).to_have_url("http://127.0.0.1:18771/#/reverse")
            page.screenshot(path=str(out / "04-reverse.png"), full_page=True)
            page.locator(".pf-tabs button").first.click()
            expect(page.locator("#finance-summary")).to_be_visible()
            page.locator(".pf-action-row button").first.click()
            expect(page.locator("#finance-detailed-inputs")).to_be_visible()
            page.locator("#finance-detailed-inputs button").first.click()
            expect(page.locator("#finance-detailed-inputs")).to_be_hidden()
            assert not errors, errors
            print("Finance workspace browser checks passed")
            browser.close()
    finally:
        server.shutdown()

if __name__ == "__main__":
    main()
