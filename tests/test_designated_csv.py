import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import unittest

from services.data_adapter import designated_csv as export
from services.data_adapter import designated_snapshot as snap


class CsvTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'snap'
        self.output = self.root.parent / 'csv'
        fixture = Path('experiments/r8-legal-api/fixtures/seoul_a_body.xml')
        self.law = snap.archived_law(fixture.read_bytes(),
                                     json.loads(fixture.with_suffix('.provenance.json').read_bytes()))
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def test_archive_and_unavailable(self):
        generation = snap.publish(self.root, self.law, snap.unavailable_pf())
        folder = export.run(self.root, self.output)
        with (folder/'legal.csv').open(encoding='utf8', newline='') as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual(rows, self.law[0])
        self.assertEqual(rows[0]['article'], '004400')
        with (folder/'pf_auxiliary.csv').open(encoding='utf8', newline='') as stream:
            self.assertEqual(len(list(csv.reader(stream))), 1)
        meta = json.loads((folder/'csv_manifest.json').read_bytes())
        self.assertEqual(meta['files'][1]['outcome'], 'unavailable')
        self.assertEqual(meta['snapshot_id'], generation)
        second = export.run(self.root,self.output.parent/'another')
        for path in second.iterdir():
            self.assertEqual(path.read_bytes(), (folder/path.name).read_bytes())
        export.run(self.root,self.output,verify=True)

    def test_mock_round_trip(self):
        notice = {'HOUSE_MANAGE_NO':'2022000846','PBLANC_NO':'2022000846','HOUSE_NM':''}
        self.law[0][0]['body_xml'] = '<조문 a="1">가,\r\n나</조문>'
        self.law[0][0]['data_status'] = 'mock'
        self.law[1]['source_type'] = 'mock'
        self.law[1].pop('provenance')
        for address in (None, r'\N', r'\\prefix', 'a,"b"\r\nc'):
            notice['HSSPLY_ADRES'] = address
            pf = snap.pf_response({'data':[notice],'matchCount':1},self.now,origin='mock')
            snap.publish(self.root,self.law,pf,allow_mock=True)
            with self.assertRaises(snap.SnapshotValidationError):
                export.run(self.root,self.output)
            folder = export.run(self.root,self.output,allow_mock=True)
            for kind, model in [('legal',self.law),('pf_auxiliary',pf)]:
                with (folder/(kind+'.csv')).open(newline='',encoding='utf8') as stream:
                    decoded = [{k: None if v == r'\N' else v[1:] if v.startswith('\\\\') else v
                                for k,v in row.items()} for row in csv.DictReader(stream)]
                self.assertEqual(decoded,model[0])

    def test_zero_and_tamper(self):
        pf = snap.pf_response({'data':[],'matchCount':0},self.now,origin='mock')
        gen = snap.publish(self.root,self.law,pf,allow_mock=True)
        folder = export.run(self.root,self.output,allow_mock=True)
        self.assertEqual(json.loads((folder/'csv_manifest.json').read_bytes())['files'][1]['outcome'],'empty')
        path = folder/'legal.csv'
        path.write_bytes(path.read_bytes()+b'x')
        with self.assertRaises(snap.SnapshotValidationError):
            export.run(self.root,self.output,verify=True,allow_mock=True)
        (self.root/gen/'legal.json').write_bytes(b'[]')
        with self.assertRaises(snap.SnapshotValidationError):
            export.run(self.root,self.output.parent/'bad',allow_mock=True)
