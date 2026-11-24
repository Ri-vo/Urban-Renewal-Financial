"""Same-origin peak design assets preserve the existing static-file boundary."""
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from services.review_ui.server import Handler


class PeakDesignAssetTests(unittest.TestCase):
    @contextmanager
    def server(self):
        with tempfile.TemporaryDirectory() as directory:
            build = Path(directory)
            (build / 'design/peak-v03').mkdir(parents=True)
            (build / 'assets').mkdir()
            (build / 'design/peak-v03/hero.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
            (build / 'design/peak-v04').mkdir(parents=True)
            (build / 'design/peak-v04/peak-logo.png').write_bytes(b'\x89PNG\r\n\x1a\n')
            (build / 'assets/noto-sans-kr-0-wght-normal-abcd1234.woff2').write_bytes(b'wOF2')
            (build / 'assets/preview-ko-regular-abcd1234.otf').write_bytes(b'OTTO')
            (build / 'index.html').write_text('<!doctype html><title>peak</title>')
            with patch('services.review_ui.server.REACT_BUILD', build):
                server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    yield f'http://127.0.0.1:{server.server_port}'
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=3)

    def test_approved_svg_and_font_are_same_origin_with_strict_csp(self):
        with self.server() as origin:
            for path, mime in [('/design/peak-v03/hero.svg', 'image/svg+xml'),
                               ('/design/peak-v04/peak-logo.png', 'image/png'),
                               ('/assets/preview-ko-regular-abcd1234.otf', 'font/otf'),
                               ('/assets/noto-sans-kr-0-wght-normal-abcd1234.woff2', 'font/woff2')]:
                with self.subTest(path=path), urlopen(origin + path) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.headers.get_content_type(), mime)
                    self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
                    self.assertIn("script-src 'self'", response.headers['Content-Security-Policy'])
                    self.assertNotIn('unsafe-inline', response.headers['Content-Security-Policy'])
                    self.assertTrue(response.read())

    def test_runtime_other_directories_and_traversal_remain_unavailable(self):
        with self.server() as origin:
            for path in ['/design/peak-v03/support.js', '/design/peak-v03/missing.svg', '/design/peak-v05/hero.svg', '/design/peak-v04/hero.gif',
                         '/design/hero.svg', '/design/peak-v03/../../index.html',
                         '/design/peak-v03/%2e%2e/index.html', '/assets/../index.html']:
                with self.subTest(path=path), self.assertRaises(HTTPError) as error:
                    urlopen(origin + path)
                self.assertEqual(error.exception.code, 404)


if __name__ == '__main__':
    unittest.main()
