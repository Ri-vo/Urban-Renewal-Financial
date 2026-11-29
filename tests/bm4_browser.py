"""Replay the Atlas reference preview in Chrome. Live mode is explicit and local."""
import argparse
from base64 import b64encode
from contextlib import nullcontext
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import struct
import sys
from threading import Thread
from unittest.mock import patch
from urllib.parse import urlsplit
import zlib

from playwright.sync_api import Error, expect, sync_playwright

from services.review_ui.server import Handler
from tests.fm1_browser import choose_source
from tests.test_reference_wfs import PATH, upstream_fixture, upstream_response

OPEN = "참고 지도 열기 (내부 실험)"
CLOSE = "참고 지도 닫기"
WMS = "/api/atlas/reference-wms"
REGION = "구로구 주변 행정구 참고 지도"
RECORDED = "seoul:OA-22856:1081"


def fixture_png():
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 256, 256, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress((b"\0" + b"\x34\x75\x9e" * 256) * 256)) + chunk(b"IEND", b""))


def map_ready(page, label):
    region = page.get_by_role("region", name=REGION)
    canvas = region.locator("canvas")
    expect(region.get_by_text(label, exact=False)).to_be_visible()
    canvas.scroll_into_view_if_needed()
    expect(region.get_by_text("행정구 참고 지도를 불러오는 중입니다.")).to_have_count(0, timeout=27000)
    expect(region.get_by_text("기준 판본 미확인", exact=False)).to_be_visible()
    expect(region.get_by_text("VWorld / 국토교통부", exact=False)).to_be_visible()
    expect(page.locator("canvas.maplibregl-canvas")).to_have_count(1)
    return canvas


def vector_pixels(page, png, coordinates):
    points = [point for polygon in coordinates for ring in polygon for point in ring]
    bounds = [min(p[0] for p in points), min(p[1] for p in points),
              max(p[0] for p in points), max(p[1] for p in points)]
    metrics = page.evaluate("""async ({ png, bounds }) => {
      const bytes = Uint8Array.from(atob(png), c => c.charCodeAt(0));
      const image = await createImageBitmap(new Blob([bytes], {type: 'image/png'}));
      const canvas = document.createElement('canvas');
      canvas.width = image.width;
      canvas.height = image.height;
      const context = canvas.getContext('2d');
      context.drawImage(image, 0, 0);
      const { data } = context.getImageData(0, 0, canvas.width, canvas.height);
      const scale = 512 * 2**10.6;
      const mercY = lat => Math.asinh(Math.tan(lat * Math.PI / 180));
      const x = lon => canvas.width / 2 + (lon - 126.858) * scale / 360;
      const y = lat => canvas.height / 2 - (mercY(lat) - mercY(37.495)) * scale / (2 * Math.PI);
      let fill = 0, line = 0, outside = 0;
      for (let j = 0; j < canvas.height; j++) {
        for (let i = 0; i < canvas.width; i++) {
          const index = 4 * (j * canvas.width + i);
          const [r, g, b] = data.subarray(index, index + 3);
          const matches = (rgb, tolerance) =>
            Math.max(...[r, g, b].map((v, k) => Math.abs(v - rgb[k]))) <= tolerance;
          const isFill = matches([186, 213, 218], 6);
          const isLine = matches([33, 87, 95], 8);
          if (!(isFill || isLine)) continue;
          if (i < x(bounds[0]) - 4 || i > x(bounds[2]) + 4 ||
              j < y(bounds[3]) - 4 || j > y(bounds[1]) + 4) outside++;
          else if (isFill) fill++;
          else line++;
        }
      }
      return { fill, line, outside };
    }""", {"png": b64encode(png).decode(), "bounds": bounds})
    assert metrics["fill"] > 100 and metrics["line"] > 20 and metrics["outside"] <= 5, metrics
    return bounds, metrics


def recorded(page):
    choose_source(page, "timeout")
    page.get_by_role("button", name="기록자료를 명시적으로 열기").click()
    inspector = page.get_by_role("complementary", name="선택한 사업지 상세")
    expect(inspector.get_by_text("위치 미확인", exact=False)).to_be_visible()
    expect(inspector.get_by_text(f"사업지 ID {RECORDED}", exact=False)).to_have_count(1)
    expect(page.locator(".maplibregl-marker")).to_have_count(0)
    listing = page.get_by_role("list", name="검토할 사업지")
    selected = listing.locator('button[aria-pressed="true"]')
    expect(selected).to_have_count(1)
    name = selected.locator("strong").inner_text()
    return listing.get_by_role("button", name=name, exact=False)


def connect_recorded(page, recorded_candidate):
    recorded_candidate.click()
    page.get_by_role("checkbox").check()
    with page.expect_response("**/api/review/sessions") as selected:
        page.get_by_role("button", name="이 사업지로 계획·수지 검토 시작").click()
    assert selected.value.status == 201
    reply = selected.value.json()
    assert reply["source_selection"]["site_id"] == RECORDED
    assert reply["view"]["legal_status"] == "needs_expert" and reply["view"]["result"] is None
    page.get_by_role("button", name="주장별 출처·조회일·범위 원문", exact=True).click()
    source_dialog = page.get_by_role("dialog", name="주장별 출처·조회일·범위 원문")
    expect(source_dialog.get_by_text("Rule OFF · 자동 법적 판정 꺼짐", exact=False)).to_be_visible()
    source_dialog.get_by_role("button", name="닫기", exact=True).click()
    expect(page.get_by_text("자동 법적 판정 꺼짐 · 법적 상한 미확인", exact=True)).to_have_count(1)
    page.get_by_role("button", name="명시적 가정 연결 · 재계산").click()
    expect(page.get_by_text("scenario_only · 명시 가정 계산", exact=False)).to_be_visible()


def workflow(page, origin, evidence, live):
    external, reference_requests = [], []

    def request_seen(request):
        if not request.url.startswith(origin + "/"):
            external.append(urlsplit(request.url).hostname)
        if urlsplit(request.url).path in (PATH, WMS):
            assert set(request.headers).isdisjoint({"authorization", "x-api-key"})
            reference_requests.append(urlsplit(request.url).path)

    page.on("request", request_seen)
    assert page.goto(origin).ok
    recorded_candidate = recorded(page)
    assert reference_requests == []
    with page.expect_response("**" + PATH) as received:
        page.get_by_role("button", name=OPEN).click()
    response = received.value
    assert response.ok and response.headers["cache-control"] == "no-store"
    payload = response.json()
    source = payload["source"]
    assert source["reference_only"] and source["source_edition"] is None
    assert source["crs"] == "EPSG:4326" and source["layer"] == "lt_c_adsigg_info"
    assert source["provider"] == "VWorld" and source["retrieved_at"].endswith("+00:00")
    feature, = payload["features"]
    assert feature["id"] == feature["properties"]["sig_cd"] == "11530"
    assert feature["geometry"]["type"] == "MultiPolygon"
    coords = feature["geometry"]["coordinates"]
    if live:
        assert os.environ["VWORLD_API_KEY"] not in response.text()
    canvas = map_ready(page, "WFS 벡터")
    bounds, pixels = vector_pixels(page, canvas.screenshot(animations="disabled"), coords)
    if live:
        bm2_bounds = [126.813012, 37.473188, 126.903198, 37.517775]
        assert all(abs(actual - expected) < .005 for actual, expected in zip(bounds, bm2_bounds)), bounds
    print("PASS", "live" if live else "fixture", "WFS", response.status,
          "positions", sum(len(ring) for polygon in coords for ring in polygon),
          "retrieved", source["retrieved_at"], "bounds", bounds, "rendered", pixels, flush=True)
    page.get_by_role("region", name=REGION).screenshot(path=evidence / "wfs-vector.png")
    assert reference_requests == [PATH]
    page.get_by_role("button", name=CLOSE).click()
    expect(canvas).to_have_count(0)
    expect(recorded_candidate).to_have_attribute("aria-pressed", "true")
    assert reference_requests == [PATH]

    if live:
        page.route("**" + PATH, lambda route: route.fulfill(status=502, json={"error": "forced_wfs_failure"}))
    with page.expect_response(lambda res: urlsplit(res.url).path == WMS and res.ok, timeout=30000) as tile:
        page.get_by_role("button", name=OPEN).click()
        if not live:
            # A ready vector map must also fall back on a rendering failure.
            canvas = map_ready(page, "WFS 벡터")
            canvas.evaluate("(c) => c.getContext('webgl2').getExtension('WEBGL_lose_context').loseContext()")
    assert tile.value.headers["content-type"] == "image/png"
    assert tile.value.body().startswith(b"\x89PNG\r\n\x1a\n")
    map_ready(page, "WMS 이미지")
    expect(page.get_by_text("WFS 벡터", exact=False)).to_have_count(0)
    page.get_by_role("region", name=REGION).screenshot(path=evidence / "wms-fallback.png")
    assert reference_requests[:2] == [PATH, PATH] and set(reference_requests[2:]) == {WMS}
    print("PASS close/reopen and", "forced retrieval failure → live WMS" if live else
          "WebGL context loss → fixture WMS", flush=True)
    page.get_by_role("button", name=CLOSE).click()
    expect(page.locator("canvas")).to_have_count(0)
    page.unroute("**" + PATH)

    page.route("**" + PATH, lambda route: route.fulfill(status=200, json={"type": "FeatureCollection", "features": []}))
    page.route("**" + WMS + "?*", lambda route: route.fulfill(status=502, json={"error": "forced_wms_failure"}))
    with page.expect_response(lambda res: urlsplit(res.url).path == WMS and res.status == 502):
        page.get_by_role("button", name=OPEN).click()
    expect(page.get_by_text("행정구 참고 지도를 표시하지 못했습니다.", exact=False)).to_be_visible()
    expect(recorded_candidate).to_be_enabled()
    expect(recorded_candidate).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name=CLOSE).click()
    connect_recorded(page, recorded_candidate)
    assert not external, external
    print("PASS invalid vector response → WMS failure → Recorded list, Finance scenario_only and Rule OFF", flush=True)


def stale_request(page, origin):
    pending = []

    def delay_first(route):
        if not pending:
            pending.append(route)
        else:
            route.continue_()

    page.route("**" + PATH, delay_first)
    page.goto(origin)
    with page.expect_request("**" + PATH):
        page.get_by_role("button", name=OPEN).click()
    page.get_by_role("button", name=CLOSE).click()
    with page.expect_response("**" + PATH) as response:
        page.get_by_role("button", name=OPEN).click()
    assert response.value.ok
    try:
        pending[0].fulfill(status=502, json={"error": "stale_first_request"})
    except Error:
        pass  # The closed component aborted the first request.
    map_ready(page, "WFS 벡터")
    expect(page.get_by_text("WMS 이미지", exact=False)).to_have_count(0)
    print("PASS closed request cannot replace a newly opened vector preview", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--live-env", type=Path, help="Run real WFS and WMS with this existing R3 .env")
    args = parser.parse_args()
    args.evidence.mkdir(parents=True, exist_ok=True)
    live = args.live_env is not None
    settings = {"ATLAS_ENABLE_REFERENCE_WMS": "1", "VWORLD_DOMAIN": "http://localhost"}
    if live:
        sys.path.insert(0, str(Path("experiments/r3-public-data-validation").resolve()))
        from config.env import load_credentials
        assert load_credentials(args.live_env)["VWORLD_API_KEY"]
        settings["v_world_api"] = os.environ["VWORLD_API_KEY"]
        providers = nullcontext()
    else:
        settings["v_world_api"] = "fixture-key"
        body = json.dumps(upstream_fixture()).encode()
        # Stub the WFS transport and WMS response independently.
        providers = patch.multiple("services.review_ui.reference_wms", get_map_png=lambda bbox: fixture_png())
    with patch.dict(os.environ, settings), providers:
        wfs = nullcontext() if live else patch("services.review_ui.reference_wfs.requests.get",
                                               side_effect=lambda *a, **k: upstream_response(body))
        with wfs, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            origin = f"http://127.0.0.1:{server.server_port}"
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(
                        channel="chrome", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
                    print("Chrome", browser.version, "Python", sys.version.split()[0], flush=True)
                    workflow(browser.new_page(viewport={"width": 1360, "height": 950}), origin, args.evidence, live)
                    if not live:
                        stale_request(browser.new_page(viewport={"width": 1360, "height": 950}), origin)
                    browser.close()
            finally:
                server.shutdown()
                thread.join()


if __name__ == "__main__":
    main()
