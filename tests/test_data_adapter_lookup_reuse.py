import shutil
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from services.data_adapter import service


class RecordedLookupReuseTests(unittest.TestCase):
    def test_verified_site_and_manifest_are_read_once_per_lookup(self):
        original = Path.read_bytes
        for source, selected in (
            ('sites', 'data/processed/atlas_contract_sample.json'),
            ('buildings', 'reports/quoted-20261105/raw_manifest.json'),
            ('parcels', 'reports/localhost-20261105/raw_manifest.json'),
        ):
            with self.subTest(source=source):
                counts = Counter()

                def read(path):
                    counts[path] += 1
                    return original(path)

                with patch.object(Path, 'read_bytes', read):
                    result = service.DataService(now='2026-11-05T10:00:00+00:00').query(
                        source, mode='recorded')
                self.assertEqual(result['state'], 'ready')
                self.assertEqual(counts[service.ROOT / selected], 1)

    def test_verified_file_changes_are_detected_between_requests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / '_r3'
            shutil.copytree(service.ROOT, root)
            with patch.object(service, 'ROOT', root):
                adapter = service.DataService(now='2026-11-05T10:00:00+00:00')
                self.assertEqual(adapter.query('sites', mode='recorded')['state'], 'ready')
                sample = root / 'data/processed/atlas_contract_sample.json'
                sample.write_bytes(sample.read_bytes() + b' ')
                self.assertEqual(adapter.query('sites', mode='recorded')['state'], 'version_changed')
                sample.unlink()
                self.assertEqual(adapter.query('sites', mode='recorded')['state'], 'source_failure')


if __name__ == '__main__':
    unittest.main()
