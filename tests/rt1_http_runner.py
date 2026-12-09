"""Run RT1 fixture parity and HTTP checks with the existing offline provider."""
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
from threading import Thread

from .rt1_contract_fixtures import fixtures
from .site_identity_fixture import use_synthetic_catalog
from services.review_ui.server import Handler
from services.x1_consumer.api import decimal_json


# pytest 밖에서 도는 러너라 루트 conftest.py가 적용되지 않는다. 합성 자료 시험이므로 file 모드를 명시한다(#247).
os.environ.setdefault('URF_SOURCE_GEO_MODE', 'file')
os.environ.setdefault('URF_ENABLE_SOURCE_FIXTURES', '1')

FRONTEND = Path(__file__).resolve().parents[1] / 'frontend'


def node_test(script, *args, payload=None):
    subprocess.run(
        ['node', '--import', 'tsx', f'tests/{script}.integration.ts', *args],
        cwd=FRONTEND, input=payload, check=True, timeout=30,
    )


def run():
    payload = json.dumps(fixtures(), default=decimal_json).encode()
    for script in ('contracts', 'state'):
        node_test(script, payload=payload)

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            origin = f'http://127.0.0.1:{server.server_port}'
            node_test('api', origin)
            node_test('d11-studio', origin)
            node_test('dev8-rebind', origin)
            node_test('fs4-spatial', origin)
            node_test('rv1', origin, payload=payload)
            with use_synthetic_catalog():
                node_test('site-identity', origin)
        finally:
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    run()
