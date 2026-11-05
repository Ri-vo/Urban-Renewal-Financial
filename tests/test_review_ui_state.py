"""Run browser-state boundary tests through root discovery without changing shared CI."""
from pathlib import Path
import shutil
import subprocess
import unittest


class ReviewStateTests(unittest.TestCase):
    def test_node_state_contract_and_app_syntax(self):
        node=shutil.which('node')
        self.assertIsNotNone(node,'Node22+ is required for UI state validation')
        root=Path(__file__).resolve().parents[1]
        for args in [('--check','services/review_ui/app.js'),
                     ('--test','services/review_ui/state.test.cjs')]:
            result=subprocess.run([node,*args],cwd=root,capture_output=True,text=True,encoding='utf-8',timeout=30)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
