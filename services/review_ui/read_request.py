"""Cancel only read work owned by an authenticated, close-delimited ingress request."""
from contextlib import contextmanager
from contextvars import ContextVar
from select import select
from socket import MSG_PEEK
from threading import Event, Thread


class ReadRequestCancelled(ConnectionError):
    pass


_current = ContextVar('atlas_read_request', default=None)


def current_read_request():
    return _current.get()


class ReadRequest:
    def __init__(self, connection):
        self.connection = connection
        self.cancelled = Event()

    def check(self):
        if not self.cancelled.is_set():
            try:
                readable, _, _ = select([self.connection], [], [], 0)
                if readable and not self.connection.recv(1, MSG_PEEK):
                    self.cancelled.set()
            except (OSError, ValueError):
                self.cancelled.set()
        if self.cancelled.is_set():
            raise ReadRequestCancelled('atlas_request_cancelled')

    @contextmanager
    def bind(self, db):
        # No legacy blocking PQcancel fallback: retain statement timeouts instead.
        import psycopg
        if not psycopg.capabilities.has_cancel_safe():
            self.check()
            yield db
            return
        self.check()
        stop = Event()

        def watch():
            while not stop.wait(.05):
                try:
                    self.check()
                except ReadRequestCancelled:
                    try:
                        db.cancel_safe(timeout=.25)
                    except Exception:
                        pass  # The physical connection is discarded even if cancel fails.
                    return

        watcher = Thread(target=watch, name='atlas-read-cancel', daemon=True)
        watcher.start()
        try:
            yield _ReadConnection(db, self)
        finally:
            # Finish cancellation before rollback/close/pool release. A cancelled
            # physical connection is never handed to the next request.
            stop.set()
            watcher.join()
            self.check()


class _ReadConnection:
    def __init__(self, db, request):
        self.db, self.request = db, request

    def __getattr__(self, name):
        return getattr(self.db, name)

    def execute(self, *args, **kwargs):
        self.request.check()
        return self.db.execute(*args, **kwargs)

    def cursor(self, *args, **kwargs):
        self.request.check()
        return _ReadCursor(self.db.cursor(*args, **kwargs), self.request)


class _ReadCursor:
    def __init__(self, cursor, request):
        object.__setattr__(self, 'cursor', cursor)
        object.__setattr__(self, 'request', request)

    def __getattr__(self, name):
        return getattr(self.cursor, name)

    def __setattr__(self, name, value):
        setattr(self.cursor, name, value)

    def __enter__(self):
        self.cursor.__enter__()
        return self

    def __exit__(self, *args):
        return self.cursor.__exit__(*args)

    def execute(self, *args, **kwargs):
        self.request.check()
        return self.cursor.execute(*args, **kwargs)

    def __iter__(self):
        for row in self.cursor:
            self.request.check()
            yield row


@contextmanager
def read_request(connection):
    request = ReadRequest(connection)
    token = _current.set(request)
    try:
        request.check()
        yield request
    finally:
        _current.reset(token)
