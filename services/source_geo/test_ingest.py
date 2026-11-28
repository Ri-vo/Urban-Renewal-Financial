import importlib
import io
import zipfile
from contextlib import closing
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

from services.source_geo.ingest import file_hash, ingest_parcels, read_index
from services.source_geo.planning import rows_from_archive
from services.source_geo.run_batches import validate_proof, probe_disk, save_checkpoint, load_checkpoint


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

    def test_disk_probe_and_checkpoint_fail_closed(self):
        command=[sys.executable,'-c','print(12345)']
        self.assertEqual(probe_disk(command,10000),12345)
        with self.assertRaisesRegex(ValueError,'below threshold'):probe_disk(command,13000)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'checkpoint.json';identity={'edition':'sample','index_sha256':'abc'}
            self.assertEqual(load_checkpoint(path,identity,4),4)
            save_checkpoint(path,identity,9)
            self.assertEqual(load_checkpoint(path,identity,4),9)
            with self.assertRaisesRegex(ValueError,'identity mismatch'):load_checkpoint(path,{'edition':'other'},4)

    def test_resume_rejects_archive_changed_since_full_proof(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);index=root/'index.sqlite';index.write_bytes(b'index')
            archive=root/'source.zip';archive.write_bytes(b'source')
            proof=root/'proof.json';proof.write_text(json.dumps({'partial':False,'source_rows':2993936,'accepted':2993871,
              'invalid':65,'deleted':0,'index_sha256':file_hash(index),'archives':[{'name':archive.name,'sha256':file_hash(archive)}]}),encoding='utf8')
            self.assertFalse(validate_proof(index,archive,proof)['partial'])
            archive.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'archive hash differs'):validate_proof(index,archive,proof)

    def test_planning_rows_preserve_raw_values_and_quarantine_bad_width(self):
        with tempfile.TemporaryDirectory() as tmp:
            nested=io.BytesIO()
            with zipfile.ZipFile(nested,'w') as z:
                z.writestr('data.csv','wevd_cd,area_nm,extra\n001,구역,\n002,short\n'.encode('cp949'))
            path=Path(tmp)/'planning.zip'
            with zipfile.ZipFile(path,'w') as z:z.writestr('inner.zip',nested.getvalue())
            rows=list(rows_from_archive(path))
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[0][1],'구역')
            self.assertEqual(rows[0][2]['record']['wevd_cd'],'001')
            self.assertEqual(rows[0][2]['record']['extra'],'')
            self.assertFalse(rows[0][3])
            self.assertTrue(rows[1][3])
            self.assertEqual(rows[1][2]['values'],['002','short'])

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
