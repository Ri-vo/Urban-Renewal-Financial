"""Exercise the B1 CLI process over loopback with an empty credential environment."""
import json
import subprocess
import sys
from contextlib import contextmanager
from datetime import date, datetime, timezone
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import urlencode, urlsplit
from unittest.mock import patch

from services.data_adapter import designated_snapshot as snap
from services.data_adapter.designated_server import Backend, BackendUnavailable
from services.data_adapter.designated import law_rows

LAW = ('2000719', '2149501', '004400')
PF = ('2022000846', '2022000846')


@contextmanager
def server(root):
    command = [sys.executable, '-m', 'services.data_adapter', 'designated-server',
               '--backend', 'json', '--snapshot-root', str(root), '--port', '0']
    with subprocess.Popen(command, env={}, stdout=subprocess.PIPE, text=True) as process:
        try:
            url = urlsplit(process.stdout.readline().strip())
            if not url.port:
                raise RuntimeError('server did not start')
            yield url.port
        finally:
            process.terminate()
            process.wait(timeout=10)


def request(port, kind, keys):
    conn = HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        query = urlencode({'kind': kind, 'key': keys}, doseq=True)
        conn.request('GET', '/api/b1/designated?' + query)
        response = conn.getresponse()
        return response.status, json.load(response)
    finally:
        conn.close()


class ServerTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        path = Path('experiments/r8-legal-api/fixtures/seoul_a_body.xml')
        self.raw = path.read_bytes()
        self.meta = json.loads(path.with_suffix('.provenance.json').read_bytes())
        self.law = snap.archived_law(self.raw, self.meta)
        self.old = snap.publish(self.root, self.law, snap.unavailable_pf())

    def test_archive_repeat_and_restart(self):
        observed = datetime.fromisoformat(self.meta['retrieved_at'])
        expected = law_rows(self.raw, snap.TARGET['law'][0], observed)[0]
        native = Backend('json', self.root).lookup('law', LAW)
        self.assertEqual(tuple(native.values()), expected)
        self.assertIs(type(native['effective_date']), date)
        self.assertIs(type(native['retrieved_at']), datetime)
        self.assertEqual(native['retrieved_at'].utcoffset(), timezone.utc.utcoffset(None))
        wire = {k: v.isoformat() if isinstance(v,date) else v for k,v in native.items()}
        for _ in range(2):
            with server(self.root) as port:
                for _ in range(2):
                    self.assertEqual(request(port, 'law', LAW), (200, wire))
                self.assertEqual(request(port,'law',(*LAW[:2],'44')), (404,{'error':'record_not_found'}))
                self.assertEqual(request(port,'pf',PF), (503,{'error':'source_unavailable'}))
                self.assertEqual(request(port,'other',PF), (400,{'error':'unsupported_kind'}))
                self.assertEqual(request(port,'law',PF), (400,{'error':'invalid_query'}))

    def test_damage_version_and_recovery(self):
        gen = snap.publish(self.root, self.law, snap.unavailable_pf())
        with server(self.root) as port:
            folder = self.root/gen
            file = folder/'manifest.json'
            original = file.read_bytes()
            file.write_bytes(original.replace(b'"1.0"',b'"2.0"'))
            self.assertEqual(request(port,'law',LAW),(503,{'error':'invalid_snapshot'}))
            file.write_bytes(original)
            (folder/'legal.json').write_bytes(b'[]')
            self.assertEqual(request(port,'law',LAW),(503,{'error':'invalid_snapshot'}))
            self.assertEqual(snap.recover(self.root),self.old)
            self.assertEqual(request(port,'law',LAW)[0],200)
        with server(self.root/'missing') as port:
            self.assertEqual(request(port,'law',LAW),(503,{'error':'invalid_snapshot'}))

    def test_simulated_pf_response_contract(self):
        # Simulate successful transport in a disposable root to exercise production lookup.
        when = datetime(2026,1,1,tzinfo=timezone.utc)
        with server(self.root) as port:
            snap.publish(self.root,self.law,snap.pf_response({'data':[],'matchCount':0},when))
            self.assertEqual(request(port,'pf',PF),(404,{'error':'record_not_found'}))
            item = {'HOUSE_MANAGE_NO':PF[0],'PBLANC_NO':PF[1]}
            snap.publish(self.root,self.law,snap.pf_response({'data':[item],'matchCount':1},when))
            status,row = request(port,'pf',PF)
            self.assertEqual(status,200)
            for key in ('house_name','supply_address','announcement_date'):
                self.assertIsNone(row[key])

    def test_backend_configuration_and_native_errors(self):
        with self.assertRaises(ValueError):
            Backend('json')
        with self.assertRaises(ValueError):
            Backend('postgres',self.root)
        backend = Backend('json',self.root)
        with self.assertRaises(KeyError):
            backend.lookup('bad',PF)
        with self.assertRaises(ValueError):
            backend.lookup('law',PF)
        with self.assertRaises(snap.DesignatedSourceUnavailable):
            backend.lookup('pf',PF)
        self.assertIsNone(backend.lookup('law',(*LAW[:2],'44')))
        with self.assertRaises(snap.SnapshotValidationError):
            Backend('json',self.root/'absent').lookup('law',LAW)
        with patch.dict('os.environ',{},clear=True), self.assertRaises(BackendUnavailable):
            Backend('postgres').lookup('law',LAW)
