import importlib
from contextlib import closing
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from services.source_geo.ingest import file_hash, ingest_parcels, read_index


class SourceGeoTests(unittest.TestCase):
    def test_parcel_index_must_match_source_archive_before_database_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); archive=root/'source.zip'; archive.write_bytes(b'original')
            db=root/'index.sqlite'; c=sqlite3.connect(db)
            c.execute('CREATE TABLE edition(region, edition, digest, report)')
            c.execute('INSERT INTO edition VALUES (?,?,?,?)', ('11','AL_D002_11_20261108','0'*64,'{}'))
            c.commit();c.close()
            with self.assertRaisesRegex(ValueError,'archive and index hash mismatch'):
                ingest_parcels(None,db,archive,1)

    def test_source_hash_is_byte_sensitive_and_index_is_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); path=root/'x';path.write_bytes(b'a\r\nb'); first=file_hash(path)
            path.write_bytes(b'a\nb');self.assertNotEqual(first,file_hash(path))
            db=root/'index.sqlite'; c=sqlite3.connect(db);c.execute('CREATE TABLE x(id)');c.commit();c.close()
            with closing(read_index(db)) as c:
                with self.assertRaises(sqlite3.OperationalError): c.execute('INSERT INTO x VALUES (1)')

    def test_existing_legal_parser_preserves_edition_and_reference(self):
        api=importlib.import_module('experiments.r8-legal-api.legal_api')
        root=Path(__file__).resolve().parents[2]/'experiments/r8-legal-api/fixtures'
        path=root/'seoul_a_body.xml';p=json.loads(path.with_suffix('.provenance.json').read_text(encoding='utf8'))
        self.assertEqual(file_hash(path),p['excerpt_sha256'])
        spec=p['source_reference']; rec={'target':spec['target'],'operation':'body','provider':'A',
          'endpoint':'https://www.law.go.kr/DRF/lawService.do','params':spec,
          'response_sha256':p['raw_response_sha256'],'retrieved_at':p['retrieved_at'],'outcome':'success'}
        result=api.normalize(path.read_bytes(),rec,'unknown')
        self.assertEqual(result['document_id'],'2000719')
        self.assertEqual(result['effective_date'],'2026-07-13')
        self.assertIn('004400',[r['reference'] for r in result['provisions']])
        self.assertEqual(result['verification_status'],'blocked')


if __name__=='__main__':unittest.main()
