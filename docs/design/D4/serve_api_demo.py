"""Loopback-only D4 artifact over the unchanged Review server and CSP."""
import argparse
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from services.review_ui.server import Handler as ReviewHandler

ARTIFACT = Path(__file__).resolve().parent
FILES = {
    '/design/d4/': ('api-review.html', 'text/html'),
    '/design/d4/api-review.css': ('api-review.css', 'text/css'),
    '/design/d4/api-review.mjs': ('api-review.mjs', 'text/javascript'),
    '/design/d4/review-api.mjs': ('review-api.mjs', 'text/javascript'),
}


class Handler(ReviewHandler):
    def do_GET(self):
        parsed = urlsplit(self.path)
        if parsed.path in FILES:
            if parsed.query:
                return self.respond(400, {'error': 'invalid_query'})
            filename, kind = FILES[parsed.path]
            return self.send_ui_file(ARTIFACT / filename, kind)
        return super().do_GET()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8768)
    args = parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1', args.port), Handler) as server:
        print(f'D4 API candidate: http://127.0.0.1:{server.server_port}/design/d4/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
