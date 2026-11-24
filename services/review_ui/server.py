"""Same-origin loopback UI over the existing X1 API. Run from repository root."""
import argparse
import os
import re
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit, parse_qs
from services.x1_consumer.api import Handler as ApiHandler
from services.x1_consumer.sessions import SessionError

REACT_BUILD = Path(__file__).resolve().parents[2] / 'frontend' / 'dist'
REACT_ASSET = re.compile(r'/assets/([A-Za-z0-9_-]+\.(js|css|otf|woff2))')
DESIGN_ASSET = re.compile(r'/design/(peak-v03|peak-v04)/([a-z][a-z0-9-]*\.(svg|png))')
STORE_INIT = Lock()
RISK_ROUTE = re.compile(r'/api/x1/sessions/([a-f0-9]{32})/risk/(baseline|run|result)')
SALES_TIMING_ROUTE = re.compile(r'/api/x1/sessions/([a-f0-9]{32})/sales-timing')


class Handler(ApiHandler):
    def store(self):
        with STORE_INIT:
            return super().store()

    def risk_request(self, match, *, read=False):
        session_id, action = match.groups()
        try:
            self.check_origin()
            if urlsplit(self.path).query:
                raise SessionError('invalid_query')
            if read:
                if action != 'baseline':
                    raise SessionError('not_found', 404)
                return self.respond(200, self.store().risk_baseline(session_id))
            if action == 'baseline':
                raise SessionError('not_found', 404)
            body = self.read_body()
            required = {'baseline', 'operation_id'}
            if action == 'run':
                required |= {'variable', 'values', 'goal'}
            if (set(body) != required or not isinstance(body['baseline'], dict)
                    or body['baseline'].get('session_id') != session_id):
                raise SessionError('invalid_risk_request')
            store = self.store()
            baseline, operation_id = body['baseline'], body['operation_id']
            if action == 'run':
                group = store.run_risk(baseline, operation_id, body['variable'], body['values'], goal=body['goal'])
            else:
                group = store.get_risk(baseline, operation_id)
            self.respond(200, group)
        except ConnectionError:
            # The caller may have left Risk while RS1 was running.
            return
        except SessionError as error:
            self.respond(error.status, {'error': error.code})
        except (ValueError, RecursionError):
            self.respond(400, {'error': 'invalid_risk_request'})
        except Exception:
            self.respond(500, {'error': 'risk_operation_failed'})

    def sales_timing_request(self, session_id):
        from .sales_timing import run_pair
        try:
            self.check_origin()
            if urlsplit(self.path).query:
                raise SessionError('invalid_query')
            body = self.read_body()
            if set(body) != {'event_version', 'inputs'} or type(body['event_version']) is not int:
                raise SessionError('sales_timing_invalid_input')
            store = self.store()
            current = store.get(session_id)
            if current['event_version'] != body['event_version']:
                raise SessionError('sales_timing_session_changed', 409)
            result = run_pair(current['view'], body['inputs'])
            if store.get(session_id)['event_version'] != current['event_version']:
                raise SessionError('sales_timing_session_changed', 409)
            self.respond(200, dict(**result, session_id=session_id, event_version=current['event_version'],
                                  source_snapshot=current['view']['snapshot_id']))
        except ConnectionError:
            return
        except SessionError as error:
            self.respond(error.status, {'error': error.code})
        except ValueError as error:
            code = str(error)
            self.respond(422, {'error': code if code.startswith('sales_timing_') else 'sales_timing_invalid_input'})
        except Exception:
            self.respond(500, {'error': 'sales_timing_calculation_failed'})

    def do_POST(self):
        if match := SALES_TIMING_ROUTE.fullmatch(urlsplit(self.path).path):
            return self.sales_timing_request(match[1])
        if match := RISK_ROUTE.fullmatch(urlsplit(self.path).path):
            return self.risk_request(match)
        if urlsplit(self.path).path!='/api/review/sessions':return super().do_POST()
        try:
            self.check_origin()
            if urlsplit(self.path).query:raise SessionError('invalid_query')
            from .selection import build_rebound, build_selected, select_source
            body = self.read_body()
            has_rebinding = 'rebinding' in body
            rebinding = body.pop('rebinding', None)
            if has_rebinding and (not isinstance(rebinding, dict)
                    or set(rebinding) != {'origin_session_id', 'origin_event_version', 'operation_id'}):
                raise SessionError('invalid_rebind_request')
            source, context = select_source(body)
            store = self.store()
            if has_rebinding:
                result = store.rebind(rebinding['origin_session_id'], rebinding['origin_event_version'],
                    rebinding['operation_id'], context, lambda origin: build_rebound(source, origin))
                result['rebinding'] = rebinding
            else:
                result = store.create(build=lambda: build_selected(source))
            self.respond(201, {**result, 'source_selection': context})
        except SessionError as e:self.respond(e.status,{'error':e.code})
        except Exception:self.respond(500,{'error':'source_selection_failed'})

    def do_GET(self):
        parsed=urlsplit(self.path)
        if match := RISK_ROUTE.fullmatch(parsed.path):
            return self.risk_request(match, read=True)
        # Internal fictional scenario lab, isolated from B1 and production UI.
        if parsed.path in ('/sp2.html', '/api/atlas/sp2-synthetic-reference'):
            if os.environ.get('SP2_ENABLE_SYNTHETIC_REFERENCE') != '1':
                return self.respond(404, {'error': 'not_found'})
            if parsed.path == '/sp2.html':
                if parsed.query:
                    return self.respond(400, {'error': 'invalid_synthetic_query'})
                return self.send_ui_file(REACT_BUILD / 'sp2.html', 'text/html', entrypoint=True)
            query = parse_qs(parsed.query, keep_blank_values=True)
            if set(query) != {'scenario'} or len(query['scenario']) != 1 or not query['scenario'][0]:
                return self.respond(400, {'error': 'invalid_synthetic_query'})
            from .project_reference import ReferenceBlocked
            from .sp2_synthetic_fixture import scenario_reference
            try:
                result = scenario_reference(query['scenario'][0])
            except ReferenceBlocked as error:
                code = str(error)
                status = 400 if code == 'unknown_synthetic_scenario' else 422
                return self.respond(status, {'error': code})
            return self.respond(200, result)
        if parsed.path == '/api/atlas/reference-wfs':
            from .reference_wms import preview_enabled
            if not preview_enabled():
                return self.respond(404, {'error': 'not_found'})
            if parsed.query:
                return self.respond(400, {'error': 'invalid_wfs_query'})
            from .reference_wfs import WfsUnavailable, get_district_reference
            try:
                reference = get_district_reference()
            except WfsUnavailable as error:
                return self.respond(error.status, {'error': str(error)})
            return self.respond(200, reference)
        if parsed.path == '/api/atlas/reference-wms':
            from .reference_wms import (
                InvalidTile, WmsUnavailable, get_map_png, parse_bbox, preview_enabled,
            )
            if not preview_enabled():
                return self.respond(404, {'error': 'not_found'})
            try:
                bbox = parse_bbox(parsed.query)
                png = get_map_png(bbox)
            except InvalidTile:
                return self.respond(400, {'error': 'invalid_wms_bbox'})
            except WmsUnavailable as error:
                status = 503 if str(error) == 'credential_missing' else 502
                return self.respond(status, {'error': 'wms_unavailable' if status == 503 else 'wms_failed'})
            self.send_response(200)
            self.send_header('Content-Type', 'image/png')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
            self.send_header('Content-Length', str(len(png)))
            self.end_headers()
            self.wfile.write(png)
            return
        if parsed.path=='/api/review/source':
            from .sources import inspect
            query=parse_qs(parsed.query)
            if set(query)-{'case'} or len(query.get('case',['mock']))!=1:
                return self.respond(400,{'error':'invalid_source_query'})
            try:return self.respond(200,inspect(query.get('case',['mock'])[0]))
            except ValueError:return self.respond(400,{'error':'invalid_source_case'})
        if parsed.path == '/':
            return self.send_ui_file(REACT_BUILD / 'index.html', 'text/html', entrypoint=True)
        if match := DESIGN_ASSET.fullmatch(parsed.path):
            return self.send_ui_file(REACT_BUILD / 'design' / match[1] / match[2], 'image/svg+xml' if match[3] == 'svg' else 'image/png')
        if match := REACT_ASSET.fullmatch(parsed.path):
            content_type = {'js': 'text/javascript', 'css': 'text/css', 'otf': 'font/otf', 'woff2': 'font/woff2'}[match[2]]
            return self.send_ui_file(REACT_BUILD / 'assets' / match[1], content_type)
        return super().do_GET()

    def send_ui_file(self, path, content_type, *, entrypoint=False):
        try:
            body = path.read_bytes()
        except FileNotFoundError:
            if entrypoint:
                return self.respond(503, {'error': 'frontend_not_built'})
            return self.respond(404, {'error': 'not_found'})
        self.send_response(200)
        self.send_header('Content-Type', content_type + '; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8767)
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'Review UI: http://127.0.0.1:{server.server_port}/', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
