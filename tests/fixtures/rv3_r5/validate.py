"""R5 source-lock and join checks used by RV3; scenario-only historical evidence."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
C1_FILE = 'tools/c1_validation/fixtures/gocheok_notice.json'
C1_COMMIT = '0442c66851233c1e8ffe16c9a95d77825525616d'
C1_HISTORICAL_INPUTS = {
    'experiments/c1-quantity-validation/fixtures/gocheok_notice.json': C1_FILE,
    'experiments/c1-quantity-validation/quantity.py': 'domain/quantity/c1_engine.py',
}
DATA_FILE = 'urban-renewal-data/data/gocheok4_dataset.json'

def read(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def file_hash(path):
    # Git text snapshots are normalized to LF, preserving cross-platform replay.
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def check_sources():
    lock = json.loads((HERE / 'source_lock.json').read_text(encoding='utf-8'))
    for path, expected in lock['normalized_text_sha256'].items():
        if path in C1_HISTORICAL_INPUTS:
            ref = f'{C1_COMMIT}:{path}'
            result = subprocess.run(['git', '-C', str(ROOT), 'show', ref],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if result.returncode:
                raise RuntimeError(f'Historical Git blob unavailable: {ref}; '
                                   f'{result.stderr.decode("utf-8", errors="replace").strip()}')
            historical_hash = hashlib.sha256(result.stdout.replace(b'\r\n', b'\n')).hexdigest()
            if historical_hash != expected:
                raise ValueError('source_snapshot_changed:' + path)
            active_path = C1_HISTORICAL_INPUTS[path]
            # An active runtime that evolved after 0442c66 is pinned separately, once its
            # historical outputs are shown unchanged (see active_runtime_basis, #354).
            if file_hash(ROOT / active_path) != lock.get('active_runtime_sha256', {}).get(active_path, expected):
                raise ValueError('source_snapshot_changed:' + active_path)
        elif path.startswith('experiments/r3-public-data-validation/'):
            ref = f'a5cc4342dd945d9ad48c101812723eb90790516f:{path}'
            result = subprocess.run(['git', '-C', str(ROOT), 'show', ref], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if result.returncode:
                raise RuntimeError(f'Historical Git blob unavailable: {ref}; ' + result.stderr.decode('utf-8', errors='replace').strip())
            if hashlib.sha256(result.stdout.replace(b'\r\n', b'\n')).hexdigest() != expected:
                raise ValueError('source_snapshot_changed:' + path)
        elif file_hash(ROOT / path) != expected:
            raise ValueError('source_snapshot_changed:' + path)
    notice, data = read(C1_FILE), read(DATA_FILE)
    left = Counter((r['type_id'], r['units'], r['price_krw']) for r in notice['price_rows'])
    right = Counter((r['notice_type'], r['units'], r['unit_price_krw']) for r in data['prices'])
    if left != right or sum(r['units'] for r in notice['price_rows']) != 576:
        raise ValueError('price_rows_or_units_mismatch')
    if sum(r['units'] * r['price_krw'] for r in notice['price_rows']) != 584993500000:
        raise ValueError('notice_total_mismatch')
    return lock


def eligible(source, target):
    # Bounded research decision, not a new public consumer adapter.
    if (source, target) not in {('S01.initial_general_sale_price', 'scenario.price_rows'),
                               ('S01.initial_payment_calendar', 'scenario.receipt_weights')}:
        raise ValueError('invalid_source_to_model_join:' + source + '->' + target)
    return 'partial_derived_scenario_only'
