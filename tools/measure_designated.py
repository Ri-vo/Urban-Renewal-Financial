"""Offline single-reader benchmark. Run from the repository root."""

import hashlib
import json
import math
from pathlib import Path
import platform
import subprocess
import sys
from statistics import mean, median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from services.data_adapter import designated_csv as csv_export
from services.data_adapter import designated_snapshot as snap
from tests.test_designated_server import LAW, request, server


def main():
    fixture = Path("experiments/r8-legal-api/fixtures/seoul_a_body.xml")
    law = snap.archived_law(
        fixture.read_bytes(),
        json.loads(fixture.with_suffix(".provenance.json").read_bytes()),
    )
    with TemporaryDirectory() as temp:
        root = Path(temp) / "snapshot"
        generation = snap.publish(root, law, snap.unavailable_pf())
        folder = root / generation
        exported = csv_export.run(root, Path(temp) / "export")
        csv_export.run(root, exported.parent, verify=True)
        files = {}
        for directory, manifest in [
            (folder, "manifest.json"),
            (exported, "csv_manifest.json"),
        ]:
            raw_manifest = (directory / manifest).read_bytes()
            entries = json.loads(raw_manifest)["files"]
            for entry in entries:
                raw = (directory / entry["path"]).read_bytes()
                assert (len(raw), hashlib.sha256(raw).hexdigest()) == (
                    entry["byte_length"],
                    entry["sha256"],
                )
                files[entry["path"]] = {
                    k: entry[k] for k in ("record_count", "byte_length", "sha256")
                }
            files[manifest] = dict(
                entries=len(entries),
                byte_length=len(raw_manifest),
                sha256=hashlib.sha256(raw_manifest).hexdigest(),
            )
        # A fresh interpreter measures its first validated read after imports.
        load_ms = float(
            subprocess.check_output(
                [
                    sys.executable,
                    "-c",
                    "from pathlib import Path; import sys; from time import perf_counter_ns; "
                    "from services.data_adapter.designated_snapshot import read_generation; "
                    "p = Path(sys.argv[1]); t = perf_counter_ns(); read_generation(p, p.name); "
                    "print((perf_counter_ns() - t) / 1e6)",
                    str(folder),
                ],
                env={},
                text=True,
            )
        )
        batches = {}
        with server(root) as port:
            start = perf_counter_ns()
            status, expected = request(port, "law", LAW)
            first_http_ms = (perf_counter_ns() - start) / 1e6
            assert status == 200 and expected["body_xml"] == law[0][0]["body_xml"]
            for count in (100, 1000):
                elapsed = []
                for _ in range(count):
                    start = perf_counter_ns()
                    result = request(port, "law", LAW)
                    elapsed.append((perf_counter_ns() - start) / 1e6)
                    assert result == (200, expected)
                batches[count] = dict(
                    mean=mean(elapsed),
                    median=median(elapsed),
                    p95=sorted(elapsed)[math.ceil(count * 0.95) - 1],
                )
        print(
            json.dumps(
                dict(
                    python=platform.python_version(),
                    platform=platform.platform(),
                    generation=generation,
                    load_ms=load_ms,
                    first_http_ms=first_http_ms,
                    batches_ms=batches,
                    files=files,
                ),
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
