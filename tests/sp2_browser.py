"""SP2 actual Chrome replay of the isolated, fictional-only React MapLibre entrypoint."""
import argparse
import json
import os
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

from services.review_ui.server import Handler

API = "/api/atlas/sp2-synthetic-reference"


def run_browser(page, origin, evidence):
    external = []
    api_requests = []

    def watch(request):
        if not request.url.startswith(origin + "/"):
            external.append(request.url)
        if API in request.url:
            api_requests.append(request.url)

    page.on("request", watch)
    page.on("console", lambda msg: print("SP2-CONSOLE", msg.type, msg.text[:500], flush=True) if msg.type == "error" else None)
    page.on("pageerror", lambda error: print("SP2-PAGEERROR", str(error)[:800], flush=True))
    response = page.goto(origin + "/sp2.html")
    assert response and response.status == 200
    region = page.get_by_role("region", name="SP2 합성 참고 도형 지도")
    expect(region.get_by_text("합성 Polygon·경계선·파생 Point 렌더링 확인")).to_be_visible(timeout=26000)
    expect(region.locator("canvas.maplibregl-canvas")).to_have_count(1)
    assert len(api_requests) == 1
    with page.expect_response("**" + API + "?scenario=concave") as response:
        page.locator("#scenario").select_option("concave")
    assert response.value.ok
    expect(region.get_by_text("합성 Polygon·경계선·파생 Point 렌더링 확인")).to_be_visible(timeout=15000)
    for scenario in ("hole", "multipolygon"):
        with page.expect_response("**" + API + "?scenario=" + scenario) as reply:
            page.locator("#scenario").select_option(scenario)
        assert reply.value.ok
        expect(region.get_by_text("합성 Polygon·경계선·파생 Point 렌더링 확인")).to_be_visible(timeout=15000)
    region.screenshot(path=evidence / "sp2-synthetic-multipolygon.png")
    page.get_by_role("button", name="합성 대표점 선택").click()
    expect(region.get_by_text("선택한 합성 Site: mock:sp2:alpha")).to_be_visible()
    print("PASS real Chrome synthetic fill/line/point + convex/concave/hole/MultiPolygon", flush=True)

    blocked = {
        "rights_revoked": "rights_not_granted",
        "rights_unknown": "rights_not_granted",
        "mixed_site": "site_mismatch",
        "stale": "stale_snapshot",
        "invalid_crs": "unverified_crs",
        "invalid_polygon": "invalid_polygon",
    }
    for scenario, reason in blocked.items():
        with page.expect_response("**" + API + "?scenario=" + scenario) as reply:
            page.locator("#scenario").select_option(scenario)
        assert reply.value.status == 422 and reply.value.json() == {"error": reason}
        expect(page.get_by_text("합성 도형 차단: " + reason, exact=False)).to_be_visible()
        expect(page.get_by_text("합성 후보 목록: mock:sp2:alpha", exact=False)).to_be_visible()
        expect(region).to_have_count(0)
    print("PASS 6 blocked/invalid scenarios never render geometry, list fallback preserved", flush=True)

    with page.expect_response("**" + API + "?scenario=valid"):
        page.locator("#scenario").select_option("valid")
    expect(region.get_by_text("합성 Polygon·경계선·파생 Point 렌더링 확인")).to_be_visible(timeout=15000)
    canvas = region.locator("canvas.maplibregl-canvas")
    canvas.evaluate("""canvas => {
      const context = canvas.getContext('webgl2') || canvas.getContext('webgl');
      context.getExtension('WEBGL_lose_context').loseContext();
    }""")
    expect(page.get_by_text("합성 지도 렌더 실패 · 목록 fallback")).to_be_visible(timeout=15000)
    expect(page.get_by_text("합성 후보 목록: mock:sp2:alpha", exact=False)).to_be_visible()
    assert not external, external
    print("PASS WebGL context loss → list fallback; no external/network source requests", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    with patch.dict(os.environ, {"SP2_ENABLE_SYNTHETIC_REFERENCE": "1"}):
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        channel="chrome", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
                    page = browser.new_page(viewport={"width": 1200, "height": 900})
                    run_browser(page, "http://127.0.0.1:" + str(server.server_port), args.evidence)
                    browser.close()
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    main()
