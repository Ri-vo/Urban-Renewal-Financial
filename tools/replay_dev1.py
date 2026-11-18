"""One offline command for source exports, C1/DEV1 tests and integration replay."""
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT/'urban-renewal-data'


DEV1_TESTS = ['-m', 'unittest', 'discover', '-s', 'urban-renewal-data/tests', '-v']


def main():
    for name in ('derived', 'validation', 'notes'):
        (DATA/name).mkdir(exist_ok=True)
    commands = [
        ['-m', 'compileall', '-q', 'urban-renewal-data/scripts', 'tools/c1_validation'],
        ['-m', 'tools.c1_validation.run_validation'],
        DEV1_TESTS,
        ['urban-renewal-data/scripts/validate_and_export.py'],
        ['urban-renewal-data/scripts/validate_contractor_disclosures.py'],
        ['urban-renewal-data/scripts/build_gocheok_scenarios.py'],
        ['urban-renewal-data/scripts/run_integration.py'],
    ]
    checks = []
    for args in commands:
        env = os.environ.copy()
        env.pop('DEV1_REPLAY_COMPARISON', None)
        if args == ['urban-renewal-data/scripts/run_integration.py']:
            env['DEV1_REPLAY_COMPARISON'] = str(DATA/'derived/scenarios/comparison.json')
        completed = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, env=env)
        if args == DEV1_TESTS:
            (DATA/'validation/dev1-tests.txt').write_bytes(completed.stdout + completed.stderr)
        command = 'python ' + ' '.join(args)
        checks.append({'command': command, 'returncode': completed.returncode})
        print(('PASS ' if completed.returncode == 0 else 'FAIL ') + command, flush=True)
        if completed.returncode:
            sys.stdout.buffer.write(completed.stdout)
            sys.stderr.buffer.write(completed.stderr)
            raise SystemExit(completed.returncode)
    report = {'status': 'passed', 'offline_only': True, 'checks': checks,
              'limitations': 'Candidate integration; not X1 adoption, independent V1 signoff or full project PF validation'}
    (DATA/'validation/pipeline.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print('Outputs: urban-renewal-data/derived/integration/results.json and derived/scenarios/comparison.json')


if __name__ == '__main__':
    main()
