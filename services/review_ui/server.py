"""Same-origin loopback UI over the existing X1 API. Run from repository root."""
import argparse
import re
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from services.x1_consumer.api import Handler as ApiHandler
from services.x1_consumer.api import build_pipeline
from services.x1_consumer.sessions import SessionStore,SessionError

HERE = Path(__file__).resolve().parent
REACT_BUILD = HERE.parents[1] / 'frontend' / 'dist'
REACT_ASSET = re.compile(r'/candidate/assets/([A-Za-z0-9_-]+\.(js|css))')
ASSETS = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
          '/state.js': ('state.js', 'text/javascript'), '/style.css': ('style.css', 'text/css')}
ASSETS['/legacy/'] = ASSETS['/']


class Handler(ApiHandler):
    def store(self):
        if not hasattr(self.server,'sessions'):
            self.server.review_sources={}
            def factory(case):
                if case.startswith('source:'):
                    from .selection import build_selected
                    return build_selected(self.server.review_sources[case])
                return build_pipeline(case,calculate=False)
            self.server.sessions=SessionStore(factory)
        return self.server.sessions

    def do_POST(self):
        if urlsplit(self.path).path!='/api/review/sessions':return super().do_POST()
        try:
            self.check_origin()
            if urlsplit(self.path).query:raise SessionError('invalid_query')
            from .selection import select_source
            from uuid import uuid4
            source,context=select_source(self.read_body())
            store=self.store();key='source:'+uuid4().hex
            self.server.review_sources[key]=source
            try:result=store.create(key)
            finally:self.server.review_sources.pop(key,None)
            self.respond(201,{**result,'source_selection':context})
        except SessionError as e:self.respond(e.status,{'error':e.code})
        except Exception:self.respond(500,{'error':'source_selection_failed'})

    def do_GET(self):
        parsed=urlsplit(self.path)
        cutover = getattr(self.server, 'react_candidate', False)
        if cutover and parsed.path in ('/', '/candidate'):
            self.send_response(302)
            self.send_header('Location', '/candidate/')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            return
        if parsed.path=='/api/review/source':
            from .sources import inspect
            query=parse_qs(parsed.query)
            if set(query)-{'case'} or len(query.get('case',['mock']))!=1:
                return self.respond(400,{'error':'invalid_source_query'})
            try:return self.respond(200,inspect(query.get('case',['mock'])[0]))
            except ValueError:return self.respond(400,{'error':'invalid_source_case'})
        asset = ASSETS.get(parsed.path)
        if asset is not None:
            body = (HERE / asset[0]).read_bytes()
            if cutover and parsed.path == '/legacy/':
                body = body.replace(
                    b'<!-- react-candidate-link -->',
                    '<p><a href="/candidate/">React 후보 검토 열기</a></p>'.encode(),
                )
            content_type = asset[1]
        elif cutover and parsed.path == '/candidate/':
            return self.send_ui_file(REACT_BUILD / 'index.html', 'text/html')
        elif cutover and (match := REACT_ASSET.fullmatch(parsed.path)):
            content_type = {'js': 'text/javascript', 'css': 'text/css'}[match[2]]
            return self.send_ui_file(REACT_BUILD / 'assets' / match[1], content_type)
        else:
            return super().do_GET()
        self.send_ui(body, content_type)

    def send_ui_file(self, path, content_type):
        try:
            body = path.read_bytes()
        except FileNotFoundError:
            return self.respond(404, {'error': 'not_found'})
        self.send_ui(body, content_type)

    def send_ui(self, body, content_type):
        self.send_response(200)
        self.send_header('Content-Type', content_type + '; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8767)
    parser.add_argument('--react-candidate', action='store_true',
                        help='Use the built React Candidate / Screening entry on this loopback server.')
    args = parser.parse_args()
    if args.react_candidate and not (REACT_BUILD / 'index.html').is_file():
        parser.error('Build the frontend before enabling --react-candidate.')
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    server.react_candidate = args.react_candidate
    print(f'Review UI: http://127.0.0.1:{server.server_port}/', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
