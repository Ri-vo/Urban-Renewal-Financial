"""Descriptive district-month snapshot experiment; not an appraisal or PIT backtest."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experiments/r3-public-data-validation'))
from validation.review_market import items_from_body
from collect import MONTHS, REGIONS

def quantile(values, p):
    v = sorted(values)
    x = (len(v) - 1) * p
    lo = int(x)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (x - lo)

def analyze(folder):
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    if len({(x['params']['LAWD_CD'], x['params']['DEAL_YMD']) for x in manifest}) != 120:
        raise ValueError('incomplete coverage')
    groups = defaultdict(list)
    audit = Counter()
    counts = Counter()
    expected = {}
    durations = []
    for entry in manifest:
        p = entry['params']; district, month = p['LAWD_CD'], p['DEAL_YMD']
        k = (district, month)
        if entry['outcome'] not in ('success', 'empty'):
            raise ValueError('failed request')
        if k in expected and expected[k] != entry['total_count']:
            raise ValueError('changing total')
        expected[k] = entry['total_count']
        file = folder / entry['source']
        raw = file.read_bytes()
        if hashlib.sha256(raw).hexdigest() != entry['saved_sha256']:
            raise ValueError('capture hash mismatch')
        rows = items_from_body(raw)
        counts[k] += len(rows)
        durations.append((datetime.fromisoformat(entry['retrieved_at']) - datetime.fromisoformat(entry['requested_at'])).total_seconds())
        for row in rows:
            audit['raw'] += 1
            if row.get('cdealType') or row.get('cdealDay'):
                audit['cancelled'] += 1
                continue
            try:
                area = Decimal(row['excluUseAr'])
                amount = Decimal(row['dealAmount'].replace(',', '')) * 10000
                year = int(row['buildYear'])
                if area <= 0 or amount <= 0:
                    raise ValueError()
                d = datetime(int(row['dealYear']), int(row['dealMonth']), int(row['dealDay']))
                if d.strftime('%Y%m') != month or row['sggCd'] != district:
                    raise ValueError()
            except (ValueError, KeyError, ArithmeticError):
                audit['invalid'] += 1
                continue
            identity = (row.get('umdNm'), row.get('jibun'), row.get('aptNm'), row.get('buildYear'))
            if not all(identity):
                audit['missing_complex_key'] += 1
                continue
            groups[district].append((month, area, amount / area, year, identity, tuple(sorted(row.items()))))
    if counts != Counter(expected):
        raise ValueError('incomplete pagination')
    results = []
    stability = []
    for name, district in REGIONS.items():
        selected = {}
        for n in (6, 12, 24):
            for label, area_min, area_max, year_min in [('all_apartments', 0, 9999, 0), ('sensitivity_59_to_85_year_2000_plus', 59, 85, 2000)]:
                rows = [r for r in groups[district] if r[0] in MONTHS[-n:] and area_min <= r[1] <= area_max and r[3] >= year_min]
                if not rows:
                    continue
                complexes = defaultdict(list)
                for r in rows:
                    complexes[r[4]].append(float(r[2]))
                values = [float(r[2]) for r in rows]
                cm = [statistics.median(v) for v in complexes.values()]
                selected[(n, label)] = set(complexes)
                results.append(dict(case=name, months=n, filter=label, transactions=len(rows), complex_keys=len(complexes),
                                    transaction_median_krw_m2=round(statistics.median(values)),
                                    complex_median_krw_m2=round(statistics.median(cm)),
                                    q1_krw_m2=round(quantile(values, .25)), q3_krw_m2=round(quantile(values, .75)),
                                    identical_row_excess=len(rows)-len({r[5] for r in rows})))
        for label in ('all_apartments', 'sensitivity_59_to_85_year_2000_plus'):
            for first, second in ((6, 12), (12, 24), (6, 24)):
                a, b = selected.get((first, label), set()), selected.get((second, label), set())
                stability.append(dict(case=name, filter=label, windows=[first, second],
                                      intersection=len(a & b), union=len(a | b),
                                      complex_key_jaccard=round(len(a & b) / len(a | b), 4) if a | b else None))
    return {'scope': 'district snapshot; not site comparables; no historical availability guarantee',
            'periods': [MONTHS[0], MONTHS[-1]], 'requests': len(manifest), 'audit': dict(audit),
            'latency_seconds': {'median': statistics.median(durations), 'max': max(durations)}, 'results': results,
            'stability': stability}

if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('folder', type=Path); p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); a.output.write_text(json.dumps(analyze(a.folder), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
