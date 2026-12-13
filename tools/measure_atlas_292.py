"""Local Chrome/HTTP #292 comparison. Synthetic GIS; never targets production."""
import argparse
from contextlib import ExitStack
from pathlib import Path
from threading import Thread, Event, Lock
from time import perf_counter, sleep
from urllib.parse import urlsplit
from unittest.mock import patch
import json
import math
import os
from contextlib import contextmanager
from contextvars import ContextVar
import subprocess
from tempfile import TemporaryDirectory
import psutil
from shapely.geometry import box, mapping, shape
from playwright.sync_api import sync_playwright
from services.review_ui.server import create_server
from services.review_ui.alpha_access import AlphaAccess
from tests.atlas_parcel_fixture import FixtureHandler
from tests.atlas_layers_fixture import create_index, outlines, CANDIDATE
from tests.site_identity_fixture import use_synthetic_catalog
from services.review_ui.atlas_buildings import query as buildings

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', type=Path, default=ROOT / 'frontend/dist')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--local-postgis', action='store_true', help='Use URF_292_TEST_DSN (disposable loopback DB only)')
    parser.add_argument('--container', help='Optional local Docker container for CPU/RSS sampling')
    args = parser.parse_args()
    delay = ContextVar('synthetic_delay', default=0)
    dsn = os.environ.get('URF_292_TEST_DSN') if args.local_postgis else None
    if args.local_postgis:
        import psycopg
        from psycopg.conninfo import conninfo_to_dict
        config = conninfo_to_dict(dsn or '')
        if config.get('host') != '127.0.0.1' or config.get('dbname') != 'peak292':
            parser.error('Only explicitly named disposable loopback database peak292 is accepted')
        os.environ['URF_SOURCE_GEO_POSTGRES_DSN'] = dsn
    db_samples, container_samples = [], []
    args.output.mkdir(parents=True, exist_ok=True)
    records, lock = [], Lock()
    slow_started = Event()

    class MeasuredHandler(FixtureHandler):
        def log_message(self, *_):
            pass

        def send_response(self, code, message=None):
            self.measured_status = code
            return super().send_response(code, message)

        def send_header(self, key, value):
            if key.lower() == 'content-length':
                self.measured_bytes = int(value)
            return super().send_header(key, value)

        def handle_one_request(self):
            started = perf_counter()
            try:
                return super().handle_one_request()
            except (ConnectionError, OSError):
                pass  # A deliberate browser abort; the handler's finally still releases leases.
            finally:
                path = getattr(self, 'path', '')
                if path.startswith('/api/'):
                    with lock:
                        records.append(dict(path=path, status=getattr(self, 'measured_status', None),
                                            response_body_bytes=getattr(self, 'measured_bytes', 0),
                                            server_ms=(perf_counter()-started)*1000, finished_at=perf_counter(),
                                            owner=getattr(self, 'alpha_workspace', None)))

    from services.review_ui.planning_postgres import query as actual_planning
    from services.review_ui.source_geo_postgres import connection as actual_connection
    @contextmanager
    def delayed_connection():
        with actual_connection() as raw:
            class Delayed:
                def execute(self, sql, params=()):
                    result = raw.execute(sql, params)
                    # Keep real snapshot/timeout/SQL/pool; inject reproducible DB occupancy.
                    if sql.startswith('SET LOCAL statement_timeout'):
                        raw.execute('SELECT pg_sleep(%s) /* peak292-' + ('slow' if delay.get() >= 1 else 'normal') + ' */', (delay.get(),))
                    return result
            yield Delayed()

    # Deterministic synthetic GIS, optionally through real planning SQL and PostGIS.

    def planning(layers, *, geometry=None, **_):
        if 'LT_C_UQ123' in layers:
            slow_started.set()
        seconds = 0.40 if 'LT_C_UQ123' not in layers else 1.0
        if dsn:
            token = delay.set(seconds)
            try:
                return actual_planning(layers, geometry=geometry, **_)
            finally:
                delay.reset(token)
        sleep(seconds)
        bounds = shape(geometry).bounds if geometry else (126.85, 37.5, 126.86, 37.51)
        return [dict(type='FeatureCollection', state='no_result' if layer == 'LT_C_UQ121' else 'ok',
                     layer=layer, source='synthetic-only', coverage='full', observed_at=None,
                     reference_date=None, dataset_edition='synthetic-292', partial_reasons=[],
                     features=[] if layer == 'LT_C_UQ121' else [dict(type='Feature',
                         properties=dict(label='Synthetic planning', provider_id=layer), geometry=mapping(box(*bounds)))])
                for layer in layers]

    process = psutil.Process()
    rss = []
    stop = Event()
    def sample():
        observer = psycopg.connect(dsn, autocommit=True, application_name='peak292-observer') if dsn else None
        try:
            while not stop.wait(.025):
                rss.append(process.memory_info().rss)
                if observer:
                    db_samples.append(observer.execute("SELECT count(*), count(*) FILTER(WHERE state='active') FROM pg_stat_activity WHERE application_name='peak292-reader'").fetchone())
        finally:
            if observer:
                observer.close()

    def container_sample():
        while not stop.is_set():
            value = subprocess.run(['docker','stats','--no-stream','--format','{{json .}}',args.container], capture_output=True, text=True, timeout=15)
            if value.returncode == 0:
                container_samples.append(json.loads(value.stdout))
            if stop.wait(.3):
                break
    sampler = Thread(target=sample, daemon=True)
    with ExitStack() as stack:
        index = Path(stack.enter_context(TemporaryDirectory())) / 'buildings.sqlite'
        create_index(index)
        stack.enter_context(use_synthetic_catalog())
        if dsn:
            stack.enter_context(patch('services.review_ui.planning_postgres.connection', delayed_connection))
        stack.enter_context(patch('services.review_ui.server.REACT_BUILD', args.build.resolve()))
        stack.enter_context(patch('services.review_ui.atlas_parcels.candidate_response', side_effect=outlines))
        stack.enter_context(patch('services.review_ui.server.query_buildings', side_effect=lambda qs, *, map_view=False: buildings(qs, index, map_view=map_view)))
        stack.enter_context(patch('services.review_ui.planning_postgres.query', side_effect=planning))
        # Choose an ephemeral loopback port first, then configure its explicit Alpha origin.
        service = stack.enter_context(create_server('127.0.0.1', 0, management_memory=True))
        origin = f'http://127.0.0.1:{service.server_port}'
        alpha = AlphaAccess(origin, 'synthetic-292-proxy-token-000000000000000100000000', 'synthetic-292-workspace-secret-0000000000100000000')
        from services.review_ui.request_capacity import RequestCapacity
        service.alpha_access, service.allowed_origins = alpha, frozenset((origin,))
        service.alpha_stores, service.alpha_active, service.alpha_request_slots = {}, {}, RequestCapacity(8)
        service.RequestHandlerClass = MeasuredHandler
        thread = Thread(target=service.serve_forever, daemon=True)
        thread.start()
        stack.callback(thread.join, 5)
        stack.callback(service.shutdown)
        with sync_playwright() as pw, ExitStack() as browsers:
            browser = pw.chromium.launch(channel='chrome', headless=True, args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
            browsers.callback(browser.close)
            context = browser.new_context(viewport=dict(width=1440, height=1000), extra_http_headers={'X-Peak-Proxy-Token': 'synthetic-292-proxy-token-000000000000000100000000'})
            page = context.new_page()
            errors, net, failed = [], [], []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('requestfailed', lambda req: failed.append(dict(path=urlsplit(req.url).path, url=req.url, error=req.failure)))
            def finished(req):
                if '/api/' in req.url:
                    net.append(dict(path=urlsplit(req.url).path, ms=req.timing['responseEnd'], sizes=req.sizes()))
            page.on('requestfinished', finished)
            page.goto(origin + '/#/atlas')
            section = page.locator('section[aria-labelledby="parcel-map-title"]')
            canvas = section.locator('.maplibregl-canvas')
            try:
                canvas.wait_for()
                search = page.get_by_role('searchbox', name='사업명, 지역, 주소 또는 PNU 검색')
                search.fill(CANDIDATE)
                search.press('Enter')
                page.get_by_role('button', name='선택 해제', exact=True).wait_for(timeout=20000)
                page.get_by_role('button', name='선택 해제', exact=True).click()
                page.wait_for_timeout(1500)
                # Another real cookie jar performs ordinary catalog reads during the map actions.
                other = browser.new_context(extra_http_headers={'X-Peak-Proxy-Token': 'synthetic-292-proxy-token-000000000000000100000000'})
                other.request.get(origin + '/')
                other_samples = []
                cpu0 = process.cpu_times()
                start = perf_counter()
                sampler.start()
                container_thread = Thread(target=container_sample, daemon=True) if args.container else None
                if container_thread:
                    container_thread.start()
                warmup_details = [dict(path=r['path'], status=r['status'], response_body_bytes=r['response_body_bytes'], server_ms=r['server_ms'])
                                  for r in records if '/parcel-details' in r['path']]
                records.clear(); net.clear(); failed.clear()
                # Zoom, toggle, small repeated pans inside a pending snapped buffer, select.
                section.get_by_role('button', name='확대', exact=True).click()
                for _ in range(3):
                    rect = canvas.bounding_box()
                    x, y = rect['x'] + rect['width']/2, rect['y'] + rect['height']/2
                    page.mouse.move(x,y); page.mouse.down(); page.mouse.move(x+4,y,steps=1); page.mouse.up()
                    before=perf_counter()
                    response=other.request.get(origin + '/api/atlas/catalog?page_size=1')
                    other_samples.append(dict(status=response.status, ms=(perf_counter()-before)*1000))
                    page.wait_for_timeout(70)
                section.get_by_role('button', name='레이어', exact=False).click()
                panel = page.locator('#atlas-layer-settings')
                panel.get_by_role('checkbox', name='경관지구', exact=True).check()
                panel.get_by_role('checkbox', name='고도지구', exact=True).check()
                page.wait_for_timeout(150)
                assert slow_started.is_set(), 'slow query must start before transport abort'
                panel.get_by_role('checkbox', name='고도지구', exact=True).uncheck()
                aborted_at = perf_counter()
                active_after_abort = None
                if dsn:
                    with psycopg.connect(dsn, autocommit=True, application_name='peak292-cancel-observer') as observer:
                        active_after_abort = observer.execute("SELECT count(*) FROM pg_stat_activity WHERE application_name='peak292-reader' AND state='active' AND query LIKE '%%peak292-slow%%'").fetchone()[0]
                page.wait_for_timeout(1200)
                page.keyboard.press('Escape')
                # Click the visible parcel at the map center after moving/zooming.
                rect=canvas.bounding_box()
                canvas.click(position=dict(x=rect['width']/2,y=rect['height']/2))
                page.wait_for_timeout(1400)
                page.screenshot(path=str(args.output/'map.png'), full_page=True)
                wall=perf_counter()-start
                cpu1=process.cpu_times()
                stop.set(); sampler.join(2)
                if container_thread:
                    container_thread.join(16)
                canceled=[r for r in records if 'LT_C_UQ123' in r['path']]
                owners={owner: f'workspace-{i+1}' for i,owner in enumerate(dict.fromkeys(r['owner'] for r in records if r['owner']))}
                for r in records:
                    r['owner']=owners.get(r['owner'])
                after_abort_ms=[(r['finished_at']-aborted_at)*1000 for r in canceled]
                for r in records:
                    r.pop('finished_at', None)
                durations=sorted(r['ms'] for r in net)
                summary=dict(kind='actual Chrome + loopback HTTP; synthetic GIS; ' + ('real PostGIS SQL with injected DB delay' if dsn else 'no DB'),
                    warmup_selection_details=warmup_details,
                    requests=len(records), browser_completed=len(net), response_body_bytes=sum(r['response_body_bytes'] for r in records),
                    browser_response_body_bytes=sum(r['sizes']['responseBodySize'] for r in net),
                    browser_response_wire_bytes=sum(r['sizes']['responseBodySize']+r['sizes']['responseHeadersSize'] for r in net),
                    p95_completed_http_ms=durations[math.ceil(len(durations)*.95)-1] if durations else None,
                    http_503=sum(r['status']==503 for r in records),
                    cpu_ms=(cpu1.user+cpu1.system-cpu0.user-cpu0.system)*1000,
                    rss_peak_bytes=max(rss), wall_ms=wall*1000, other_workspace=other_samples,
                    canceled_slow_layer_server_ms=[r['server_ms'] for r in canceled],
                    slow_query_active_after_transport_abort=active_after_abort,
                    slow_handler_remaining_after_abort_ms=after_abort_ms,
                    browser_failed=failed,
                    remaining_active=dict(service.alpha_request_slots._active), errors=errors,
                    db_connections_peak=max((r[0] for r in db_samples),default=None),
                    db_active_peak=max((r[1] for r in db_samples),default=None),
                    container_samples=container_samples,
                    records=records, completed=net)
                (args.output/'metrics.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
                print(json.dumps({k:v for k,v in summary.items() if k not in ('records','completed','browser_failed','container_samples')},ensure_ascii=False))
                assert not errors and not summary['http_503']
                assert len({r['owner'] for r in records if r['owner']}) == 2
                if dsn:
                    from services.review_ui.source_geo_postgres import _pool
                    _pool.close_idle()
            except Exception:
                page.screenshot(path=str(args.output/'failure.png'), full_page=True)
                print(json.dumps(dict(errors=errors, body=page.locator('body').inner_text()[-5000:]), ensure_ascii=True))
                raise
            finally:
                stop.set()


if __name__ == '__main__':
    main()
