"""AX HTTP binding for the existing review handler."""
import re
from urllib.parse import urlsplit

from services.x1_consumer.sessions import SessionError

EXECUTE_ROUTE = re.compile(r'/api/ax/sessions/([a-f0-9]{32})/execute')


def dispatch(handler, session_id):
    from .workflow import execute

    try:
        handler.check_origin()
        if urlsplit(handler.path).query:
            raise SessionError('invalid_query')
        return handler.respond(200, execute(handler.store(), session_id, handler.read_body()))
    except ConnectionError:
        return
    except SessionError as error:
        return handler.respond(error.status, {'error': error.code})
    except ValueError:
        return handler.respond(400, {'error': 'ax_invalid_request'})
    except Exception:
        return handler.respond(500, {'error': 'ax_operation_failed'})
