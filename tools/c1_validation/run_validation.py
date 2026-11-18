"""Reproduce test logs, independent checks, outputs and input/code hashes."""
from copy import deepcopy
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import platform
import subprocess
import unittest

from .independent_check import check_grid
from domain.quantity.c1_engine import calculate, mock_finance, MODEL

ROOT = Path(__file__).resolve().parent


def load(name):
    return json.loads((ROOT/'fixtures'/f'{name}.json').read_text(encoding='utf-8-sig'))


def main():
    reports = ROOT.parents[1]/'urban-renewal-data/validation/c1'
    reports.mkdir(parents=True, exist_ok=True)
    log = io.StringIO()
    tests = unittest.defaultTestLoader.discover(str(ROOT/'tests'))
    result = unittest.TextTestRunner(stream=log, verbosity=2).run(tests)
    (reports/'test_results.txt').write_text(log.getvalue(), encoding='utf-8')
    if not result.wasSuccessful():
        print(log.getvalue())
        raise SystemExit(1)
    a = load('synthetic_a')
    checks = check_grid(a['plan'], a['scenario'], calculate, mock_finance)
    b = deepcopy(a)
    b['plan']['version'] = b['scenario']['plan_version'] = 2
    b['plan']['products'][0]['units'] = b['scenario']['price_rows'][0]['units'] = 110
    b['plan']['areas']['below_grade_gfa_m2'] = '9000'
    cases = {}
    for name, data in [('synthetic_a', a), ('synthetic_b', b)]:
        q = calculate(data['plan'])
        cases[name] = {'quantity': q, 'mock_finance': mock_finance(q, data['scenario'])}
    real = load('gocheok_notice')
    q = calculate(real['plan'])
    scenario = deepcopy(a['scenario'])
    scenario.update(site_id=q['site_id'], plan_id=q['plan_id'], price_rows=real['price_rows'],
                    commercial_price_krw_m2=None, construction_rate_krw_m2=None,
                    periods=None, receipt_weights=None, payment_weights=None, opening_cash_krw=None)
    cases['gocheok_notice_documented_transcription'] = {'quantity': q, 'mock_finance': mock_finance(q, scenario)}
    cases['gocheok_permit_separate_version'] = {'quantity': calculate(load('gocheok_permit')['plan'])}
    hashes = {str(p.relative_to(ROOT)).replace('\\', '/'): hashlib.sha256(p.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
              for p in sorted(ROOT.rglob('*')) if p.is_file() and '__pycache__' not in p.parts
              and not set(p.relative_to(ROOT).parts) & {'reports', '.runs'}}
    engine = ROOT.parents[1] / 'domain/quantity/c1_engine.py'
    hashes['domain/quantity/c1_engine.py'] = hashlib.sha256(
        engine.read_bytes().replace(b'\r\n', b'\n')).hexdigest()
    upstream = '0442c66851233c1e8ffe16c9a95d77825525616d'
    historical_paths = ('.gitignore', 'CONTRACT.md', 'README.md',
        'evidence/c1_task_before_update.json', 'evidence/sources.json',
        'fixtures/gocheok_notice.json', 'fixtures/gocheok_permit.json',
        'fixtures/synthetic_a.json', 'independent_check.py', 'quantity.py',
        'run_validation.py', 'tests/test_contract.py')
    historical = {}
    for path in historical_paths:
        ref = f'{upstream}:experiments/c1-quantity-validation/{path}'
        blob_result = subprocess.run(['git', '-C', str(ROOT.parents[1]), 'show', ref],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if blob_result.returncode:
            raise RuntimeError(f'Historical Git blob unavailable: {ref}; '
                               f'{blob_result.stderr.decode("utf-8", errors="replace").strip()}')
        historical[path] = hashlib.sha256(blob_result.stdout.replace(b'\r\n', b'\n')).hexdigest()
    summary = {'model_version': MODEL, 'python': platform.python_version(),
               'test_count': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
               'independent_integer_grid_count': len(checks), 'independent_integer_grid': checks,
               'cases': cases, 'hash_convention': 'SHA-256 of text bytes normalized to LF, matching Git text blobs',
               'input_and_code_sha256': hashes,
               'historical_commit': upstream,
               'historical_input_and_code_sha256': historical,
               'disposition': 'PARTIAL: mock validated; production DEV1/X1/DEV2 integration absent'}
    def serialize(value):
        if isinstance(value, Decimal):
            return str(value)
        raise TypeError(type(value).__name__)
    (reports/'results.json').write_text(json.dumps(summary, indent=2, default=serialize)+'\n', encoding='utf-8')
    print(f'{result.testsRun} tests passed; {len(checks)} independent integer grid cases passed.')
    print('C1 remains incomplete: actual production Finance/UI integration is unavailable.')


if __name__ == '__main__':
    main()
