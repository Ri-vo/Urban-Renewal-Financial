"""Serve the integrated Review UI and APIs from one origin."""
import argparse
import gzip
import json
import logging
import os
import re
import signal
import socket
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from time import monotonic
from traceback import extract_tb
from urllib.parse import urlsplit, parse_qs, urlencode
from services.x1_consumer.api import Handler as ApiHandler, decimal_json
from services.x1_consumer.sessions import SessionError

# Import these GIS handlers before the threaded server can trigger concurrent
# first-time imports of Shapely's interdependent geometry modules.
from .atlas_buildings import query as query_buildings
from .atlas_planning import PARCEL_NOTICES, parcel_intersections, parse_request, response_for
from .atlas_reference_parcels import query as query_reference_parcels
from .atlas_inventory_source import inventory_source
from .atlas_parcels import InventoryUnavailable

from . import atlas_reference_tiles, runtime
from .request_capacity import RequestCapacity
from .read_request import read_request, ReadRequestCancelled
from .reference_wms import InvalidTile, WmsUnavailable
from .alpha_access import (AccessError, AlphaAccess, MAX_ACTIVE_REQUESTS,
                           MAX_RESIDENT_STORES, MAX_SESSIONS_PER_WORKSPACE, STORE_IDLE_TTL)

REACT_BUILD = Path(__file__).resolve().parents[2] / 'frontend' / 'dist'
REACT_ASSET = re.compile(r'/assets/([A-Za-z0-9_-]+\.(js|css|otf|woff2))')
DESIGN_ASSET = re.compile(r'/design/(peak-v03|peak-v04)/([a-z][a-z0-9-]*\.(svg|png))')
ATLAS_TILE_ROUTE = re.compile(r'/api/atlas/reference-tiles/(base|zoning)/([0-9]{1,2})/([0-9]{1,6})/([0-9]{1,6})[.]png')
STORE_INIT = Lock()
DART_PROVIDER = None
DART_INIT = Lock()
RISK_ROUTE = re.compile(r'/api/x1/sessions/([a-f0-9]{32})/risk/(baseline|run|result)')
RISK_GRID_ROUTE = re.compile(r'/api/x1/sessions/([a-f0-9]{32})/risk/grid/(run|result)')
P33_ROUTE = re.compile(r'/api/x1/sessions/([a-f0-9]{32})/reverse/(baseline|run|result|cancel|apply)')
STRESS_ROUTE = re.compile(r'/api/x1/sessions/([a-f0-9]{32})/fixed-stress')
P35_ROUTE = re.compile(r'/api/x1/sessions/([a-f0-9]{32})/policy/evaluate')
MARKET_PRICE_ROUTE = re.compile(r'/api/x1/sessions/([a-f0-9]{32})/market-price/(preview|apply)')
PF_ADOPTION_ROUTE = re.compile(r'/api/x1/sessions/([a-f0-9]{32})/pf-evidence/(preview|apply)')
CONSTRUCTION_BENCHMARK_ROUTE = re.compile(r'/api/x1/sessions/([a-f0-9]{32})/construction-benchmarks/(recommend|apply-cost|apply-duration)')
SALE_PRICE_BENCHMARK_ROUTE = re.compile(r'/api/x1/sessions/([a-f0-9]{32})/sale-price-benchmarks/(refresh|adopt)')
REDEVELOPMENT_SIMULATION_ROUTE = re.compile(r'/api/x1/sessions/([a-f0-9]{32})/redevelopment/contribution-simulation')
EXPORT_ROUTE = re.compile(r'/api/x1/sessions/([a-f0-9]{32})/investment-export/(generate|download|cancel)')


def atlas_layer_response(query, retrieve, retrieve_map=None):
    params = parse_qs(query, keep_blank_values=True)
    view = params.pop('view', None)
    if view is None:
        return retrieve(query)
    if view != ['map']:
        raise ValueError('invalid_layer_view')
    result = (retrieve_map or retrieve)(urlencode(params, doseq=True))
    return {**result, 'features': [
        {'type': feature['type'], 'geometry': feature['geometry'],
         'properties': {key: value for key, value in feature['properties'].items()
                        if key in ('building_id', 'label', 'code', 'provider_id', 'geometry_quality', 'dataset_edition')}}
        for feature in result['features']
    ]}


class Handler(ApiHandler):
    def handle_one_request(self):
        self.alpha_workspace = None
        self.alpha_cookie = None
        self._alpha_slot = False
        self._alpha_lease = False
        try:
            return super().handle_one_request()
        finally:
            if self._alpha_lease:
                with STORE_INIT:
                    active = self.server.alpha_active
                    owner = self.alpha_workspace
                    active[owner] -= 1
                    if not active[owner]:
                        del active[owner]
                    if owner in self.server.alpha_stores:
                        store, _ = self.server.alpha_stores[owner]
                        self.server.alpha_stores[owner] = (store, monotonic())
            if self._alpha_slot:
                self.server.alpha_request_slots.release(self.alpha_workspace)

    def _reject_access(self, error):
        body = json.dumps({'error': error.code}).encode('utf-8')
        self.close_connection = True
        self.send_response(error.status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)
        return False

    def parse_request(self):
        if not super().parse_request():
            return False
        alpha = getattr(self.server, 'alpha_access', None)
        if alpha is None:
            return True
        try:
            self.alpha_workspace, self.alpha_cookie = alpha.authorize(
                self.headers, self.command, self.path, self.client_address[0], self.server.server_port)
            if urlsplit(self.path).path not in ('/health', '/ready'):
                if not self.server.alpha_request_slots.acquire(self.alpha_workspace):
                    raise AccessError('request_capacity', 503)
                self._alpha_slot = True
                with STORE_INIT:
                    now = monotonic()
                    stores, active = self.server.alpha_stores, self.server.alpha_active
                    for owner, (_, last_used) in list(stores.items()):
                        if owner not in active and now - last_used >= STORE_IDLE_TTL:
                            del stores[owner]
                    if self.alpha_workspace is not None:
                        owner = self.alpha_workspace
                        active[owner] = active.get(owner, 0) + 1
                        self._alpha_lease = True
        except AccessError as error:
            return self._reject_access(error)
        return True

    def check_origin(self):
        origins = getattr(self.server, 'allowed_origins', None)
        supplied = self.headers.get_all('Origin', [])
        if len(supplied) > 1 or (supplied and not supplied[0]):
            raise SessionError('origin_not_allowed', 403)
        if origins is None:
            return super().check_origin()
        if supplied and supplied[0] not in origins:
            raise SessionError('origin_not_allowed', 403)

    def readiness(self):
        failed = []
        if not (REACT_BUILD / 'index.html').is_file():
            failed.append('frontend')
        try:
            runtime.source_geo_ready()
        except InventoryUnavailable:
            failed.append('source_geo')
        dsn = getattr(self.server, 'management_dsn', None)
        if dsn:
            import psycopg

            try:
                runtime.business_ready(dsn)
            except (psycopg.Error, ValueError):
                failed.append('business')
        if failed:
            return self.respond(503, {'status': 'unavailable', 'components': failed})
        return self.respond(200, {'status': 'ready'})

    def __getattr__(self, name):
        # BaseHTTPRequestHandler uses attribute lookup for all HTTP methods.
        if name.startswith('do_') and urlsplit(self.path).path.startswith('/api/management/'):
            from services.management.http import dispatch
            return lambda: dispatch(self, name[3:])
        raise AttributeError(name)

    def do_DELETE(self):
        if urlsplit(self.path).path.startswith('/api/management/'):
            from services.management.http import dispatch
            return dispatch(self, 'DELETE')
        return super().do_DELETE()

    def redevelopment_boundaries(self, query):
        from .source_geo_postgres import database_mode
        if database_mode():
            from .atlas_redevelopment_postgres import query as stored_query
            return stored_query(query)
        from .atlas_redevelopment import query as redevelopment_query
        from urllib.parse import parse_qs, urlencode
        params = parse_qs(query, keep_blank_values=True)
        params.pop('point', None)  # File-mode reference display has no point association.
        return redevelopment_query(urlencode(params, doseq=True))

    def exact_redevelopment_boundary(self, query, boundary_id, source_version):
        from .source_geo_postgres import database_mode
        from .atlas_redevelopment import query as live_query
        if not database_mode():
            return live_query(query)
        from .atlas_redevelopment_postgres import query as stored_query
        result = stored_query(query, boundary_id=boundary_id, source_version=source_version)
        if result['state'] != 'ok' or result['features']:
            return result
        if source_version is not None:
            other = stored_query(query, boundary_id=boundary_id)
            if other['state'] != 'ok':
                return other
            if other['features']:
                return {'state': 'version_conflict', 'features': []}
        # Preserve the explicit legacy intersection lookup for objects outside targeted storage.
        # The map endpoint never uses this fallback.
        return live_query(query)

    def atlas_inventory(self):
        from .atlas_parcels import PostgisInventory
        from .source_geo_postgres import PostgresParcelInventory, database_mode
        if database_mode():
            return PostgresParcelInventory()
        mode, path = inventory_source()
        if mode == 'file':
            from .atlas_file_inventory import file_inventory

            return file_inventory(path)
        if mode == 'index':
            from .atlas_indexed_parcels import IndexedParcelInventory

            return IndexedParcelInventory(path)
        # With no DSN, the existing inventory boundary returns inventory_unconfigured
        # without connecting to a database or substituting synthetic geometry.
        return PostgisInventory()

    def atlas_membership(self):
        from .r8_membership import recorded_membership

        return recorded_membership()

    def optional_atlas_membership(self):
        from domain.site_parcel_membership import MembershipService

        try:
            return self.atlas_membership()
        except InventoryUnavailable:
            return MembershipService(None)

    def find_parcels(self, **lookup):
        from .atlas_parcels import parcel_membership

        inventory = self.atlas_inventory()
        features = inventory.find_parcels(**lookup)
        membership = self.optional_atlas_membership()
        for feature in features:
            for key in ('source_shard', 'source_row', 'source_attributes'):
                feature['properties'].pop(key, None)
        return [parcel_membership(feature, membership) for feature in features]

    def atlas_address_search(self, keyword, page=1):
        from .atlas_address import official_address_search
        return official_address_search(keyword, page)

    def atlas_parcel_request(self, parsed):
        from domain.site_parcel_membership import valid_pnu
        from .atlas_address import PNU, parse_search, resolve_parcel, search_response

        try:
            self.check_origin()
            if parsed.path.endswith('/address-search'):
                selection = parse_qs(parsed.query, keep_blank_values=True)
                if 'pnu' in selection:
                    values = selection['pnu']
                    if set(selection) != {'pnu'} or len(values) != 1 or not PNU.fullmatch(values[0]):
                        raise ValueError('invalid_parcel_selection')
                    return self.respond(*resolve_parcel(self, values[0]))
                keyword, page = parse_search(parsed.query)
                return self.respond(*search_response(self, keyword, self.atlas_address_search, page=page))
            query = parse_qs(parsed.query, keep_blank_values=True)
            if (set(query) != {'pnu', 'edition'} or any(len(values) != 1 for values in query.values())
                    or not valid_pnu(query['pnu'][0]) or not 1 <= len(query['edition'][0]) <= 120):
                raise ValueError('invalid_parcel_selection')
            pnu, edition = query['pnu'][0], query['edition'][0]
            try:
                matches = self.atlas_inventory().find_parcels(pnus=[pnu], limit=1)
            except Exception:
                return self.respond(503, {'error': 'inventory_unavailable'})
            if not matches or matches[0]['properties']['source_edition'] != edition:
                return self.respond(409, {'error': 'parcel_selection_stale'})
            parcel = matches[0]['properties']
            if parsed.path.endswith('/parcel-details'):
                from .atlas_designations import spatial_designations

                try:
                    planning = parcel_intersections(matches[0]['geometry'], pnu, edition)
                except InventoryUnavailable:
                    from .atlas_planning import LAYERS
                    planning = [{'layer': layer, 'state': 'unavailable', 'coverage': 'unknown',
                                 'matches': [], 'legal_status': 'reference_only_needs_expert'} for layer in LAYERS]

                return self.respond(200, {
                    'pnu': pnu, 'source_edition': edition, 'reference_date': parcel.get('reference_date'),
                    'membership': self.optional_atlas_membership().lookup(pnu=pnu, parcel_edition=edition),
                    'official_area': None, 'map_area_m2': parcel.get('map_area_m2'),
                    'designations': spatial_designations(planning),
                    'planning': planning,
                    'notices': PARCEL_NOTICES.get(pnu, []),
                })
        except InventoryUnavailable:
            return self.respond(503, {'error': 'inventory_unavailable'})
        except SessionError as error:
            return self.respond(error.status, {'error': error.code})
        except ValueError as error:
            return self.respond(400, {'error': str(error)})
        except ConnectionError:
            return

    def store(self):
        with STORE_INIT:
            alpha = getattr(self.server, 'alpha_access', None)
            if alpha is None:
                return super().store()
            owner = getattr(self, 'alpha_workspace', None)
            if owner is None:
                raise SessionError('workspace_required', 401)
            stores = self.server.alpha_stores
            if owner not in stores:
                if len(stores) >= MAX_RESIDENT_STORES:
                    raise SessionError('session_capacity', 503)
                from services.x1_consumer.factory import guarded_pipeline
                from services.x1_consumer.sessions import SessionStore
                stores[owner] = (SessionStore(lambda case: guarded_pipeline(case, calculate=False),
                                              max_sessions=MAX_SESSIONS_PER_WORKSPACE), monotonic())
            store, _ = stores[owner]
            stores[owner] = (store, monotonic())
            return store

    def wait_for_operation(self, event):
        if not self._alpha_slot or event.is_set():
            return super().wait_for_operation(event)
        capacity, owner = self.server.alpha_request_slots, self.alpha_workspace
        if not capacity.park(owner):
            raise SessionError('request_capacity', 503)
        self._alpha_slot = False
        try:
            event.wait()
        finally:
            capacity.unpark(owner)
        if not capacity.acquire(owner):
            raise SessionError('request_capacity', 503)
        self._alpha_slot = True

    def management_service(self):
        service = getattr(self.server, 'management_service', None)
        if service is None or getattr(self.server, 'alpha_access', None) is None:
            return service
        owner = getattr(self, 'alpha_workspace', None)
        if owner is None:
            raise SessionError('workspace_required', 401)
        from services.management.service import ManagementService
        return ManagementService(service.repository.for_workspace(owner))

    def policy_request(self, session_id):
        from domain.finance.p35_policy import evaluate
        try:
            self.check_origin()
            if urlsplit(self.path).query:
                raise SessionError('invalid_query')
            body = self.read_body()
            if (not isinstance(body, dict) or set(body) != {'baseline', 'profile_id', 'version', 'conditions'}
                    or not isinstance(body['profile_id'], str)
                    or not re.fullmatch(r'[a-f0-9]{32}', body['profile_id'])
                    or type(body['version']) is not int or not 1 <= body['version'] <= 10000
                    or not isinstance(body['baseline'], dict)
                    or body['baseline'].get('session_id') != session_id):
                raise SessionError('p35_invalid_request')
            store = self.store()
            with store._lock:
                envelope = store._check_risk_baseline(body['baseline'])
                results = evaluate(envelope['view']['result'], body['conditions'])
            return self.respond(200, dict(contract='p35-evaluation-2', baseline=body['baseline'],
                profile_id=body['profile_id'], version=body['version'], conditions=results))
        except ConnectionError:
            return
        except SessionError as error:
            return self.respond(error.status, {'error': error.code})
        except (TypeError, KeyError, ValueError, RecursionError):
            return self.respond(400, {'error': 'p35_invalid_request'})
        except Exception:
            return self.respond(500, {'error': 'p35_operation_failed'})

    def reverse_request(self, match, *, read=False):
        sid, action = match.groups()
        try:
            self.check_origin()
            if urlsplit(self.path).query or read != (action == 'baseline'):
                raise SessionError('p33_invalid_route', 404)
            reverse = self.store().reverse
            result = reverse.baseline(sid) if read else reverse.dispatch(sid, action, self.read_body(), wait_for=self.wait_for_operation)
            self.respond(200, result)
        except ConnectionError:
            return
        except SessionError as error:
            self.respond(error.status, {'error': error.code})
        except (TypeError, KeyError, ValueError, RecursionError):
            self.respond(400, {'error': 'p33_invalid_or_unsupported_request'})
        except Exception:
            self.respond(500, {'error': 'p33_operation_failed'})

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
            # Only a run may name its sale-price target row (#299) or Risk-only expanded references.
            optional = {'row_id', 'use_expanded_sale_references'} if action == 'run' else set()
            if (not required <= set(body) <= required | optional or not isinstance(body['baseline'], dict)
                    or body['baseline'].get('session_id') != session_id
                    or ('use_expanded_sale_references' in body and type(body['use_expanded_sale_references']) is not bool)):
                raise SessionError('invalid_risk_request')
            store = self.store()
            baseline, operation_id = body['baseline'], body['operation_id']
            if action == 'run':
                group = store.run_risk(
                    baseline, operation_id, body['variable'], body['values'], goal=body['goal'],
                    row_id=body.get('row_id'),
                    use_expanded_sale_references=bool(body.get('use_expanded_sale_references', False)),
                )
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

    def risk_grid_request(self, match):
        session_id, action = match.groups()
        try:
            self.check_origin()
            if urlsplit(self.path).query:
                raise SessionError('invalid_query')
            body = self.read_body()
            required = {'baseline', 'operation_id'}
            optional = set()
            if action == 'run':
                required |= {'sale_price_pcts', 'construction_cost_pcts'}
                optional = {'use_expanded_sale_references'}
            if (not isinstance(body, dict) or not required <= set(body) <= required | optional
                    or not isinstance(body['baseline'], dict)
                    or body['baseline'].get('session_id') != session_id
                    or ('use_expanded_sale_references' in body and type(body['use_expanded_sale_references']) is not bool)):
                raise SessionError('invalid_risk_request')
            store = self.store()
            baseline, operation_id = body['baseline'], body['operation_id']
            if action == 'run':
                grid = store.run_risk_grid(
                    baseline, operation_id,
                    body['sale_price_pcts'], body['construction_cost_pcts'],
                    use_expanded_sale_references=bool(body.get('use_expanded_sale_references', False)),
                )
            else:
                grid = store.get_risk_grid(baseline, operation_id)
            self.respond(200, grid)
        except ConnectionError:
            return
        except SessionError as error:
            self.respond(error.status, {'error': error.code})
        except (ValueError, RecursionError):
            self.respond(400, {'error': 'invalid_risk_request'})
        except Exception:
            self.respond(500, {'error': 'risk_operation_failed'})

    def fixed_stress_request(self, session_id):
        from services.x1_consumer.fixed_stress import run
        try:
            self.check_origin()
            if urlsplit(self.path).query:
                raise SessionError('invalid_query')
            body = self.read_body()
            if (not isinstance(body, dict) or set(body) != {'baseline', 'terms', 'operation_id'}
                    or not isinstance(body['baseline'], dict)
                    or body['baseline'].get('session_id') != session_id):
                raise SessionError('invalid_stress_request')
            reply = self.store().run_fixed_stress(body['baseline'], body['operation_id'], body['terms'])
            # Convert modeled money only, leaving binding versions and booleans intact.
            result = reply['result']
            for group in ('baseline', 'stress', 'delta'):
                if group in result:
                    result[group] = {key: str(value) if type(value) is int else value
                                     for key, value in result[group].items()}
            for rows in result.get('monthly', {}).values():
                for row in rows:
                    for key, value in row.items():
                        if type(value) is int:
                            row[key] = str(value)
            for lines in result.get('streams', {}).values():
                for line in lines.values():
                    for key in ('economic_total', 'cash_total'):
                        if type(line[key]) is int:
                            line[key] = str(line[key])
                    if line['allocations'] is not None:
                        line['allocations'] = [str(amount) for amount in line['allocations']]
            self.respond(200, reply)
        except ConnectionError:
            return
        except SessionError as error:
            self.respond(error.status, {'error': error.code})
        except (KeyError, TypeError, ValueError, RecursionError):
            self.respond(400, {'error': 'invalid_stress_request'})
        except Exception:
            self.respond(500, {'error': 'stress_calculation_failed'})

    def investment_export_request(self, session_id, action):
        try:
            self.check_origin()
            # Alpha requests have already passed ingress, cookie, Host and
            # Origin checks. Keep the offline-only legacy rule.
            if getattr(self, 'alpha_workspace', None) is None:
                host = self.headers.get('Host')
                origin = self.headers.get('Origin')
                if (host not in (f'localhost:{self.server.server_port}', f'127.0.0.1:{self.server.server_port}')
                        or origin != f'http://{host}' or self.client_address[0] != '127.0.0.1'):
                    raise SessionError('origin_not_allowed', 403)
            if urlsplit(self.path).query:
                raise SessionError('invalid_query')
            body = self.read_body()
            store = self.store()
            with store._lock:
                store._get(session_id)
                if not hasattr(store, 'investment_exports'):
                    from .investment_export import InvestmentExports
                    store.investment_exports = InvestmentExports(store)
                exports = store.investment_exports
            if action == 'generate':
                self.respond(200, exports.generate(session_id, body))
            elif action == 'cancel':
                self.respond(200, exports.cancel(session_id, body))
            else:
                manifest, data = exports.download(session_id, body)
                self.send_response(200)
                self.send_header('Content-Type', manifest['mime_type'])
                self.send_header('Content-Disposition', f'attachment; filename="{manifest["filename"]}"')
                self.send_header('Content-Length', str(manifest['size']))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.end_headers()
                self.wfile.write(data)
        except SessionError as error:
            self.respond(error.status, {'error': error.code})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as error:
            frames = ' -> '.join(
                f'{Path(frame.filename).name}:{frame.lineno}:{frame.name}'
                for frame in extract_tb(error.__traceback__)
            )
            logging.getLogger(__name__).error(
                'Investment export %s failed (%s): %s', action, type(error).__name__, frames,
            )
            self.respond(500, {'error': 'export_generation_failed'})

    def redevelopment_simulation_request(self, session_id, *, read=False):
        from .redevelopment_simulation import run_simulation
        try:
            self.check_origin()
            if urlsplit(self.path).query:
                raise SessionError('invalid_query')
            store = self.store()
            if read:
                envelope = store.get(session_id)
                return self.respond(200, run_simulation(envelope))
            body = self.read_body()
            if (not isinstance(body, dict)
                    or not {'event_version'} <= set(body) <= {'event_version', 'assumptions'}
                    or type(body['event_version']) is not int):
                raise SessionError('invalid_redevelopment_simulation_input', 422)
            envelope = store.get(session_id)
            if envelope['event_version'] != body['event_version']:
                raise SessionError('redevelopment_simulation_session_changed', 409)
            result = run_simulation(envelope, body.get('assumptions'))
            if store.get(session_id)['event_version'] != envelope['event_version']:
                raise SessionError('redevelopment_simulation_session_changed', 409)
            return self.respond(200, result)
        except ConnectionError:
            return
        except SessionError as error:
            return self.respond(error.status, {'error': error.code})
        except Exception:
            return self.respond(500, {'error': 'redevelopment_simulation_failed'})

    def do_POST(self):
        from services.ax.http import (
            EXECUTE_ROUTE,
            GLOBAL_EXECUTE_ROUTE,
            dispatch as dispatch_ax,
            dispatch_global as dispatch_ax_global,
        )
        if urlsplit(self.path).path == GLOBAL_EXECUTE_ROUTE:
            return dispatch_ax_global(self)
        if match := EXECUTE_ROUTE.fullmatch(urlsplit(self.path).path):
            return dispatch_ax(self, match[1])
        if urlsplit(self.path).path == '/api/atlas/spatial-summary':
            from .spatial_summary import summary_body
            from .source_geo_postgres import database_mode
            try:
                self.check_origin()
                if urlsplit(self.path).query:
                    raise ValueError('invalid_query')
                if not database_mode():
                    raise InventoryUnavailable('source_geo_unavailable')
                return self.respond(200, summary_body(self.read_body()))
            except InventoryUnavailable:
                return self.respond(503, {'error': 'inventory_unavailable'})
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ValueError:
                return self.respond(400, {'error': 'invalid_parcel_selection'})
            except ConnectionError:
                return
        if urlsplit(self.path).path == '/api/atlas/buildinghub':
            from .buildinghub_acquisition import query
            try:
                self.check_origin()
                if urlsplit(self.path).query:
                    raise ValueError('invalid_query')
                return self.respond(200, query(self.read_body()))
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ValueError:
                return self.respond(400, {'error': 'invalid_buildinghub_request'})
            except ConnectionError:
                return
        if match := STRESS_ROUTE.fullmatch(urlsplit(self.path).path):
            return self.fixed_stress_request(match[1])
        if match := P35_ROUTE.fullmatch(urlsplit(self.path).path):
            return self.policy_request(match[1])
        if match := PF_ADOPTION_ROUTE.fullmatch(urlsplit(self.path).path):
            from .pf_adoption import dispatch
            return dispatch(self, *match.groups())
        if match := MARKET_PRICE_ROUTE.fullmatch(urlsplit(self.path).path):
            from services.market_intelligence.adoption import dispatch
            return dispatch(self, *match.groups())
        if match := EXPORT_ROUTE.fullmatch(urlsplit(self.path).path):
            return self.investment_export_request(*match.groups())
        if match := P33_ROUTE.fullmatch(urlsplit(self.path).path):
            return self.reverse_request(match)
        if urlsplit(self.path).path.startswith('/api/management/'):
            from services.management.http import dispatch
            return dispatch(self, 'POST')
        if match := CONSTRUCTION_BENCHMARK_ROUTE.fullmatch(urlsplit(self.path).path):
            from .construction_benchmarks import dispatch
            return dispatch(self, *match.groups())
        if match := SALE_PRICE_BENCHMARK_ROUTE.fullmatch(urlsplit(self.path).path):
            from services.market_intelligence.sale_price_benchmark import dispatch
            return dispatch(self, *match.groups())
        if match := REDEVELOPMENT_SIMULATION_ROUTE.fullmatch(urlsplit(self.path).path):
            return self.redevelopment_simulation_request(match[1])
        if match := RISK_GRID_ROUTE.fullmatch(urlsplit(self.path).path):
            return self.risk_grid_request(match)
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
                    or set(rebinding) != {'origin_session_id', 'origin_event_version', 'operation_id', 'fields'}):
                raise SessionError('invalid_rebind_request')
            has_regional_assumptions = 'regional_assumptions' in body
            regional_assumptions = body.pop('regional_assumptions', None)
            if has_regional_assumptions and ('catalog_id' not in body or has_rebinding):
                raise SessionError('invalid_regional_assumption_selection')
            if 'catalog_id' in body:
                from .project_review import (adopt_regional_assumptions, build_project, inspect_project,
                                             initialize_development_plan)
                from .selection import FIELDS
                if (set(body) != FIELDS | {'catalog_id'}
                        or body['source_case'] != 'recorded' or body['use_fallback'] is not False
                        or body['confirm_assumptions'] is not True or not isinstance(body['catalog_id'], str)):
                    raise SessionError('invalid_project_review_selection')
                try:
                    inspection, request = inspect_project(body['catalog_id'])
                except (OSError, ValueError, KeyError, TypeError, InventoryUnavailable):
                    raise SessionError('project_evidence_unavailable', 503) from None
                source = inspection['response']
                if body['source_snapshot'] != source['snapshot_id'] or body['site_id'] != source['records'][0]['site_id']:
                    raise SessionError('source_snapshot_changed', 409)
                context = dict(body, selected_mode='recorded', original_state=source['state'], mapping_verified=False)
                if has_regional_assumptions:
                    adopt_regional_assumptions(source, request, regional_assumptions)
                    # Fill newly eligible blank official fields in the new session only.
                    request = initialize_development_plan(source, request)
                    context['regional_assumptions'] = regional_assumptions
                if has_rebinding:
                    result = self.store().rebind(rebinding['origin_session_id'], rebinding['origin_event_version'],
                        rebinding['operation_id'], dict(selection=context, fields=rebinding['fields']),
                        lambda origin: build_rebound(source, origin, rebinding['fields'], request))
                    result['rebinding'] = rebinding
                else:
                    result = self.store().create(build=lambda: build_project(source, request))
                return self.respond(201, {**result, 'source_selection': context})
            source, context = select_source(body)
            store = self.store()
            if has_rebinding:
                result = store.rebind(rebinding['origin_session_id'], rebinding['origin_event_version'],
                    rebinding['operation_id'], dict(selection=context, fields=rebinding['fields']),
                    lambda origin: build_rebound(source, origin, rebinding['fields']))
                result['rebinding'] = rebinding
            else:
                result = store.create(build=lambda: build_selected(source))
            self.respond(201, {**result, 'source_selection': context})
        except SessionError as e:self.respond(e.status,{'error':e.code})
        except Exception:self.respond(500,{'error':'source_selection_failed'})

    def send_atlas_image(self, png):
        self.send_response(200)
        self.send_header('Content-Type', 'image/png')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Length', str(len(png)))
        self.end_headers()
        self.wfile.write(png)

    def atlas_reference_tile(self, match, query):
        try:
            self.check_origin()
            if not atlas_reference_tiles.enabled():
                return self.respond(404, {'error': 'not_found'})
            if query:
                raise InvalidTile('invalid_reference_tile')
            return self.send_atlas_image(atlas_reference_tiles.fetch_tile(match[1], *map(int, match.groups()[1:])))
        except SessionError as error:
            return self.respond(error.status, {'error': error.code})
        except InvalidTile as error:
            return self.respond(400, {'error': str(error)})
        except WmsUnavailable:
            return self.respond(503, {'error': 'reference_tile_unavailable'})

    def respond_atlas_display(self, status, data):
        # Spatial collections dominate response bytes. Keep compression scoped to
        # public display geometry and preserve the regular API behavior elsewhere.
        encoding = {}
        for value in self.headers.get('Accept-Encoding', '').split(','):
            coding, _, parameter = value.strip().lower().partition(';')
            name, _, weight = parameter.strip().partition('=')
            try:
                encoding[coding] = float(weight) if name == 'q' else 1
            except ValueError:
                encoding[coding] = 0
        body = json.dumps(data, ensure_ascii=False, allow_nan=False, default=decimal_json).encode('utf-8')
        compressed = len(body) >= 1024 and encoding.get('gzip', encoding.get('*', 0)) > 0
        if compressed:
            body = gzip.compress(body, compresslevel=3)
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Vary', 'Accept-Encoding')
        if compressed:
            self.send_header('Content-Encoding', 'gzip')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlsplit(self.path)
        spatial = parsed.path in ('/api/atlas/display-parcels', '/api/atlas/administrative-boundaries', '/api/atlas/redevelopment-boundaries') or (
            parsed.path in ('/api/atlas/planning', '/api/atlas/buildings') and
            parse_qs(parsed.query).get('view') == ['map'])
        alpha = getattr(self.server, 'alpha_access', None)
        # EOF means abort only under this authenticated ingress contract. Direct
        # HTTP clients may legitimately half-close their request and await a reply.
        trusted_ingress = (alpha is not None and alpha.secure and
            getattr(self, 'alpha_workspace', None) is not None and
            self.client_address[0] in getattr(self.server, 'atlas_read_cancel_peers', frozenset(('127.0.0.1', '::1'))) and
            self.request_version == 'HTTP/1.0' and
            self.headers.get('Connection', '').lower() == 'close' and
            self.headers.get('Content-Length') in (None, '0') and
            isinstance(getattr(self, 'connection', None), socket.socket))
        if spatial and trusted_ingress:
            try:
                with read_request(self.connection):
                    return self._do_GET()
            except ReadRequestCancelled:
                self.close_connection = True
                return
        return self._do_GET()

    def _do_GET(self):
        parsed=urlsplit(self.path)
        if parsed.path == '/ready':
            return self.readiness()
        if parsed.path == '/api/atlas/spatial-summary':
            from .spatial_summary import summary
            from .source_geo_postgres import database_mode
            try:
                self.check_origin()
                if not database_mode():
                    raise InventoryUnavailable('source_geo_unavailable')
                return self.respond(200, summary(parsed.query))
            except InventoryUnavailable:
                return self.respond(503, {'error': 'inventory_unavailable'})
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ValueError:
                return self.respond(400, {'error': 'invalid_parcel_selection'})
            except ConnectionError:
                return
        if parsed.path.startswith('/api/pf/'):
            from .pf_evidence import dispatch
            return dispatch(self, parsed)
        if parsed.path == '/api/p32/geographic-market':
            from services.market_intelligence.geographic import dispatch
            return dispatch(self, parsed.query)
        if parsed.path == '/api/p32/market-evidence':
            from services.market_intelligence.http import dispatch
            return dispatch(self, parsed.query)
        if parsed.path.startswith('/api/management/'):
            from services.management.http import dispatch
            return dispatch(self, 'GET')
        if parsed.path == '/api/atlas/project-spatial-evidence':
            from .project_spatial_evidence import project_spatial_evidence
            try:
                self.check_origin()
                options = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=1)
                if set(options) != {'catalog_id'} or len(options['catalog_id']) != 1:
                    raise ValueError('invalid_query')
                result = project_spatial_evidence(options['catalog_id'][0])
                return self.respond(200, result)
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ValueError:
                return self.respond(400, {'error': 'invalid_project_spatial_query'})
            except ConnectionError:
                return

        if parsed.path == '/api/atlas/reference-intersections':
            try:
                self.check_origin()
                return self.respond(200, query_reference_parcels(
                    parsed.query, boundaries=self.redevelopment_boundaries,
                    exact_boundaries=self.exact_redevelopment_boundary,
                    inventory=self.atlas_inventory, membership=self.atlas_membership(),
                ))
            except InventoryUnavailable:
                return self.respond(503, {'error': 'inventory_unavailable'})
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ValueError:
                return self.respond(400, {'error': 'invalid_reference_intersection_query'})
            except ConnectionError:
                return
        if parsed.path == '/api/atlas/redevelopment-boundaries':
            try:
                self.check_origin()
                return self.respond_atlas_display(200, self.redevelopment_boundaries(parsed.query))
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ValueError:
                return self.respond(400, {'error': 'invalid_query'})
            except ReadRequestCancelled:
                raise
            except ConnectionError:
                return
            except Exception:
                return self.respond(503, {'error': 'reference_boundaries_unavailable'})
        if parsed.path == '/api/atlas/projects':
            from .atlas_projects import query
            try:
                self.check_origin()
                options = parse_qs(parsed.query, keep_blank_values=True)
                if options and (set(options) != {'edition'} or len(options['edition']) != 1):
                    return self.respond(400, {'error': 'invalid_query'})
                return self.respond_atlas_display(200, query(options['edition'][0]) if options else query())
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ValueError as error:
                if str(error) == 'invalid_catalog_query':
                    return self.respond(400, {'error': 'invalid_query'})
                return self.respond(503, {'error': 'atlas_projects_unavailable'})
            except ConnectionError:
                return
            except Exception:
                return self.respond(503, {'error': 'atlas_projects_unavailable'})
        if parsed.path == '/api/atlas/catalog':
            from .source_geo_postgres import catalog, database_mode
            try:
                self.check_origin()
                # 운영 조회는 PostgreSQL 단일 원천이다(#247). 파일 모드에서 CSV로 대신 답하지 않고 자료 불가를 알린다.
                if not database_mode():
                    return self.respond(503, {'error': 'catalog_unavailable'})
                return self.respond(200, catalog(parsed.query))
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ValueError as error:
                if str(error) in ('invalid_catalog_query', 'bad query field'):
                    return self.respond(400, {'error': 'invalid_catalog_query'})
                return self.respond(503, {'error': 'catalog_unavailable'})
            except ConnectionError:
                return
            except Exception:
                return self.respond(503, {'error': 'catalog_unavailable'})

        if parsed.path == '/api/review/contract-disclosures':
            from .disclosure_comparison import retained_reference_search, review_site_evidence
            from .opendart import DartError, OpenDartDisclosureProvider, review_response
            from .sources import inspect
            global DART_PROVIDER
            try:
                self.check_origin()
                query = parse_qs(parsed.query, keep_blank_values=True)
                if 'mode' in query:
                    return self.respond(200, retained_reference_search(parsed.query))
                required = {'corp_code', 'start', 'end'}
                session_keys = {'session_id', 'event_version'}
                if (set(query) not in (required, required | session_keys)
                        or any(len(v) != 1 for v in query.values())):
                    raise ValueError('invalid_query')
                session = None
                if session_keys <= query.keys():
                    session_id, event = query['session_id'][0], query['event_version'][0]
                    if not re.fullmatch(r'[a-f0-9]{32}', session_id) or not re.fullmatch(r'[0-9]{1,15}', event):
                        raise ValueError('invalid_disclosure_session')
                    session = self.store().get(session_id)
                    if session['event_version'] != int(event):
                        raise SessionError('disclosure_session_changed', 409)
                with DART_INIT:
                    if DART_PROVIDER is None:
                        DART_PROVIDER = OpenDartDisclosureProvider()
                result = review_response(DART_PROVIDER, query['corp_code'][0], query['start'][0], query['end'][0])
                result['site_review'] = review_site_evidence(result, inspect('recorded')['response'], session)
                if session and self.store().get(session_id)['event_version'] != session['event_version']:
                    raise SessionError('disclosure_session_changed', 409)
                return self.respond(200, result)
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ValueError as error:
                return self.respond(400, {'error': str(error)})
            except DartError as error:
                return self.respond(503 if error.code == 'credential_missing' else 502, {'error': error.code})
            except InventoryUnavailable:
                return self.respond(503, {'error': 'retained_disclosures_unavailable'})
            except ConnectionError:
                return
        if parsed.path == '/api/atlas/administrative-boundaries':
            from .atlas_administrative import query
            try:
                self.check_origin()
                return self.respond_atlas_display(200, query(parsed.query))
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ValueError as error:
                return self.respond(400, {'error': str(error)})
            except ConnectionError:
                return
        if parsed.path == '/api/atlas/buildings':
            from .source_geo_postgres import buildings, database_mode
            try:
                self.check_origin()
                retrieve = buildings if database_mode() else query_buildings
                result = atlas_layer_response(parsed.query, retrieve,
                    (lambda query: buildings(query, map_view=True)) if database_mode() else
                    (lambda query: query_buildings(query, map_view=True)))
                if parse_qs(parsed.query).get('view') == ['map']:
                    return self.respond_atlas_display(200, result)
                return self.respond(200, result)
            except InventoryUnavailable:
                return self.respond(503, {'error': 'inventory_unavailable'})
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ValueError as error:
                return self.respond(400, {'error': str(error)})
            except ConnectionError:
                return
        if match := P33_ROUTE.fullmatch(parsed.path):
            return self.reverse_request(match, read=True)
        if match := RISK_ROUTE.fullmatch(parsed.path):
            return self.risk_request(match, read=True)
        if match := REDEVELOPMENT_SIMULATION_ROUTE.fullmatch(parsed.path):
            return self.redevelopment_simulation_request(match[1], read=True)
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
        if parsed.path == '/api/atlas/reference-tile-status':
            try:
                self.check_origin()
                if parsed.query:
                    return self.respond(400, {'error': 'invalid_reference_query'})
                return self.respond(200, {'available': atlas_reference_tiles.enabled()})
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
        if match := ATLAS_TILE_ROUTE.fullmatch(parsed.path):
            try:
                return self.atlas_reference_tile(match, parsed.query)
            except ConnectionError:
                return
        if parsed.path == '/api/atlas/planning':
            try:
                self.check_origin()
                result = atlas_layer_response(parsed.query,
                    lambda query: response_for(*parse_request(query)),
                    lambda query: response_for(*parse_request(query, map_view=True), map_view=True))
                if parse_qs(parsed.query).get('view') == ['map']:
                    return self.respond_atlas_display(200, result)
                return self.respond(200, result)
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ValueError as error:
                return self.respond(400, {'error': str(error)})
            except ConnectionError:
                return
        if parsed.path == '/api/atlas/membership':
            from .atlas_parcels import membership_query

            try:
                self.check_origin()
                return self.respond(200, self.atlas_membership().lookup(**membership_query(parsed.query)))
            except InventoryUnavailable:
                return self.respond(503, {'error': 'inventory_unavailable'})
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ValueError as error:
                return self.respond(400, {'error': str(error)})
            except ConnectionError:
                return
        if parsed.path in ('/api/atlas/address-search', '/api/atlas/parcel-details'):
            return self.atlas_parcel_request(parsed)
        if parsed.path in ('/api/atlas/parcels', '/api/atlas/display-parcels', '/api/atlas/candidate-outlines'):
            from .atlas_parcels import (
                candidate_response, collection, membership_query, parse_viewport, viewport_response, display_viewport_response,
            )
            try:
                self.check_origin()
                if parsed.path == '/api/atlas/display-parcels':
                    bounds, zoom = parse_viewport(parsed.query)
                    return self.respond_atlas_display(*display_viewport_response(self.atlas_inventory(), bounds, zoom))
                if parsed.path == '/api/atlas/parcels':
                    bounds, zoom = parse_viewport(parsed.query)
                    return self.respond(*viewport_response(self.atlas_inventory(), bounds, zoom, self.atlas_membership))
                lookup = membership_query(parsed.query, keys={'site_id'}) if parsed.query else {}
                return self.respond(*candidate_response(self.atlas_inventory(), self.atlas_membership(), **lookup))
            except InventoryUnavailable:
                return self.respond(503, collection(
                    state='query_failed', error='inventory_unavailable', coverage='unknown',
                    source_edition=None, reference_date=None, sources=[],
                ))
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ValueError as error:
                return self.respond(400, {'error': str(error)})
            except ConnectionError:
                return
        if parsed.path == '/api/review/member-preview':
            from .project_review import member_input_preview
            try:
                self.check_origin()
                query = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=2)
                if set(query) != {'session_id', 'event_version'} or any(len(v) != 1 for v in query.values()):
                    raise ValueError('invalid_query')
                session_id, event = query['session_id'][0], query['event_version'][0]
                if not re.fullmatch(r'[a-f0-9]{32}', session_id) or not re.fullmatch(r'[0-9]{1,15}', event):
                    raise ValueError('invalid_query')
                session = self.store().get(session_id)
                if session['event_version'] != int(event):
                    raise SessionError('session_changed', 409)
                view = session['view']
                plan = view['request']['plan']
                result = member_input_preview(view['source'], plan)
                if self.store().get(session_id)['event_version'] != int(event):
                    raise SessionError('session_changed', 409)
                return self.respond(200, {'member': result})
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except (ValueError, KeyError, TypeError):
                return self.respond(400, {'error': 'invalid_member_preview_query'})
            except (OSError, InventoryUnavailable):
                return self.respond(503, {'error': 'member_preview_unavailable'})
            except ConnectionError:
                return
        if parsed.path == '/api/review/project-source':
            from .project_review import inspect_project, project_catalog_id
            try:
                self.check_origin()
                query = parse_qs(parsed.query, keep_blank_values=True)
                if len(query) != 1:
                    raise SessionError('invalid_project_review_query')
                key, values = next(iter(query.items()))
                if key not in ('catalog_id', 'site_id') or len(values) != 1 or not values[0]:
                    raise SessionError('invalid_project_review_query')
                catalog_id = project_catalog_id(values[0]) if key == 'site_id' else values[0]
                inspection, _ = inspect_project(catalog_id)
                return self.respond(200, inspection)
            except SessionError as error:
                return self.respond(error.status, {'error': error.code})
            except ConnectionError:
                return
            except (OSError, ValueError, KeyError, TypeError, InventoryUnavailable):
                return self.respond(503, {'error': 'project_evidence_unavailable'})
        if parsed.path=='/api/review/source':
            from .sources import inspect
            query=parse_qs(parsed.query, keep_blank_values=True)
            if set(query)-{'case'} or len(query.get('case',['recorded']))!=1:
                return self.respond(400,{'error':'invalid_source_query'})
            try:return self.respond(200,inspect(query.get('case',['recorded'])[0]))
            except ValueError as error:
                if str(error)=='source_fixture_disabled':return self.respond(404,{'error':'source_fixture_disabled'})
                return self.respond(400,{'error':'invalid_source_case'})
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
        if entrypoint and getattr(self, 'alpha_workspace', None) is not None:
            scope = AlphaAccess.storage_scope(self.alpha_workspace)
            marker = f'<meta name="peak-alpha-workspace" content="{scope}">'.encode('ascii')
            if b'</head>' not in body:
                return self.respond(503, {'error': 'frontend_entry_invalid'})
            body = body.replace(b'</head>', marker + b'</head>', 1)
        self.send_response(200)
        if entrypoint and getattr(self, 'alpha_cookie', None):
            self.send_header('Set-Cookie', self.alpha_cookie)
        self.send_header('Content-Type', content_type + ('; charset=utf-8' if content_type.startswith('text/') else ''))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', (
            "default-src 'self'; script-src 'self'; "
            "style-src 'self' https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css; "
            "font-src 'self' https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/packages/pretendard/dist/web/static/; "
            "img-src 'self' data:; connect-src 'self'; worker-src 'self'; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        ))
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def create_server(host, port, *, origins=None, management_dsn=None, management_memory=False, alpha_access=None, read_cancel_peers=None):
    if management_dsn and management_memory:
        raise ValueError('Business PostgreSQL and temporary memory are mutually exclusive')
    if alpha_access is not None and origins != frozenset((alpha_access.origin,)):
        raise ValueError('Alpha origin must match server origins')
    cancel_peers = runtime.atlas_read_cancel_peers(read_cancel_peers)
    server = ThreadingHTTPServer((host, port), Handler)
    server.alpha_access = alpha_access
    server.atlas_read_cancel_peers = cancel_peers
    if alpha_access is not None:
        server.alpha_stores = {}
        server.alpha_active = {}
        server.alpha_request_slots = RequestCapacity(MAX_ACTIVE_REQUESTS)
    server.allowed_origins = origins
    server.management_dsn = management_dsn
    if management_dsn or management_memory:
        from services.management.service import ManagementService

        if management_dsn:
            from services.management.postgres_repository import PostgresRepository

            repository = PostgresRepository.from_dsn(management_dsn)
        else:
            from services.management.repository import MemoryRepository

            repository = MemoryRepository()
        server.management_service = ManagementService(repository)
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', default=os.environ.get('URF_BIND_HOST', '127.0.0.1'))
    parser.add_argument('--port', type=int, default=os.environ.get('URF_PORT', '8767'))
    parser.add_argument('--management-memory', action='store_true',
                        default=os.environ.get('URF_MANAGEMENT_MEMORY') == '1',
                        help='Enable temporary management storage; data is lost on restart.')
    args = parser.parse_args()
    try:
        runtime.load_secrets()
        origins = runtime.allowed_origins(os.environ.get('URF_ALLOWED_ORIGINS'))
        if args.host not in ('127.0.0.1', 'localhost') and not origins:
            raise ValueError('URF_ALLOWED_ORIGINS is required for non-loopback binding')
        alpha_access = AlphaAccess.from_environment(os.environ, origins)
        management_dsn = os.environ.get('URF_MANAGEMENT_POSTGRES_DSN')
        if alpha_access is not None and alpha_access.secure:
            if args.management_memory or not management_dsn:
                raise ValueError('Public Alpha requires persistent Business storage')
            runtime.business_security_acceptance(management_dsn)
        server = create_server(args.host, args.port, origins=origins,
                               management_dsn=management_dsn,
                               management_memory=args.management_memory, alpha_access=alpha_access,
                               read_cancel_peers=os.environ.get('URF_ATLAS_READ_CANCEL_PEERS'))
    except ValueError as error:
        parser.error(str(error))

    def terminate(_signum, _frame):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, terminate)
    with server:
        print(f'Review UI: http://{args.host}:{server.server_port}/', flush=True)
        if args.management_memory:
            print('Management: temporary memory storage; data is lost on restart.', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
