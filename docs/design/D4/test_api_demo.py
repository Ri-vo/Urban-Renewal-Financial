"""Execute the actual Review Handler and JS controller over loopback HTTP."""
import os
from pathlib import Path
import subprocess
from threading import Thread
from http.server import ThreadingHTTPServer
from serve_api_demo import Handler, ROOT


def main():
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            env = {**os.environ, 'D4_TEST_ORIGIN': f'http://127.0.0.1:{server.server_port}'}
            subprocess.run(['node', '--test', str(Path(__file__).with_name('api-review.test.mjs'))],
                           cwd=ROOT, env=env, check=True, timeout=60)
        finally:
            server.shutdown()
            thread.join()


if __name__ == '__main__':
    main()
