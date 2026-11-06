"""Same-origin loopback UI over the existing X1 API. Run from repository root."""
import argparse
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from services.x1_consumer.api import Handler as ApiHandler

HERE = Path(__file__).resolve().parent
ASSETS = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
          '/state.js': ('state.js', 'text/javascript'), '/style.css': ('style.css', 'text/css')}


class Handler(ApiHandler):
    def do_GET(self):
        parsed=urlsplit(self.path)
        if parsed.path=='/api/review/source':
            from .sources import inspect
            query=parse_qs(parsed.query)
            if set(query)-{'case'} or len(query.get('case',['mock']))!=1:
                return self.respond(400,{'error':'invalid_source_query'})
            try:return self.respond(200,inspect(query.get('case',['mock'])[0]))
            except ValueError:return self.respond(400,{'error':'invalid_source_case'})
        asset = ASSETS.get(parsed.path)
        if asset is None:
            return super().do_GET()
        body = (HERE / asset[0]).read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', asset[1] + '; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8767)
    args = parser.parse_args()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'Review UI: http://127.0.0.1:{server.server_port}/', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
