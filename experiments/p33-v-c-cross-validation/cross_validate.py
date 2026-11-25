"""Compare frozen 17-point lattices using DEV1 and independent closing-cash identities."""
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from domain.finance.dev1_model import binding, calculate

A = '25900409a9a1ed28dc59fc1d1ef0badd836a13f7'
B = '70b3aff46e70ddc9d1b4f1563a4348b653b001fe'
DATA = 'cb7f651d95f76df7aeb93ae1788664498639fc50'
DATA_DIR = 'experiments/p33-data-acquisition/'
B_DIR = 'experiments/p33-v-b-independent-oracle/'


def blob(commit, path):
    return subprocess.check_output(['git', 'show', f'{commit}:{path}'], cwd=ROOT)


def half_up(n, d):
    return (2*n+d)//(2*d)


def independent(site, axis, value, area):
    if site == 'gocheok4':
        sale, cost, rate = 584_993_500_000, 300_000_000_000, 500
        if axis == 'sale':
            sale += value - 957_700_000
        elif axis == 'cost':
            cost = int(Decimal(value) * area)
        else:
            rate = value
        return sale - cost - 39 * half_up(30_000_000_000 * rate, 120_000)
    sale_delta = (value - 10_000_000) * 100 if axis == 'sale' else 0
    cost_delta = int(Decimal(value - 20_000) * area) if axis == 'cost' else 0
    rate = value if axis == 'rate' else 1200
    interest = half_up(300_000_000 * rate, 120_000) + half_up(200_000_000 * rate, 120_000)
    return 197_000_000 + sale_delta - cost_delta - interest


def main():
    manifest = json.loads(blob(DATA, DATA_DIR + 'source_manifest.json'))
    for name, expected in manifest['fixtures_lf_sha256'].items():
        raw = blob(DATA, DATA_DIR + 'fixtures/' + name).replace(b'\r\n', b'\n')
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError('fixture hash mismatch: ' + name)
    frozen = blob(B, B_DIR + 'frozen.json').replace(b'\r\n', b'\n')
    assert hashlib.sha256(frozen).hexdigest() == 'a460683f5ebbd01ae60861cbb891180854ab047381f7a4096cf323e97c3e70b7'
    a_source = blob(A, 'experiments/p33-v-a-inverse-search/search.py')
    namespace = {}
    exec(compile(a_source, 'frozen-v-a-search', 'exec'), namespace)
    configs = [('gocheok4', 280_118_500_000, (957_700_000, 3_000_000, 500)),
               ('sindang10', 192_000_000, (10_000_000, 20_000, 1200))]
    rows, boundaries = [], []
    for site, target, centers in configs:
        request = json.loads(blob(DATA, DATA_DIR + f'fixtures/{site}.scenario.v1.json'))
        initial = calculate(request, binding(request))
        area = initial['quantity']['values']['construction_basis_area_m2']
        if area is None or area <= 0 or area != area.to_integral_value():
            raise ValueError('unsupported construction area')
        for axis, center in zip(('sale', 'cost', 'rate'), centers):
            records = {}
            def evaluate(x, fresh=False):
                r = deepcopy(request)
                if axis == 'sale':
                    r['scenario']['price_rows'][0]['price_krw'] = x
                elif axis == 'cost':
                    r['scenario']['construction_rate_krw_m2'] = str(x)
                else:
                    r['finance']['loan']['annual_rate_bps']['value'] = x
                token = binding(r)
                out = calculate(r, token)
                y = out.get('closing_cash')
                expected = independent(site, axis, x, area)
                item = dict(site=site, axis=axis, input=x, construction_area_m2=str(area),
                    direct_cost_krw=int((Decimal(str(r['scenario']['construction_rate_krw_m2'])) * area).quantize(Decimal('1'),rounding=ROUND_HALF_UP)),
                    target=target, actual=y, expected=expected, residual=None if y is None else abs(y-expected),
                    state='UNKNOWN' if y is None else ('feasible' if y >= target else 'infeasible'),
                    expected_state='feasible' if expected >= target else 'infeasible',
                    input_hash=token['input_hash'], binding=json.dumps(token, sort_keys=True),
                    error=out.get('reason', '') if y is None else '')
                if not fresh:
                    records[x] = item
                return y
            scan = namespace['scan'](evaluate, center-8, center+8, 17, target)
            for x in sorted(records):
                rows.append(records[x])
            feasible = [x for x in sorted(records) if records[x]['state'] == 'feasible']
            choice = (min(feasible) if axis == 'sale' else max(feasible)) if feasible else None
            verified = evaluate(choice, fresh=True) if choice is not None else None
            bis = namespace['bisect'](evaluate, center-8, center+8, target)
            boundaries.append(dict(site=site, axis=axis, candidate=choice, verified=verified,
                                   oracle_candidate=(min if axis == 'sale' else max)(
                                   [x for x in records if records[x]['expected_state'] == 'feasible'], default=None),
                                   v_a_bisect=bis, scan_transitions=scan['transitions']))
    with (HERE/'points.csv').open('w', newline='', encoding='utf8') as f:
        w=csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    (HERE/'boundaries.json').write_text(json.dumps(boundaries, indent=2, ensure_ascii=False)+'\n', encoding='utf8')
    print('points',len(rows),'mismatches',sum(r['residual'] != 0 for r in rows))
    print(json.dumps(boundaries, ensure_ascii=False))


if __name__ == '__main__':
    main()
