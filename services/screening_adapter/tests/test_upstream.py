from dataclasses import asdict, is_dataclass
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from services.screening_adapter import service
from services.screening_adapter._upstream import ENGINE_PATH, EXPECTED_SHA256, _load_verified, load_engine


class UpstreamTests(unittest.TestCase):
    def test_main_source_actual_engine_is_used(self):
        engine = load_engine()
        self.assertEqual(Path(engine.__file__), ENGINE_PATH)
        self.assertIs(service.evaluate, engine.evaluate)
        self.assertIs(service.from_payload, engine.from_payload)
        case = json.loads((Path(__file__).resolve().parents[1] / "fixtures/synthetic.json").read_text(encoding="utf-8"))
        rule, data = engine.from_payload(case)
        self.assertTrue(is_dataclass(data))
        self.assertEqual(asdict(engine.evaluate(rule, data, allow_synthetic=True))["outcome"], "precheck_pass")

    def test_original_engine_and_fixture_pin_match_merged_main(self):
        self.assertEqual(hashlib.sha256(ENGINE_PATH.read_bytes()).hexdigest(), EXPECTED_SHA256)
        fixture = Path(__file__).resolve().parents[1] / "fixtures/gocheok4.json"
        self.assertEqual(hashlib.sha256(fixture.read_bytes()).hexdigest(), "4778c4a61567c2381f43c5b7a3911c21a0030b17539a8c3d8cd5311dbb0452bd")
        self.assertEqual(ENGINE_PATH.parts[-3:], ("domain", "screening", "r2_engine.py"))
        archived = Path(__file__).resolve().parents[3] / "experiments/r2-screening-rules/screening.py"
        self.assertEqual(ENGINE_PATH.read_bytes(), archived.read_bytes())

    def test_missing_source_has_no_fallback(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            with self.assertRaisesRegex(RuntimeError, "^r2_upstream_unavailable$"):
                _load_verified(Path(directory) / "missing.py")

    def test_tampering_rejected_even_when_verified_module_is_cached(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            path = Path(directory) / "screening.py"
            path.write_bytes(ENGINE_PATH.read_bytes())
            original = _load_verified(path)
            self.assertIs(_load_verified(path), original)
            path.write_bytes(path.read_bytes() + b"\n# changed\n")
            with self.assertRaisesRegex(RuntimeError, "^r2_upstream_digest_mismatch$"):
                _load_verified(path)

    def test_cache_preserves_dataclass_identity(self):
        first, second = load_engine(), load_engine()
        self.assertIs(first, second)
        self.assertIs(first.ScreeningInput, second.ScreeningInput)
        self.assertIs(first.RuleDefinition, second.RuleDefinition)
