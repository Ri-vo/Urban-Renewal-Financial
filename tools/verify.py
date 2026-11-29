"""Offline test command registry for the mandatory Python baseline.

Run from any cwd: python -m tools.verify list | core | <suite>.
No live retrieval, optional experiment imports, or product activation.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SUITES = {
    "compile": (("-m", "compileall", "-q", "."), None),
    "c1": (("-m", "unittest", "discover", "-s", "tools/c1_validation/tests", "-v"), None),
    "dev1": (("-m", "unittest", "discover", "-s", "urban-renewal-data/tests", "-v"), None),
    "r2": (("-m", "unittest", "discover", "-s", "tools/r2_validation/tests", "-v"), None),
    "r3": (("-m", "pytest", "tools/r3_validation/tests", "-q", "-p", "no:cacheprovider"), None),
    "root": (("-m", "pytest", "tests", "services/screening_adapter/tests", "services/v1_validation", "services/x1_consumer", "services/management", "services/source_geo", "-q", "-p", "no:cacheprovider"), None),
}
CORE = tuple(SUITES)
# The DEV1 contract workflow runs both suites as part of its offline replay.
CORE_WITHOUT_REPLAY_TESTS = tuple(suite for suite in CORE if suite not in ("c1", "dev1"))


def suite_commands(name: str):
    """Return immutable commands; never silently omit a mandatory suite."""
    if name == "core":
        return CORE
    if name == "core-without-replay-tests":
        return CORE_WITHOUT_REPLAY_TESTS
    if name in SUITES:
        return (name,)
    raise ValueError(f"unknown_suite:{name}")


def run(name: str) -> int:
    for suite in suite_commands(name):
        arguments, path = SUITES[suite]
        env = os.environ.copy()
        if path:
            previous = env.get("PYTHONPATH")
            env["PYTHONPATH"] = str(ROOT / path) + (os.pathsep + previous if previous else "")
        command = (sys.executable, *arguments)
        print(f"VERIFY {suite}: {' '.join(command)}", flush=True)
        outcome = subprocess.run(command, cwd=ROOT, env=env, check=False)
        if outcome.returncode:
            print(f"FAIL {suite}: exit {outcome.returncode}", flush=True)
            return outcome.returncode
        print(f"PASS {suite}", flush=True)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=("list", "core", "core-without-replay-tests", *SUITES))
    args = parser.parse_args()
    if args.suite == "list":
        for name in CORE:
            print(f"{name}: python {' '.join(SUITES[name][0])}")
        return 0
    return run(args.suite)


if __name__ == "__main__":
    raise SystemExit(main())
