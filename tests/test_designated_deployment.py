"""POSIX temporary directories, loopback server and simulated notices only."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from services.data_adapter import designated_snapshot as snap
from tests.test_designated_server import LAW, PF, request, server


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=".")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "snap"
        fixture = Path("experiments/r8-legal-api/fixtures/seoul_a_body.xml")
        self.law = snap.archived_law(
            fixture.read_bytes(),
            json.loads(fixture.with_suffix(".provenance.json").read_bytes()),
        )
        self.old = snap.publish(self.root, self.law, snap.unavailable_pf())

    def test_read_only_and_paths(self):
        # run under an ordinary deployment user; root bypasses Unix mode bits
        if os.geteuid() == 0:
            self.skipTest("requires unprivileged uid")
        paths = [self.root, *self.root.rglob("*")]
        modes = [(p, p.stat().st_mode) for p in paths]
        try:
            for p in paths:
                p.chmod(0o555 if p.is_dir() else 0o444)
            for path in (self.root, self.root.resolve()):
                with server(path) as port:
                    self.assertEqual(request(port, "law", LAW)[0], 200)
            with self.assertRaises(PermissionError):
                snap.publish(self.root, self.law, snap.unavailable_pf())
        finally:
            for p, mode in modes:
                p.chmod(mode)
        self.assertEqual(snap.pointer(self.root, "CURRENT"), self.old)

    def test_port_and_options(self):
        cmd = [sys.executable, "-m", "services.data_adapter", "designated-server"]
        with server(self.root) as port:
            for options, code in [
                (["--backend", "bad"], 2),
                (["--backend", "json"], 2),
                (
                    [
                        "--backend",
                        "json",
                        "--snapshot-root",
                        str(self.root),
                        "--port",
                        str(port),
                    ],
                    1,
                ),
            ]:
                result = subprocess.run(
                    cmd + options, env={}, capture_output=True, timeout=10
                )
                self.assertEqual(result.returncode, code)
            self.assertEqual(request(port, "law", LAW)[0], 200)

    def test_missing_data_file_recover(self):
        new = snap.publish(self.root, self.law, snap.unavailable_pf())
        with server(self.root) as port:
            (self.root / new / "legal.json").unlink()
            self.assertEqual(
                request(port, "law", LAW), (503, {"error": "invalid_snapshot"})
            )
            self.assertEqual(snap.recover(self.root), self.old)
            self.assertEqual(request(port, "law", LAW)[0], 200)

    def test_simulated_notices_during_publication(self):
        when = datetime(2026, 1, 1, tzinfo=timezone.utc)

        def publish(i):
            name = f"test-{i}"
            notice = dict(
                HOUSE_MANAGE_NO=PF[0], PBLANC_NO=PF[1], HOUSE_NM=name, HSSPLY_ADRES=name
            )
            batch = snap.pf_response(
                dict(matchCount=1, data=[notice]), when + timedelta(seconds=i)
            )
            snap.publish(self.root, self.law, batch)

        publish(0)
        started = Event()
        finished = Event()
        with server(self.root) as port, ThreadPoolExecutor(1) as workers:

            def reader():
                seen = set()
                while True:
                    status, row = request(port, "pf", PF)
                    self.assertEqual(status, 200)
                    name = row["house_name"]
                    i = int(name.removeprefix("test-"))
                    self.assertEqual(row["supply_address"], name)
                    self.assertEqual(
                        datetime.fromisoformat(row["retrieved_at"]),
                        when + timedelta(seconds=i),
                    )
                    seen.add(i)
                    started.set()
                    if finished.is_set():
                        return seen

            task = workers.submit(reader)
            try:
                self.assertTrue(started.wait(5))
                for i in range(1, 9):
                    publish(i)
            finally:
                finished.set()
            seen = task.result(timeout=10)
            self.assertIn(0, seen)
            self.assertEqual(request(port, "pf", PF)[1]["house_name"], "test-8")
