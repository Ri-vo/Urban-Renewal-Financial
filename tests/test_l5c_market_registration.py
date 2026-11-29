"""Offline checks for the P32 packet registration input boundary."""
import hashlib
import tempfile
import unittest
from pathlib import Path

from services.source_geo.ingest_l5c_market import validate_document


class MarketRegistrationInputTest(unittest.TestCase):
    def check_document(self, raw, *, valid):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'snapshot.json'
            path.write_bytes(raw)
            digest = hashlib.sha256(raw).hexdigest()
            if valid:
                self.assertEqual(validate_document(path, digest).encode('utf8'), raw)
                with self.assertRaises(ValueError):
                    validate_document(path, '0' * 64)
            else:
                with self.assertRaises((ValueError, UnicodeError)):
                    validate_document(path, digest)

    def test_preserves_exact_utf8_bytes(self):
        self.check_document('{"schema_version":1,"sites":{"가":{}}}\r\n'.encode('utf8'), valid=True)

    def test_rejects_invalid_schema_and_json(self):
        for raw in (b'{}', b'{"schema_version":2,"sites":{"a":{}}}',
                    b'{"schema_version":1,"sites":{}}',
                    b'{"schema_version":1,"sites":{"a":NaN}}', b'\xff'):
            with self.subTest(raw=raw):
                self.check_document(raw, valid=False)


if __name__ == '__main__':
    unittest.main()
