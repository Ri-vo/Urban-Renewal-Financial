"""Synthetic D4 v0.7 browser checks; does not run NVDA or certify WCAG."""
import json
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tmp/d4-prototype"
def main():
    OUT.mkdir(parents=True, exist_ok=True)
    report = {"nvda": "not_run", "fixture": "synthetic D4 v0.7", "checks": [], "status": "error"}
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            try:
                for width in [390, 768, 1440]:
                    page = browser.new_page(viewport={"width": width, "height": 900})
                    errors = []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.goto((ROOT / "docs/design/D4/prototype-v0.7.html").as_uri())
                    page.get_by_role("button", name="신길 B 검토 후보", exact=False).press("Enter")
                    expect(page.locator("#selected-candidate-heading")).to_be_focused()
                    trigger = page.get_by_role("button", name="근거 확인", exact=True)
                    trigger.press("Enter")
                    expect(page.locator("#evidence")).to_be_visible()
                    # Tab cannot leave the native modal.
                    for _ in range(3):
                        page.keyboard.press("Tab")
                        assert page.evaluate("document.querySelector('#evidence').contains(document.activeElement)")
                    page.keyboard.press("Escape")
                    expect(trigger).to_be_focused()
                    page.get_by_role("button", name="사전 검토 →", exact=True).press("Enter")
                    expect(page.locator("#main")).to_be_focused()
                    expect(page.get_by_role("heading", name="확인된 자료와 남은 검토")).to_be_visible()
                    page.screenshot(path=str(OUT / f"screening-{width}.png"), full_page=True)
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "whole-page overflow"
                    scroll = page.locator(".scroll")
                    if width == 390:
                        assert scroll.evaluate("(e) => e.scrollWidth > e.clientWidth")
                        scroll.focus()
                        page.keyboard.press("ArrowRight")
                        page.wait_for_timeout(250)
                        assert scroll.evaluate("(e) => e.scrollLeft > 0")
                    for state in ["loading","empty","error","outside"]:
                        page.locator("#state").select_option(state)
                        expect(page.locator("#state-announcement")).not_to_be_empty()
                        expect(page.locator(".matrix")).to_have_count(0)
                        expect(page.locator("#main .notice")).to_be_visible()
                        page.screenshot(path=str(OUT / f"{state}-{width}.png"), full_page=True)
                    for state in ["rights","recorded","stale","unsupported","missing","normal"]:
                        page.locator("#state").select_option(state)
                        expect(page.locator(".matrix")).to_be_visible()
                        if state == "stale":
                            expect(page.locator("#main")).to_contain_text("이전 값 숨김")
                        expect(page.locator("#main")).to_contain_text("Rule OFF")
                    page.get_by_role("button", name="← 탐색으로 복귀", exact=True).press("Enter")
                    if width == 390:
                        page.get_by_role("button", name="← 후보 목록으로", exact=True).press("Enter")
                    expect(page.locator(".candidate.selected")).to_be_visible()
                    assert not errors, errors
                    report["checks"].append({"width":width,"status":"passed","focus_dialog_states_scroll":True})
                    page.close()
                report["status"] = "passed"
            finally:
                browser.close()
    except Exception as e:
        report["error"] = repr(e)
        raise
    finally:
        (OUT / "report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
if __name__ == "__main__":
    main()
