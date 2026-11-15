"""Offline React accessibility smoke: real browser + bundled axe-core, no NVDA claim."""
import json
import os
from pathlib import Path
import sys
import traceback
from datetime import datetime, timezone

from playwright.sync_api import sync_playwright
from tests.rt6_browser import review_server

ROOT = Path(__file__).resolve().parents[1]
AXE = ROOT / "frontend/node_modules/axe-core/axe.min.js"
ORIGIN = "http://127.0.0.1:8767"


def main():
    output = Path(sys.argv[1] if len(sys.argv) > 1 else "tmp/d4-accessibility")
    output.mkdir(parents=True, exist_ok=True)
    report = {
        "status": "not_run", "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "origin": ORIGIN, "engine": "Chromium Playwright + axe-core",
        "nvda": "not_run", "coverage": "observed states only; not all D4 screens",
        "states": [], "error": None,
    }
    try:
        if not AXE.is_file():
            raise RuntimeError("axe-core missing: run npm --prefix frontend install --no-save --package-lock=false axe-core")
        with review_server(), sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 900}, bypass_csp=True)  # Audit-only: allow injected axe-core; production CSP stays intact
                page.goto(ORIGIN, wait_until="networkidle")
                page.get_by_role("heading", name="정비사업 검토").wait_for()
                def audit(name):
                    page.add_script_tag(path=str(AXE))
                    result = page.evaluate("""async () => {
                      const r = await axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa']}});
                      return {violations: r.violations.map(v => ({
                        id: v.id, impact: v.impact, description: v.description,
                        nodes: v.nodes.map(n => ({target: n.target, failureSummary: n.failureSummary}))
                      })), passes: r.passes.length, incomplete: r.incomplete.length};
                    }""")
                    screenshot = name + ".png"
                    page.screenshot(path=str(output / screenshot), full_page=True)
                    report["states"].append({"name": name, "url": page.url,
                                             "screenshot": screenshot, **result})
                audit("landing")
                # Reuse the existing RT6 fixture workflow; never label this as all eight D4 screens.
                page.get_by_role("button", name="선택 / 새 검토").click()
                page.get_by_role("button", name="명시적 가정 연결 · 재계산").click()
                page.get_by_role("table", name="대안 월별 수지 (원)").wait_for()
                audit("calculated-finance")
                report["status"] = "failed" if any(s["violations"] for s in report["states"]) else "passed"
            finally:
                browser.close()
    except Exception:
        report["status"] = "error"
        report["error"] = traceback.format_exc()
    finally:
        (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        lines = ["# D4 accessibility automation", "", "Status: **" + report["status"] + "**",
                 "", "NVDA: **not run**. Only observed browser states were audited.",
                 "This is not eight-screen acceptance or WCAG certification.", ""]
        for state in report["states"]:
            lines.extend(["## " + state["name"], "Violations: " + str(len(state["violations"])),
                          "Incomplete checks: " + str(state["incomplete"]), ""])
            for violation in state["violations"]:
                lines.append("- " + violation["id"] + " (" + str(violation["impact"]) + "): " +
                             str(len(violation["nodes"])) + " nodes")
        if report["error"]:
            lines.extend(["", "## Execution error", "```", report["error"], "```"])
        (output / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("D4 accessibility:", report["status"], "report:", output / "report.json")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
