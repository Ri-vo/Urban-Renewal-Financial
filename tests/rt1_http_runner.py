"""Run the RT1 TypeScript HTTP contract test against the existing offline server."""
from http.server import ThreadingHTTPServer
from pathlib import Path
import subprocess
from threading import Thread

from services.review_ui.server import Handler


FRONTEND = Path(__file__).resolve().parents[1] / 'frontend'


def run():
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            subprocess.run(
                ['node', '--import', 'tsx', 'tests/api.integration.ts',
                 f'http://127.0.0.1:{server.server_port}'],
                cwd=FRONTEND, check=True, timeout=30,
            )
        finally:
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    run()
