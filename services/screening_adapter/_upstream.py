"""Load the merged, unchanged R2 engine; missing/tampered source fails closed.

The engine is executed from verified bytes, never from a second unverified read.
No vendored fallback exists. The cache is checked only after source verification.
"""
import hashlib
from pathlib import Path
import sys
from threading import RLock
from types import ModuleType

ENGINE_PATH = Path(__file__).resolve().parents[2] / "experiments/r2-screening-rules/screening.py"
EXPECTED_SHA256 = "9112029a20e1b9d712286ae72a564fda9a25c15de91912a4e609c07532e40397"
_LOCK = RLock()


def _load_verified(path):
    path = Path(path).resolve()
    try:
        source = path.read_bytes()
    except OSError:
        raise RuntimeError("r2_upstream_unavailable") from None
    if hashlib.sha256(source).hexdigest() != EXPECTED_SHA256:
        raise RuntimeError("r2_upstream_digest_mismatch")
    identity = hashlib.sha256(str(path).encode("utf-8")).hexdigest()
    module_name = "_screening_adapter_r2_" + identity + "_" + EXPECTED_SHA256
    with _LOCK:
        if module_name in sys.modules:
            return sys.modules[module_name]
        module = ModuleType(module_name)
        module.__file__ = str(path)
        module.__package__ = ""
        sys.modules[module_name] = module  # dataclass resolves its module here
        try:
            exec(compile(source, str(path), "exec"), module.__dict__)
        except Exception:
            sys.modules.pop(module_name, None)
            raise RuntimeError("r2_upstream_load_failed") from None
        return module


def load_engine():
    return _load_verified(ENGINE_PATH)
