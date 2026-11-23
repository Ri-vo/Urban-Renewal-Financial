"""Provisional management HTTP routes. Service injection is required."""
import re
from urllib.parse import parse_qs, urlsplit
from services.x1_consumer.sessions import SessionError
from .service import ManagementError

ID = r'[a-f0-9]{32}'
PROJECT = re.compile(r'/api/management/projects/(' + ID + r')(?:/(.*))?')


def dispatch(handler, method):
    parsed = urlsplit(handler.path)
    try:
        handler.check_origin()
        service = getattr(handler.server, 'management_service', None)
        if service is None:
            raise ManagementError('management_storage_unconfigured',503)
        if parsed.path == '/api/management/projects':
            if method == 'POST':
                if parsed.query:
                    raise ManagementError('invalid_query')
                result, created = service.register(handler.read_body())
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
        return handler.respond(error.status,{'error':error.code})
    except Exception:
        return handler.respond(503,{'error':'management_operation_failed'})
