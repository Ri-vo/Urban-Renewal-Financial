"""Replay reuse retains independent scenario checks and rejects changed inputs."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import run_integration as integration


class ReplayReuseTests(unittest.TestCase):
    def test_summaries_are_reused_only_with_matching_sources(self):
        sources = ('scenarios/gocheok4_sensitivity_assumptions.json',
                   'data/gocheok4_dataset.json', 'data/refinancing_guidelines_202509.json')
        a = integration.load(ROOT / sources[0])
        summaries = [{'case_id': case['id'], 'sentinel': index}
                     for index, case in enumerate(a['cases'])]
        hashes = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in sources}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'comparison.json'
            path.write_text(json.dumps({'cases': summaries, 'input_sha256': hashes}), encoding='utf-8')
            with patch.dict(os.environ, {'DEV1_REPLAY_COMPARISON': str(path)}):
                with patch.object(integration, 'build', side_effect=AssertionError('unexpected rebuild')):
                    result = integration.cases()
                self.assertEqual(result['gocheok_partial_sensitivities'], summaries)
                hashes[sources[0]] = 'changed'
                path.write_text(json.dumps({'cases': summaries, 'input_sha256': hashes}), encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'scenario_replay_inputs_mismatch'):
                    integration.cases()


if __name__ == '__main__':
    unittest.main()
