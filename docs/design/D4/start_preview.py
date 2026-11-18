"""Verify and serve the D4 review bundle on loopback; does not run NVDA."""
import argparse
import functools
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path, PurePosixPath
import sys
import webbrowser


def verify_bundle(root):
    root = Path(root).resolve()
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    files = manifest.get('files', {})
    if not isinstance(files, dict) or 'dist/atlas-screening.html' not in files:
        raise ValueError('Manifest must include dist/atlas-screening.html')
    for name, expected in files.items():
        relative = PurePosixPath(name)
        if relative.is_absolute() or relative.parts[0] != 'dist' or '..' in relative.parts or '\\' in name:
            raise ValueError('Unsafe manifest path: ' + name)
        path = (root / name).resolve()
        if not path.is_relative_to(root / 'dist'):
            raise ValueError('File escapes bundle dist: ' + name)
        if not path.is_file():
            raise ValueError('Missing bundle file: ' + name)
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError('SHA-256 mismatch: ' + name)
    return manifest


class ReviewHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def log_message(self, format, *args):
        pass


def create_server(root, port=0):
    handler = functools.partial(ReviewHandler, directory=str(Path(root).resolve() / 'dist'))
    return ThreadingHTTPServer(('127.0.0.1', port), handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-only', action='store_true')
    parser.add_argument('--no-browser', action='store_true')
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parent
    try:
        manifest = verify_bundle(root)
    except (OSError, ValueError, TypeError, KeyError) as error:
        print('D4 bundle verification FAILED: ' + str(error), file=sys.stderr)
        return 1
    print('D4 source: ' + str(manifest.get('source_head', 'UNKNOWN')))
    print('SHA-256 files verified: ' + str(len(manifest['files'])))
    print('Synthetic fixtures only. NVDA: NOT RUN. No live API, map or calculation.')
    if args.verify_only:
        return 0
    with create_server(root) as server:
        url = 'http://127.0.0.1:' + str(server.server_port) + '/atlas-screening.html?layout=a'
        print('Open in Chrome: ' + url, flush=True)
        print('Keep this window open. Stop with Ctrl+C. No software is installed.', flush=True)
        if not args.no_browser:
            try:
                webbrowser.open(url)
            except webbrowser.Error:
                print('Open the URL above manually in Chrome.', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
