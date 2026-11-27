"""spec 적용기와 정답 대조기."""
import csv
import re
from decimal import Decimal
from pathlib import Path

import r15_extract as E
import r15_text as T

HERE = Path(__file__).resolve().parent


def apply_spec(spec):
    src, ln, kind, args = spec
    text = T.line(src, ln)
    if kind == 'cell':
        idx, scale = args
        v = E.parse_number(E.cells(text)[idx])
        return None if v is None else v * scale
    if kind == 'cellx':
        idx, div = args
        v = E.parse_number(E.cells(text)[idx])
        if v is None:
            return None
        if v % div:
            raise ValueError(f'{src}#L{ln}: {v} not divisible by {div}')
        return v // div
    if kind == 'date':
        return E.to_iso(E.cells(text)[args[0]])
    if kind in ('rx', 'rx2'):
        m = re.search(args[0], text)
        if not m:
            return None
        if kind == 'rx2':
            return E.parse_number(m.group(args[1])) * args[2]
        conv = args[1]
        g = m.group(1)
        if conv == 'text':
            return g
        if conv == 'date':
            return E.to_iso(g)
        return E.parse_number(g) * args[2]
    if kind == 'sum_after_date':
        last, offset = args
        total = 0
        for n in range(ln, last + 1):
            c = E.cells(T.line(src, n))
            di = next(i for i, x in enumerate(c) if E.to_iso(x))
            total += E.parse_number(c[di + offset])
        return total
    raise ValueError(kind)


def load_expected(split=None):
    with open(HERE / 'expected_values.csv', encoding='utf-8', newline='') as fh:
        rows = list(csv.DictReader(fh))
    return [r for r in rows if split is None or r['split'] == split]


def norm(value, unit):
    if value in (None, ''):
        return None
    if unit in ('date', 'text'):
        return str(value)
    return Decimal(str(value))


def compare(expected_rows, specs):
    out = []
    for r in expected_rows:
        spec = specs.get(r['exp_id'])
        if spec is None:
            out.append({'exp_id': r['exp_id'], 'status': 'no_spec'})
            continue
        got = apply_spec(spec)
        exp_v = norm(r['value'], r['unit'])
        got_v = norm(got, r['unit'])
        out.append({'exp_id': r['exp_id'], 'expected': None if exp_v is None else str(exp_v),
                    'observed': None if got_v is None else str(got_v),
                    'value_match': exp_v == got_v,
                    'location_match': (spec[0] == r['source_file'] and str(spec[1]) == r['line'])})
    return out
