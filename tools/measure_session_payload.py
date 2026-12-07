"""Offline comparison for #275; run from the repository with its dependencies."""
import json
import statistics
import timeit
from copy import deepcopy
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.sessions import SessionStore, SessionError
from services.x1_consumer.api import decimal_json
from services.x1_consumer.api import Handler
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.request import urlopen


def verify_http(payloads):
    class PayloadHandler(Handler):
        def do_GET(self):
            self.respond(200, payloads[int(self.path[1:])])
    server = ThreadingHTTPServer(('127.0.0.1', 0), PayloadHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for index, payload in enumerate(payloads):
            with urlopen(f'http://127.0.0.1:{server.server_port}/{index}', timeout=3) as response:
                body = response.read()
                expected = json.dumps(payload, ensure_ascii=False, allow_nan=False, default=decimal_json)
                assert json.loads(body) == json.loads(expected)
                assert len(body) == int(response.headers['Content-Length'])
                assert response.headers['Cache-Control'] == 'no-store'
    finally:
        server.shutdown()
        server.server_close()
        thread.join(2)


def main():
    rows = []
    payloads = []
    for case in ('manual', 'illustrative', 'synthetic', 'missing_area', 'gocheok_hold', 'edited', 'undo', 'r5_gocheok_hybrid'):
        pipeline = build_pipeline(case)
        store = SessionStore(lambda _: pipeline)
        session = store.create()
        states = [('initial', session)]
        other = store.create()
        states.append(('comparison_initial', store.compare(session['session_id'], other['session_id'],
            session['event_version'], other['event_version'])))
        request = deepcopy(pipeline.request)
        original = deepcopy(session['view'])
        request['budget']['scope_note'] += ' payload audit'
        for operation, extra in [('edit', {'request': request}), ('calculate', {}), ('undo', {})]:
            if operation == 'calculate' and original['screening_input']:
                mapping = deepcopy(original['screening_mapping'])
                mapping['plan_version'] = pipeline.request['plan']['version']
                store.command(session['session_id'], dict(operation='attach_screening', operation_id='reattach',
                    revision=pipeline.revision, input=original['screening_input'], rule_id=original['rule_id'], mapping=mapping))
            try:
                session = store.command(session['session_id'], dict(operation=operation, operation_id=operation,
                    revision=pipeline.revision, **extra))
                states.append((operation, session))
            except SessionError as error:
                states.append((operation + '_error', {'error': error.code}))
                states.append((operation + '_state', store.get(session['session_id'])))
        other = store.create()
        states.append(('comparison', store.compare(session['session_id'], other['session_id'],
            session['event_version'], other['event_version'])))
        for operation, data in states:
            payloads.append(data)
            options = dict(ensure_ascii=False, allow_nan=False, default=decimal_json)
            old = lambda: json.dumps(data, **options).encode('utf-8')
            new = lambda: json.dumps(data, **options, separators=(',', ':')).encode('utf-8')
            before, after = old(), new()
            assert json.loads(before) == json.loads(after)
            def bench(fn):
                return round(statistics.median(timeit.repeat(fn, number=100, repeat=5)) * 10000, 2)
            rows.append(dict(case=case, operation=operation, old_bytes=len(before), new_bytes=len(after),
                saved_pct=round((1-len(after)/len(before))*100, 2), old_encode_us=bench(old), new_encode_us=bench(new),
                old_decode_us=bench(lambda: json.loads(before)), new_decode_us=bench(lambda: json.loads(after))))
    verify_http(payloads)
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
