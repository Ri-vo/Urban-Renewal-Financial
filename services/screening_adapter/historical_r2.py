"""Read the pinned historical R2 source without requiring its checkout."""
import hashlib
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
R2_COMMIT = "387627b7d129aa1888b5fde1982d8b65fa772a26"
R2_PATH = "experiments/r2-screening-rules/screening.py"
R2_SHA256 = "9112029a20e1b9d712286ae72a564fda9a25c15de91912a4e609c07532e40397"


def historical_r2_bytes():
    ref = f"{R2_COMMIT}:{R2_PATH}"
    try:
        result = subprocess.run(["git", "-C", str(ROOT), "show", ref],
                                capture_output=True, check=False)
    except OSError as exc:
        raise RuntimeError(f"Historical Git blob unavailable: {ref}: {exc}") from exc
    if result.returncode:
        raise RuntimeError(f"Historical Git blob unavailable: {ref}: "
                           f"{result.stderr.decode(errors='replace').strip()}")
    if hashlib.sha256(result.stdout).hexdigest() != R2_SHA256:
        raise RuntimeError(f"Historical Git blob digest mismatch: {ref}")
    return result.stdout
