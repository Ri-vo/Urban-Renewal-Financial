"""Run focused DEV10 Reader checks against Review routes, directly or via loopback."""
import argparse
from email.message import Message
from http.server import ThreadingHTTPServer
import json
from threading import Thread
from types import SimpleNamespace

from services.review_ui.server import Handler
from services.x1_consumer.api import decimal_json
from .rt1_http_runner import node_test


SITE_ID = 'seoul:OA-22856:1081'


class DirectHandler(Handler):
    def __init__(self, server):
        self.server = server
        self.headers = Message()

    def call(self, method, path, body=None):
        self.path = path
        self.body = body
        getattr(self, 'do_' + method)()
        return self.response

    def read_body(self):
        return self.body

    def respond(self, status, body):
        self.response = (status, body)


def routes():
    handler = DirectHandler(SimpleNamespace())
    recorded = handler.call('GET', '/api/review/source?case=recorded')
    assert recorded[0] == 200, recorded
    source = recorded[1]['response']
    selection = dict(source_case='recorded', source_snapshot=source['snapshot_id'],
                     site_id=SITE_ID, use_fallback=False, confirm_assumptions=True)
    selected = handler.call('POST', '/api/review/sessions', selection)
    assert selected[0] == 201, selected
    assumed = handler.call('POST', '/api/x1/sessions', {'case': 'synthetic'})
    assert assumed[0] == 201, assumed
    session = assumed[1]
    calculated = handler.call('POST', f"/api/x1/sessions/{session['session_id']}/commands", {
        'operation': 'calculate', 'operation_id': '00000000-0000-4000-8000-000000000010', 'revision': session['view']['revision'],
    })
    assert calculated[0] == 200, calculated
    stale = handler.call('GET', '/api/review/source?case=stale')
    assert stale[0] == 200 and 'legal_notice_evidence' not in stale[1]['response']
    return dict(recorded=recorded, selected=selected, assumed=assumed, calculated=calculated, stale=stale)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--http', action='store_true')
    if not parser.parse_args().http:
        node_test('dev10-reader', payload=json.dumps(routes(), default=decimal_json).encode())
        return
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            node_test('dev10-reader', f'http://127.0.0.1:{server.server_port}')
        finally:
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    run()
