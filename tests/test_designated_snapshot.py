"""Offline tests: archived ordinance and explicitly simulated PF responses."""
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch, Mock

from services.data_adapter import designated_snapshot as snap
from services.data_adapter.service import DataService

FIX = Path('experiments/r8-legal-api/fixtures/seoul_a_body')
WHEN = datetime(2026, 10, 1, tzinfo=timezone(timedelta(hours=9)))
PFKEY = ('2022000846', '2022000846')
LAWKEY = ('2000719', '2149501', '004400')


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.raw = FIX.with_suffix('.xml').read_bytes()
        self.meta = json.loads(FIX.with_suffix('.provenance.json').read_bytes())
        self.law = snap.archived_law(self.raw, self.meta)
        self.payload = {'matchCount': 1, 'data': [dict(HOUSE_MANAGE_NO=PFKEY[0],
            PBLANC_NO=PFKEY[1], HSSPLY_ADRES=None, RCRIT_PBLANC_DE='2022-11-25')]}
        self.read = DataService().designated_record_from_snapshot

    def publish(self, pf=None):
        return snap.publish(self.root, self.law, pf or snap.unavailable_pf())

    def test_archive_and_b1(self):
        gen = self.publish()
        row = self.read(self.root, 'law', LAWKEY)
        expected = snap.api.law_rows(self.raw, snap.TARGET['law'][0],
                                     datetime.fromisoformat(self.meta['retrieved_at']))[0]
        self.assertEqual(tuple(row.values()), expected)
        self.assertIs(type(row['effective_date']), date)
        self.assertEqual(row['article'], '004400')
        self.assertIsNone(self.read(self.root, 'law', (*LAWKEY[:2], '44')))
        with self.assertRaises(snap.DesignatedSourceUnavailable):
            self.read(self.root, 'pf', PFKEY)
        with self.assertRaises(ValueError):
            self.read(self.root, 'pf', ['1'])
        with self.assertRaises(KeyError):
            self.read(self.root, 'bad', [])
        manifest = json.loads((self.root/gen/'manifest.json').read_bytes())
        for entry in manifest['files']:
            raw = (self.root/gen/entry['path']).read_bytes()
            self.assertEqual((len(raw), hashlib.sha256(raw).hexdigest(), len(json.loads(raw))),
                             (entry['byte_length'], entry['sha256'], entry['record_count']))

    def test_simulated_successful_transport_contract(self):
        with patch.object(snap.api, 'fetch_response', return_value=(Mock(json=lambda: self.payload), WHEN)):
            pf = snap.live('pf')
        self.publish(pf)
        row = self.read(self.root, 'pf', PFKEY)
        self.assertIsNone(row['house_name'])
        self.assertIsNone(row['supply_address'])
        self.assertEqual(row['retrieved_at'].tzinfo, timezone.utc)
        self.assertEqual(row['retrieved_at'], WHEN)
        self.assertEqual(row['announcement_date'], date(2022,11,25))
        self.assertEqual(pf[1]['missing_fields'], {'house_name':'source_field_absent','supply_address':'source_null'})

    def test_normal_zero_and_failures(self):
        zero = snap.pf_response({'data': [], 'matchCount': 0}, WHEN)
        gen = self.publish(zero)
        self.assertIsNone(self.read(self.root, 'pf', PFKEY))
        for count in (1, False, '0'):
            with self.assertRaises(ValueError):
                snap.pf_response({'data': [], 'matchCount': count}, WHEN)
        with patch.object(snap.api,'fetch_response',side_effect=RuntimeError('HTTP 503')):
            with self.assertRaises(RuntimeError):
                self.publish(snap.live('pf'))
        self.assertEqual(snap.pointer(self.root,'CURRENT'), gen)
        with self.assertRaises(snap.SnapshotValidationError):
            self.publish()

    def test_duplicate_and_invalid_dates(self):
        pf = snap.pf_response(self.payload, WHEN)
        pf[0].append(pf[0][0])
        with self.assertRaises(snap.SnapshotValidationError):
            self.publish(pf)
        pf[0].pop()
        pf[0][0]['announcement_date'] = '2022-02-31'
        with self.assertRaises(snap.SnapshotValidationError):
            self.publish(pf)

    def test_mock_boundary(self):
        pf = snap.pf_response(self.payload, WHEN, origin='mock')
        with self.assertRaises(snap.SnapshotValidationError):
            self.publish(pf)
        gen = snap.publish(self.root, self.law, pf, allow_mock=True)
        row = snap.read_generation(self.root/gen,gen,allow_mock=True)['pf'][1][PFKEY]
        self.assertEqual(row['data_status'],'mock')
        with self.assertRaises(snap.SnapshotValidationError):
            self.read(self.root,'pf',PFKEY)

    def test_partial_write_and_switch_failure(self):
        old = self.publish()
        original = snap.write
        for filename in ('pf_auxiliary.json','CURRENT'):
            def fail(path, raw):
                if path.name == filename:
                    path.write_bytes(raw[:2])
                    raise OSError('interrupted')
                original(path,raw)
            with patch.object(snap,'write',side_effect=fail), self.assertRaises(OSError):
                self.publish()
            self.assertEqual(snap.pointer(self.root,'CURRENT'),old)
            self.assertEqual(self.read(self.root,'law',LAWKEY)['article'],'004400')

    def test_corruption_and_recovery(self):
        old, new = self.publish(), self.publish()
        path = self.root/new/'legal.json'
        path.write_bytes(path.read_bytes().replace(b'004400',b'004401'))
        with self.assertRaises(snap.SnapshotValidationError):
            self.read(self.root,'law',LAWKEY)
        self.assertEqual(snap.recover(self.root),old)
        self.assertEqual(self.read(self.root,'law',LAWKEY)['article'],'004400')

    def test_manifest_integrity_and_paths(self):
        gen = self.publish()
        path = self.root/gen/'manifest.json'
        raw = path.read_bytes()
        for field, value in [('path','../legal.json'),('record_count',2),('byte_length',0),('sha256','bad')]:
            obj = json.loads(raw)
            obj['files'][0][field] = value
            path.write_bytes(snap.encode(obj))
            with self.assertRaises(snap.SnapshotValidationError):
                self.read(self.root,'law',LAWKEY)
        path.write_bytes(raw.replace(b'"1.0"', b'"2.0"'))
        with self.assertRaises(snap.SnapshotValidationError):
            self.read(self.root,'law',LAWKEY)
        path.write_bytes(raw)
        data = self.root/gen/'pf_auxiliary.json'
        data.unlink()
        data.symlink_to(path)
        with self.assertRaises(snap.SnapshotValidationError):
            self.read(self.root,'law',LAWKEY)

    def test_concurrent_and_stale(self):
        with ThreadPoolExecutor(2) as pool:
            ids = list(pool.map(lambda _: self.publish(), range(2)))
        self.assertEqual(set(ids),{snap.pointer(self.root,n) for n in ('CURRENT','PREVIOUS')})
        self.publish(snap.pf_response(self.payload, WHEN))
        with self.assertRaises(snap.SnapshotValidationError):
            self.publish(snap.pf_response(self.payload, WHEN-timedelta(days=1)))

    def test_source_mismatch(self):
        with self.assertRaises(snap.SnapshotValidationError):
            snap.archived_law(self.raw+b' ', self.meta)
        self.payload['data'][0]['PBLANC_NO'] = 'wrong'
        with self.assertRaises(ValueError):
            snap.pf_response(self.payload,WHEN)
