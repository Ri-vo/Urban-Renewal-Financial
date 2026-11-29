"""Reproduce the existing development specs and checks from local source copies only."""

import argparse
import csv
import json
import os
import sys
import zipfile
from collections import Counter
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
TASKS = ('r10-b1', 'r10-b2', 'r10-c1', 'r10-c2', 'r10-c3', 'r10-c4', 'r15')
SOURCE_ENV = {
    'R10B1_RAW': 'r10b1_raw', 'R10B1_RAW_READONLY': 'r10b1_raw',
    'R10B2_RAW': 'r10b2_raw', 'R10B2_RAW_READONLY': 'r10b2_raw',
    'R10C_RAW': 'r10c_raw', 'R10C_RAW_READONLY': 'r10c_raw',
    'R10C34_RAW': 'r10c34_raw', 'R15_RAW': 'r15_raw',
}


def sources(data):
    os.environ.update({name: str(data / folder) for name, folder in SOURCE_ENV.items()})


def bridge(task):
    if task == 'r10-b1':
        import ledger
        import pipeline as p

        specs = p.SPECS
        expected = p.read_expected()
    else:
        import b2_ledger as ledger
        import b2_pipeline as p

        specs = p.DEV_SPECS
        expected = [r for r in p.read_expected() if r['split'] == 'dev']

    p.load_lines = lru_cache(maxsize=None)(p.load_lines)
    missing = {}
    available = []
    for spec in specs:
        src = spec[4]
        if src in missing:
            continue
        try:
            p.load_lines(src)
        except (FileNotFoundError, KeyError, OSError, zipfile.BadZipFile) as exc:
            missing[src] = str(exc)
            continue
        available.append(spec)

    if task == 'r10-b1':
        orig_specs = p.SPECS
        try:
            p.SPECS = available
            obs, errors = p.run_extraction()
        finally:
            p.SPECS = orig_specs
    else:
        obs, errors = p.run_extraction(available)

    def key(r):
        return tuple(r[k] for k in ('case_id', 'facility_id', 'field', 'as_of_date', 'source_file'))

    got = {key(r): r for r in obs}
    pairs = []
    for row in expected:
        rec = got.get(key(row))
        pairs.append({
            'id': row['value_id'], 'source_file': row['source_file'], 'expected_location': row['locator'],
            'location': rec['source_location'] if rec else None,
            'value': rec['value'] if rec else None,
            'value_match': bool(rec and p.same(row['value'], rec['value']) and row['unit'] == (rec['unit'] or '')),
            'location_match': bool(rec and row['locator'] == rec['source_location']),
            'status': 'measured' if rec else 'missing_source' if row['source_file'] in missing else 'missing_observation',
        })
    checks = ledger.checks(obs) if all(r['value_match'] and r['location_match'] for r in pairs) else 'not_measured'
    return pairs, {'missing_sources': missing, 'extraction_errors': errors, 'checks': checks}


def field_checks(task):
    checks = None
    with (HERE / task / 'expected_values.csv').open(encoding='utf-8', newline='') as fh:
        rows = list(csv.DictReader(fh))
    if task in ('r10-c1', 'r10-c2'):
        sys.path.insert(0, str(HERE / 'r10-c1'))
        import c1_extract as x
        import c1_text

        c1_text.load_lines = lru_cache(maxsize=None)(c1_text.load_lines)
        if task == 'r10-c1':
            import c1_pipeline as p

            def current_specs():
                return p.SPECS
        else:
            import c2_pipeline as p

            def current_specs():
                return {**p.SPECS, **p.SUPP_SPECS}
        specs = current_specs()
        rows = [r for r in rows if r['split'] in ('dev', 'dev_supp')]

        def replay(row):
            src_file, spec = specs[row['exp_id']]
            lines = c1_text.load_lines(src_file)[0]
            try:
                value, lineno = x.extract_spec(lines, spec)
                err = None
            except (ValueError, StopIteration, IndexError) as exc:
                value, lineno, err = None, None, type(exc).__name__ + ':' + str(exc)
            return (value, lineno, p.same(value, row['expected_value'], row['unit']),
                    lineno is not None and f'L{lineno}' == row['locator'], err)

    elif task in ('r10-c3', 'r10-c4'):
        sys.path.insert(0, str(HERE / 'r10-c3'))
        import c3_eval as e
        if task == 'r10-c3':
            import c3_checks
            from c3_specs import SPECS as specs

            checks = c3_checks.checks
        else:
            import c4_checks
            from c4_specs import SPECS as specs

            def checks(values):
                return {'events': c4_checks.refinancing_events(values), 'dedupe': c4_checks.dedupe(values)}

        rows = [r for r in rows if not r['row_key']]

        def replay(row):
            res, = e.run_specs([row], specs)
            return (res.get('got'), res.get('line'), res.get('value_match', False),
                    res.get('line_match', False), res.get('error'))

    else:
        import r15_apply as a
        import r15_checks
        from r15_specs import SPECS
        from r15_specs_supp import SUPP_SPECS

        specs = {**SPECS, **SUPP_SPECS}
        rows = [r for r in rows if r['split'] in ('dev', 'supplementary')]
        checks = r15_checks.run

        def replay(row):
            spec = specs[row['exp_id']]
            value = a.apply_spec(spec)
            return value, spec[1], a.norm(value, row['unit']) == a.norm(row['value'], row['unit']), (
                spec[0] == row['source_file'] and str(spec[1]) == row['line']), None

    pairs, values = [], {}
    for row in rows:
        exp_id = row['exp_id']
        src = row['source_file']
        res = {'id': exp_id, 'source_file': src, 'expected_location': row.get('locator') or int(row['line']),
               'split': row.get('split', 'dev'), 'value_match': False, 'location_match': False}
        if exp_id not in specs:
            pairs.append({**res, 'status': 'missing_spec'})
            continue
        try:
            value, line, good_value, good_location, error = replay(row)
        except (FileNotFoundError, KeyError) as exc:
            res.update(status='missing_source', error=str(exc))
        except (IndexError, ValueError, zipfile.BadZipFile) as exc:
            res.update(status='extraction_error', error=str(exc))
        else:
            good_location = good_location and specs[exp_id][0] == src
            res.update(value=value, location=line, value_match=good_value, location_match=good_location,
                       status='extraction_error' if error else 'measured', error=error)
            if good_value and good_location:
                values[exp_id] = value
        pairs.append(res)
    return pairs, {'checks': checks(values) if checks and all(r['value_match'] and r['location_match'] for r in pairs)
                   else 'not_measured'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task', choices=TASKS)
    parser.add_argument('--data', type=Path, default=HERE.parent / '_data')
    parser.add_argument('--details', action='store_true')
    args = parser.parse_args()
    sources(args.data.resolve(strict=True))
    sys.path.insert(0, str(HERE / args.task))
    rows, extra = bridge(args.task) if args.task.startswith('r10-b') else field_checks(args.task)
    summary = {'n': len(rows), 'values': sum(r['value_match'] for r in rows),
               'locations': sum(r['location_match'] for r in rows),
               'status': dict(Counter(r['status'] for r in rows))}
    result = {'task': args.task, 'summary': summary, **extra,
              'rows': rows if args.details else [r for r in rows if not (r['value_match'] and r['location_match'])]}
    print(json.dumps(result, ensure_ascii=False, indent=1, default=str))


if __name__ == '__main__':
    main()
