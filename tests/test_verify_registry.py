"""The test manifest is intentionally static and must never silently lose a gate."""
import unittest
from tools.verify import CORE, SUITES, suite_commands


class VerifyRegistryTests(unittest.TestCase):
    def test_core_covers_existing_python_ci_suites_in_order(self):
        self.assertEqual(CORE, ("compile", "c1", "dev1", "r2", "r3", "root"))
        self.assertEqual(tuple(SUITES), CORE)
        self.assertEqual(suite_commands("core"), CORE)

    def test_individual_suite_and_invalid_name(self):
        self.assertEqual(suite_commands("r2"), ("r2",))
        with self.assertRaisesRegex(ValueError, "unknown_suite"):
            suite_commands("missing")

    def test_core_includes_management_and_source_geo_contracts(self):
        args, _ = SUITES["root"]
        self.assertIn("services/management", args)
        self.assertIn("services/source_geo", args)

    def test_offline_registry_has_no_acquisition_commands(self):
        for args, _ in SUITES.values():
            joined = " ".join(args)
            self.assertNotIn("--live", joined)
            self.assertNotIn("--acquire", joined)
            self.assertNotIn("curl ", joined)


if __name__ == "__main__":
    unittest.main()
