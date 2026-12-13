"""AX HTTP binding for the existing review handler."""
import re
from urllib.parse import urlsplit

from services.x1_consumer.sessions import SessionError

EXECUTE_ROUTE = re.compile(r'/api/ax/sessions/([a-f0-9]{32})/execute')
GLOBAL_EXECUTE_ROUTE = '/api/ax/execute'


def _management_service(handler):
    resolve = getattr(handler, 'management_service', None)
    return resolve() if callable(resolve) else getattr(getattr(handler, 'server', None), 'management_service', None)


def dispatch(handler, session_id):
    from .workflow import execute

    try:
        handler.check_origin()
        if urlsplit(handler.path).query:
            raise SessionError('invalid_query')
        return handler.respond(
            200,
            execute(handler.store(), session_id, handler.read_body(),
                    management_service=_management_service(handler)),
        )
    except ConnectionError:
        return
    except SessionError as error:
        return handler.respond(error.status, {'error': error.code})
    except ValueError:
        return handler.respond(400, {'error': 'ax_invalid_request'})
    except Exception:
        return handler.respond(500, {'error': 'ax_operation_failed'})


def dispatch_global(handler):
    from .review import task_tables
    from .workflow import execute_global

    try:
        handler.check_origin()
        if urlsplit(handler.path).query:
            raise SessionError('invalid_query')
        result = execute_global(handler.store(), handler.read_body(),
                                management_service=_management_service(handler))
        return handler.respond(200, dict(result, tables=task_tables({'result': result})))
    except ConnectionError:
        return
    except SessionError as error:
        return handler.respond(error.status, {'error': error.code})
    except ValueError:
        return handler.respond(400, {'error': 'ax_invalid_request'})
    except Exception:
        return handler.respond(500, {'error': 'ax_operation_failed'})
