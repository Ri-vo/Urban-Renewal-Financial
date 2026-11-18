"""Offline review integrity and loopback serving, not NVDA verification."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from urllib.request import urlopen

SOURCE = Path(__file__).resolve().parents[1] / 'docs/design/D4/start_preview.py'
spec = importlib.util.spec_from_file_location('d4_start_preview', SOURCE)
preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preview)


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'dist').mkdir()
        (self.root / 'dist/atlas-screening.html').write_bytes(b'<h1>D4 synthetic fixture</h1>')
        self.manifest = {'source_head': 'synthetic-test', 'nvda': 'NOT RUN', 'files': {
            'dist/atlas-screening.html': hashlib.sha256(b'<h1>D4 synthetic fixture</h1>').hexdigest()}}
        self.save_manifest()

    def save_manifest(self):
        (self.root / 'manifest.json').write_text(json.dumps(self.manifest), encoding='utf-8')

    def test_valid_hash_and_loopback_http(self):
        self.assertEqual(preview.verify_bundle(self.root)['source_head'], 'synthetic-test')
        server = preview.create_server(self.root)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            self.assertEqual(server.server_address[0], '127.0.0.1')
            with urlopen('http://127.0.0.1:%s/atlas-screening.html' % server.server_port, timeout=3) as response:
                self.assertEqual(response.read(), b'<h1>D4 synthetic fixture</h1>')
                self.assertEqual(response.headers['Cache-Control'], 'no-store')
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_corrupt_or_missing_file_is_rejected(self):
        (self.root / 'dist/atlas-screening.html').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
            preview.verify_bundle(self.root)
        (self.root / 'dist/atlas-screening.html').unlink()
        with self.assertRaisesRegex(ValueError, 'Missing bundle file'):
            preview.verify_bundle(self.root)

    def test_parent_absolute_and_backslash_paths_are_rejected(self):
        for name in ['dist/../../private', '/dist/private', 'dist\\..\\private']:
            with self.subTest(name=name):
                self.manifest['files'][name] = '0' * 64
                self.save_manifest()
                with self.assertRaisesRegex(ValueError, 'Unsafe manifest path'):
                    preview.verify_bundle(self.root)
                del self.manifest['files'][name]


if __name__ == '__main__':
    unittest.main()
