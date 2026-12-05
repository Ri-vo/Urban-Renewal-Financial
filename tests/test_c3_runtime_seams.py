"""C3 extraction preflight: production dependencies must not silently disappear.

These tests are runtime seam checks, not PF, cadastral, or legal verification.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from domain.finance import dev1_model
from domain.quantity import c1_engine
from services.screening_adapter import _upstream
from services.screening_adapter.historical_r2 import historical_r2_bytes
from services.x1_consumer import session as x1_session
from services.x1_consumer.finance_input import convert_legacy_request

ROOT = Path(__file__).resolve().parents[1]


class RuntimeSeamTests(unittest.TestCase):
    def test_r2_exact_bytes_and_fail_closed_loader(self):
        path = ROOT / "domain/screening/r2_engine.py"
        self.assertEqual(_upstream.ENGINE_PATH.resolve(), path.resolve())
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), _upstream.EXPECTED_SHA256)
        self.assertEqual(Path(_upstream.load_engine().__file__).resolve(), path.resolve())
        self.assertEqual(path.read_bytes(), historical_r2_bytes())

    def test_c1_loaded_by_finance_bridge_is_the_repository_engine(self):
        path = ROOT / "domain/quantity/c1_engine.py"
        self.assertEqual(Path(c1_engine.__file__).resolve(), path.resolve())
        self.assertIs(x1_session.model_calculate_fresh, dev1_model.calculate_fresh)
        self.assertIs(x1_session.model_binding, dev1_model.binding)
        self.assertIs(dev1_model.c1, c1_engine)
        commit = "0442c66851233c1e8ffe16c9a95d77825525616d"
        historical_path = "experiments/c1-quantity-validation/quantity.py"
        result = subprocess.run(["git", "-C", str(ROOT), "show", f"{commit}:{historical_path}"],
                                capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, f"Historical Git blob unavailable: {commit}:{historical_path}; "
                         f"{result.stderr.decode(errors='replace').strip()}")
        self.assertEqual(path.read_bytes().replace(b"\r\n", b"\n"),
                         result.stdout.replace(b"\r\n", b"\n"))

    def test_runtime_import_preserves_sys_path(self):
        subprocess.run(
            [sys.executable, "-c", "import sys; before = sys.path[:]; "
             "import services.x1_consumer.session; "
             "assert sys.path == before; assert 'dev1_model' not in sys.modules"],
            cwd=ROOT, check=True, capture_output=True, text=True,
        )

    def test_legacy_dev1_cli_matches_package(self):
        fixtures = ROOT / "urban-renewal-data/fixtures/dev1"
        cli = ROOT / "urban-renewal-data/scripts/run_dev1.py"
        with TemporaryDirectory() as directory:
            output = Path(directory) / "result.json"
            cases = (
                ("synthetic_financed.json", None, "calculated"),
                # unknown_cost.json's unknown field is in removed legacy budget.costs.tax; after conversion it is calculated.
                ("unknown_cost.json", None, "calculated"),
                ("zero_debt.json", None, "calculated"),
                ("zero_debt.json", "expected_binding.json", "stale"),
            )
            for name, binding_file, status in cases:
                with self.subTest(fixture=name, binding=binding_file):
                    fixture = fixtures / name
                    request = convert_legacy_request(json.loads(fixture.read_text(encoding="utf-8")))
                    converted_fixture = Path(directory) / name
                    converted_fixture.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
                    command = [sys.executable, str(cli), str(converted_fixture), "--output", str(output)]
                    expected = dev1_model.binding(request)
                    if binding_file:
                        binding_path = fixtures / binding_file
                        expected = json.loads(binding_path.read_text(encoding="utf-8"))
                        command.extend(["--expected", str(binding_path)])
                    result = subprocess.run(command, cwd=directory, check=True, capture_output=True, text=True)
                    packaged = dev1_model.calculate(request, expected)
                    self.assertEqual(result.stdout.strip(), status)
                    self.assertEqual(json.loads(output.read_text(encoding="utf-8")),
                                     json.loads(json.dumps(packaged, default=str)))

    def test_x1_rejects_undeclared_finance_semantics(self):
        request = convert_legacy_request(json.loads((ROOT / "urban-renewal-data/fixtures/dev1/synthetic_financed.json").read_text(encoding="utf-8")))
        # Raw DEV1 consumes this fixture, but X1 must not promote its unclassified
        # revenue/cost inputs into a current product result.
        self.assertNotIn("semantic_scope", request)
        token = x1_session.binding(request)
        response = x1_session.calculate(request, token)
        self.assertEqual(response["status"], "blocked_missing_inputs")
        self.assertEqual(response["reason"], "semantic_classification_required")
        self.assertIsNone(response["economics"])
        self.assertIsNone(response["periods"])


if __name__ == "__main__":
    unittest.main()
