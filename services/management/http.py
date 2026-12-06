"""Provisional management HTTP routes. Service injection is required."""
import re
import json
from urllib.parse import parse_qs, urlsplit
from services.x1_consumer.sessions import SessionError
from .service import ManagementError

ID = r'[a-f0-9]{32}'
PROJECT = re.compile(r'/api/management/projects/(' + ID + r')(?:/(.*))?')


ROUTES = (
    (re.compile(r'/api/management/projects'), ('GET', 'POST')),
    (re.compile(r'/api/management/projects/' + ID), ('GET',)),
    (re.compile(r'/api/management/projects/' + ID + r'/pf-schedule'), ('GET', 'POST')),
    (re.compile(r'/api/management/projects/' + ID + r'/(?:history|financial-comparison|registration-decision|baselines/[^/]+|baselines/[^/]+/calculations)'), ('GET',)),
    (re.compile(r'/api/management/projects/' + ID + r'/(?:forecast|baselines|milestones|risks|actuals|calculations)'), ('POST',)),
    (re.compile(r'/api/management/projects/' + ID + r'/(?:milestones|risks)/[^/]+'), ('GET', 'POST')),
    (re.compile(r'/api/management/projects/' + ID + r'/calculations/[^/]+'), ('GET',)),
)


def error_response(handler, status, code, allow=None):
    body = json.dumps({'error': code}).encode('utf-8')
    handler.send_response(status)
    handler.send_header('Content-Type', 'application/json; charset=utf-8')
    handler.send_header('Cache-Control', 'no-store')
    if allow is not None:
        handler.send_header('Allow', ', '.join(allow))
    handler.send_header('Content-Length', str(len(body)))
    handler.end_headers()
    if handler.command != 'HEAD':
        handler.wfile.write(body)


def dispatch(handler, method):
    parsed = urlsplit(handler.path)
    try:
        handler.check_origin()
        allowed = next((methods for pattern, methods in ROUTES if pattern.fullmatch(parsed.path)), None)
        if allowed is None:
            raise ManagementError('not_found', 404)
        # The integrated HTTP handler selects the cookie-verified repository.
        resolve = getattr(handler, 'management_service', None)
        service = resolve() if callable(resolve) else getattr(handler.server, 'management_service', None)
        if service is None:
            raise ManagementError('management_storage_unconfigured',503)
        if method not in allowed:
            return error_response(handler, 405, 'method_not_allowed', allowed)
        if parsed.path == '/api/management/projects':
            if method == 'POST':
                if parsed.query:
                    raise ManagementError('invalid_query')
                result, created = service.register(
                    handler.read_body(), resolve_session=lambda sid: handler.store().get(sid),
                )
                return handler.respond(201 if created else 200,result)
            query = parse_qs(parsed.query,keep_blank_values=True)
            if set(query) - {'proposal_id'} or any(len(x) != 1 or not x[0] for x in query.values()):
                raise ManagementError('invalid_query')
            return handler.respond(200,service.listing(query.get('proposal_id',[None])[0]))
        match = PROJECT.fullmatch(parsed.path)
        if not match:
            raise ManagementError('not_found',404)
        pid, suffix = match.groups()
        query = parse_qs(parsed.query,keep_blank_values=True)
        historical = bool(method == 'GET' and suffix and suffix.startswith('calculations/') and query == {'historical':['1']})
        if query and not historical:
            raise ManagementError('invalid_query')
        if method == 'GET':
            if suffix == 'registration-decision':
                return handler.respond(200, service.registration_decision(pid))
            if suffix == 'pf-schedule':
                return handler.respond(200, service.pf_schedule(pid))
            if suffix == 'financial-comparison':
                return handler.respond(200, service.financial_comparison(pid))
            if suffix and suffix.startswith('baselines/') and suffix.endswith('/calculations'):
                version = suffix.removeprefix('baselines/').removesuffix('/calculations')
                if not version.isascii() or not version.isdigit():
                    raise ManagementError('invalid_input')
                return handler.respond(200, service.baseline_calculations(pid, int(version)))
            p = service.get(pid)
            if not suffix:
                return handler.respond(200,p)
            if suffix == 'history':
                return handler.respond(200,service.history(pid))
            if suffix.startswith('baselines/'):
                version = suffix.removeprefix('baselines/')
                if not version.isascii() or not version.isdigit():
                    raise ManagementError('invalid_input')
                result = service.baseline(pid, int(version))
            elif suffix.startswith('milestones/'):
                result = p['milestones'].get(suffix.removeprefix('milestones/'))
            elif suffix.startswith('risks/'):
                result = p['risks'].get(suffix.removeprefix('risks/'))
            elif suffix.startswith('calculations/'):
                return handler.respond(200,service.calculation(pid,suffix.removeprefix('calculations/'),historical=historical))
            else:
                result = None
            if result is None:
                raise ManagementError('not_found',404)
            return handler.respond(200,result)
        body = handler.read_body()
        if suffix == 'forecast':
            result = service.revise(pid,body)
        elif suffix == 'pf-schedule':
            result = service.revise_pf_schedule(pid, body)
        elif suffix == 'baselines':
            result = service.revise(pid,body,baseline=True)
        elif suffix == 'milestones':
            result = service.milestone(pid,body)
        elif suffix and suffix.startswith('milestones/'):
            result = service.milestone(pid,body,suffix.removeprefix('milestones/'))
        elif suffix == 'risks':
            result = service.risk(pid,body)
        elif suffix and suffix.startswith('risks/'):
            result = service.risk(pid,body,suffix.removeprefix('risks/'))
        elif suffix == 'actuals':
            result = service.actual(pid,body)
        elif suffix == 'calculations':
            result = service.calculate(pid,body)
        else:
            raise ManagementError('not_found',404)
        return handler.respond(200,result)
    except (ManagementError,SessionError) as error:
        return error_response(handler, error.status, error.code)
    except Exception:
        return error_response(handler, 503, 'management_operation_failed')
