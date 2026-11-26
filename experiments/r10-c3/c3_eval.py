"""정답표 대조(dev spec·일반 규칙·holdout). C3·C4가 함께 쓴다. 정답은 비교할 때만 읽는다."""
import csv
import re
from pathlib import Path

from c3_extract import extract_spec, norm, parse_cell, parse_pf_tables, row_key
from c3_text import load_lines

_CACHE = {}


def lines_of(source_file):
    if source_file not in _CACHE:
        _CACHE[source_file] = load_lines(source_file)
    return _CACHE[source_file]


def read_expected(path):
    with open(path, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def typed(value, kind):
    if value is None:
        return None
    if kind == 'int':
        return int(value)
    return str(value)


def same(expected, got, kind):
    if got is None:
        return False
    if kind == 'text':
        return norm(str(expected)) == norm(str(got))
    if kind == 'text_prefix':
        return norm(str(got)).startswith(norm(str(expected)))
    return typed(expected, kind) == typed(got, kind)


def run_specs(expected_rows, specs):
    """dev spec 재현: 값·줄 위치를 정답과 비교."""
    out = []
    for row in expected_rows:
        exp_id = row['exp_id']
        if exp_id not in specs:
            out.append({'exp_id': exp_id, 'status': 'no_spec'})
            continue
        source, spec = specs[exp_id]
        lines, _, _ = lines_of(source)
        try:
            got, lineno = extract_spec(lines, spec)
        except (ValueError, IndexError, AttributeError) as exc:
            out.append({'exp_id': exp_id, 'status': 'extract_error', 'error': type(exc).__name__ + ':' + str(exc)})
            continue
        kind = row['value_type']
        value_ok = same(row['value'], got, kind)
        out.append({'exp_id': exp_id, 'status': 'ok' if value_ok and lineno == int(row['line']) else 'diff',
                    'value_match': value_ok, 'line_match': lineno == int(row['line']), 'got': got, 'line': lineno,
                    'expected': row['value'], 'expected_line': int(row['line'])})
    return out


def generic_value(rec, key, kind):
    raw = rec['fields'].get(key)
    if raw is None:
        return None
    if kind == 'int':
        try:
            return parse_cell(raw, 'int')
        except ValueError:
            return None
    if kind == 'date':
        return parse_cell(raw, 'date')
    return raw


def run_generic_dev(expected_rows, field_map, borrower_hint):
    """일반 규칙(이름 없는 표 파서)을 dev 공시에 돌려, 표준 표에서 나온 정답 필드와 비교한다."""
    out = []
    for row in expected_rows:
        key = field_map.get(row['field'])
        hint = borrower_hint.get(row['facility_id'])
        if not key or not hint:
            continue
        lines, _, _ = lines_of(row['source_file'])
        parsed = parse_pf_tables(lines)
        line = int(row['line'])
        cands = [r for r in parsed['records'] if r['field_lines'].get(key) == line and hint in norm(r['fields'].get('borrower'))]
        if not cands:
            out.append({'exp_id': row['exp_id'], 'status': 'not_parsed', 'field': key})
            continue
        kind = 'text_prefix' if key == 'early_redemption' else row['value_type']
        got = generic_value(cands[0], key, 'text' if kind == 'text_prefix' else kind)
        out.append({'exp_id': row['exp_id'], 'status': 'ok' if same(row['value'], got, kind) else 'diff',
                    'field': key, 'got': got, 'expected': row['value']})
    return out


def score_holdout(expected_rows, records):
    """holdout: 등록부에 고정한 행 키(채무자+대출기간)로 맞춘다. 당기(current) 레코드만."""
    by_key = {}
    for rec in records:
        if rec['period'] != 'current':
            continue
        by_key.setdefault(row_key(rec['fields']), []).append(rec)
    out = []
    order = {}
    for row in expected_rows:
        k = row['row_key']
        idx = order.get((k, row['field']), 0)
        order[(k, row['field'])] = idx + 1
        recs = by_key.get(k, [])
        if idx >= len(recs):
            out.append({'exp_id': row['exp_id'], 'status': 'row_not_found', 'field': row['field'], 'row_key': k})
            continue
        rec = recs[idx]
        kind = row['value_type']
        if kind == 'presence':
            raw = (rec['fields'].get(row['field']) or '').strip()
            got = 'none' if raw in ('', '-') or re.search(r'조기상환\s*조항\s*없음|해당\s*없음', raw) else 'present'
            ok = got == row['value']
        else:
            got = generic_value(rec, row['field'], kind)
            if kind == 'int' and row['value'] == '':
                ok = got is None
            else:
                ok = same(row['value'], got, kind) if row['value'] != '' else (got in (None, ''))
        out.append({'exp_id': row['exp_id'], 'status': 'ok' if ok else 'diff', 'field': row['field'],
                    'got': got, 'expected': row['value'], 'line': rec['field_lines'].get(row['field'])})
    return out


def summarize(results):
    total = len(results)
    ok = sum(1 for r in results if r.get('status') == 'ok')
    return {'n': total, 'ok': ok, 'accuracy': round(ok / total, 4) if total else 'not_measured'}


def project_root():
    return Path(__file__).resolve().parent
