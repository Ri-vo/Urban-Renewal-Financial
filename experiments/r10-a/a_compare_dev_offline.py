"""Compare v1/v2/v3 against supplied development originals only."""
import argparse
import calendar
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from offline_source import DATA, XML_MEMBER, read_csv, read_source  # noqa: E402
import a_eval_v3  # noqa: E402
import a_grid  # noqa: E402
import a_parse  # noqa: E402
import a_parse_v2  # noqa: E402
import a_parse_v3  # noqa: E402

PARSERS = (a_parse, a_parse_v2, a_parse_v3)
STATUSES = ('ok', 'blocked', 'wrong_auto', 'wrong_blocked', 'row_not_found')
# Confirmed supplementary development material, not selected by globbing ZIPs.
SUPPLEMENT = {
    '20230306800845': '대우건설 채무보증결정',
    '20230320801125': '대우건설 채무보증결정',
    '20230320801149': '대우건설 채무보증결정',
    '20230330802013': '대우건설 채무보증결정',
    '20260813001577': 'HL D&I 반기보고서 (2026.06)',
}


def _report_date(report_name):
    match = re.search(r'\((\d{4})\.(\d{2})\)', report_name)
    if match is None:
        return None
    year, month = map(int, match.groups())
    return f'{year:04d}-{month:02d}-{calendar.monthrange(year, month)[1]:02d}'


def development_inputs():
    cases = defaultdict(list)
    for name in ('expected_dev_import.csv', 'expected_dev_manual.csv'):
        for answer in read_csv(HERE / name):
            if answer['split'] != 'dev':
                raise ValueError(f'Non-development answer in {name}')
            cases[answer['source_file']].append(answer)
    manifest = {(row['kind'], row['rcept_no']): row for row in read_csv(HERE / 'source_manifest.csv')
                if row['kind'] in {'document', 'kind_html'} and row['used_in'] == 'dev'}
    result = {}
    answered = set()
    for member, answers in cases.items():
        receipt = answers[0]['doc_id']
        kind = 'kind_html' if member.endswith('.htm') else 'document'
        answered.add((kind, receipt))
        row = manifest.get((kind, receipt), {})
        folder = row['raw_location'].split(':')[-1] if row else 'r10b1_raw'
        family = {'A_guarantor_pf': 'A', 'B_borrower_loans': 'B',
                  'C_single_disclosure': ''}[answers[0]['family']]
        result[member] = (folder, family, answers[0]['as_of_date'], row.get('sha256'), answers)
    for (kind, receipt), row in manifest.items():
        if (kind, receipt) in answered:
            continue
        member = f'kind_{receipt}.htm' if kind == 'kind_html' else f'{receipt}.xml'
        day = _report_date(row['report_nm'])
        family = a_parse_v3.families_for(row['report_nm'])[0] if day else ''
        result[member] = (row['raw_location'].split(':')[-1], family, day, row['sha256'], [])
    for receipt, name in SUPPLEMENT.items():
        day = _report_date(name)
        result.setdefault(f'{receipt}.xml', ('r10a_raw', 'A' if day else '', day, None, []))
    return result


def _emitted(output):
    all_fields = Counter()
    auto_fields = Counter()
    for record in output['records']:
        for field, value in record['values'].items():
            if value is not None and value != '':
                all_fields[field] += 1
                if record['auto_use']:
                    auto_fields[field] += 1
    return {f: (n, auto_fields[f]) for f, n in all_fields.items()}


def unlabeled_value_differences(outputs):
    counts = []
    for output in outputs:
        by_field = defaultdict(Counter)
        for rec in output['records']:
            location = (rec['table'], rec['line'], rec.get('column'), rec.get('period'))
            for field, value in rec['values'].items():
                if value is not None and value != '':
                    by_field[field][(location, value, rec.get('unit'), rec['auto_use'])] += 1
        counts.append(by_field)
    differences = {}
    for field in sorted(set().union(*counts)):
        v1, v2, v3 = (by_field.get(field, Counter()) for by_field in counts)
        pairs = [(sum((old - new).values()), sum((new - old).values()))
                 for old, new in ((v1, v2), (v2, v3))]
        if any(removed or added for removed, added in pairs):
            differences[field] = pairs
    return differences


def compare(data=DATA):
    inputs = development_inputs()
    holdout_receipts = set()
    for name in ('holdout_registry.json', 'holdout_registry_v2.json'):
        registry = json.loads((HERE / name).read_text(encoding='utf-8'))
        holdout_receipts.update(filing['rcept_no'] for filing in registry['filings'])
    overlaps = sorted(member for member in inputs
                      if (match := XML_MEMBER.fullmatch(member)) and match[1] in holdout_receipts)
    if overlaps:
        raise ValueError(f'Holdout in development inputs: {", ".join(overlaps)}')
    reports = {}
    for member, (folder, family, day, expected_sha, answers) in sorted(inputs.items()):
        doc = reports[member] = {'folder': folder, 'answers': answers, 'family': family}
        try:
            text, path = read_source(data / folder, member)
        except FileNotFoundError:
            doc['state'] = 'source_missing'
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if expected_sha and digest != expected_sha:
            doc['state'] = 'source_hash_mismatch'
            continue
        doc.update(sha256=digest, state='scored' if answers and family else
                   'unlabeled' if family else 'out_of_scope')
        grid = a_grid.parse(text)
        outputs = [parser.parse_document(grid, as_of=day, families=tuple(family)) for parser in PARSERS]
        doc['emitted'] = [_emitted(out) for out in outputs]
        doc['record_counts'] = [(len(out['records']), sum(rec['auto_use'] for rec in out['records']))
                                for out in outputs]
        doc['unparsed'] = [out['unparsed'] for out in outputs]
        if family == 'B':
            doc['changed_rates'] = rate_changes(outputs[1], outputs[2])
        if doc['state'] == 'scored':
            doc['scores'] = [a_eval_v3.score_document(answers, out) for out in outputs]
        elif doc['state'] == 'unlabeled':
            doc['unlabeled_value_differences'] = unlabeled_value_differences(outputs)
    return reports


def rate_changes(before, after):
    def rates(output):
        return {(rec['table'], rec['line']): (rec['values']['interest_rate'],
                                            rec['values']['interest_rate_text'])
                for rec in output['records']}

    old, new = rates(before), rates(after)
    return [{'line': line, 'v2': old[table, line][0], 'v3': new[table, line][0], 'raw': new[table, line][1]}
            for table, line in sorted(old.keys() & new.keys()) if old[table, line] != new[table, line]]


def _counts(scores):
    counts = Counter(row['status'] for row in scores)
    return '/'.join(str(counts[key]) for key in STATUSES)


def markdown(reports, title):
    lines = ['', f'## {title}', '',
             '동일 채점기(`a_eval_v3`)로 비교: A `row:`는 고유 필드 줄 일치만, `hint:`와 B는 기존 기준.',
             '표의 순서: `ok/blocked/wrong_auto/wrong_blocked/row_not_found`. 미채점은 정확도 분모 밖.',
             '', '| 원문 | 상태 | 정답 칸 | v1 | v2 | v3 |', '|---|---|---:|---|---|---|']
    all_scores = [[], [], []]
    field_rows = []
    wrong_rows = []
    unlabeled_rows = []
    for member, doc in reports.items():
        sc = doc.get('scores')
        statuses = ' | '.join(map(_counts, sc)) if sc else '— | — | —'
        lines.append(f"| `{member}` | {doc['state']} | {len(doc['answers'])} | {statuses} |")
        if not sc:
            if doc['state'] == 'unlabeled':
                fields = sorted(set().union(*doc['emitted']))
                for field in fields:
                    emitted = ' → '.join('/'.join(map(str, v.get(field, (0, 0)))) for v in doc['emitted'])
                    differences = doc['unlabeled_value_differences'].get(field, [(0, 0), (0, 0)])
                    changed = ' → '.join('/'.join(map(str, pair)) for pair in differences)
                    unlabeled_rows.append(f'| `{member}` | `{field}` | {emitted} | {changed} |')
            continue
        for combined, local in zip(all_scores, sc, strict=True):
            combined.extend(local)
        for field in sorted({r['field'] for r in doc['answers']}):
            counts = ' | '.join(_counts(r for r in v if r['field'] == field) for v in sc)
            field_rows.append(f'| `{member}` | `{field}` | {counts} |')
        for answer, v1, v2, v3 in zip(doc['answers'], *sc, strict=True):
            if any(row['status'] == 'wrong_auto' for row in (v1, v2, v3)):
                observed = ' / '.join(
                    f"{v['status']}:{v.get('got', '—')}@{v.get('line', '—')}" for v in (v1, v2, v3)
                ).replace('|', '\\|')
                value = answer['value'].replace('|', '\\|')
                wrong_rows.append(f"| `{member}#L{answer['line']}` | {answer['exp_id']} | "
                                  f"`{answer['field']}` | {value} | {observed} |")
    total = sum(len(doc['answers']) for doc in reports.values())
    lines.extend([f"| **채점 합계** | 정답 후보 {total}칸 중 | {len(all_scores[0])} | "
                  + ' | '.join(map(_counts, all_scores)) + ' |',
                  '', '### 문서별 필드', '', '| 원문 | 필드 | v1 | v2 | v3 |', '|---|---|---|---|---|',
                  *field_rows, '', '### 틀린 값 자동 사용 후보', '',
                  '| 정답 위치 | ID | 필드 | 기대값 | v1 / v2 / v3 (상태:값@실제 줄) |',
                  '|---|---|---|---|---|', *wrong_rows, '',
                  '### 정답 없는 차이 목록', '',
                  '발행 값 수/자동 사용 레코드의 값 수와 비교 시 빠진/더해진 셀 수.'
                  ' 셀은 위치·값·단위·자동 사용 여부로 비교하며, 정확도는 `not_measured`.',
                  '', '| 원문 | 필드 | v1 → v2 → v3 | v1→v2 → v2→v3 차이 |', '|---|---|---|---|',
                  *unlabeled_rows, ''])
    return '\n'.join(lines)


def rate_markdown(reports, title):
    lines = ['', f'## {title}', '',
             '금리 원문은 보존하고 범위·산식 등은 단일 금리를 `null`로 둔다. 잔액 필드의 판정은 독립적이다.', '',
             '| 원문 | 기재 금리 | v2 단일값 | 수정 v3 단일값 |', '|---|---|---|---|']
    all_scores = [[], [], []]
    changed_scores = []
    changed_records = []
    for member, report in reports.items():
        for rate in report.get('changed_rates', []):
            raw = rate['raw'].replace('|', '\\|')
            v3 = 'null' if rate['v3'] is None else rate['v3']
            lines.append(f"| `{member}#L{rate['line']}` | {raw} | {rate['v2']} | {v3} |")
        scores = report.get('scores', [[], [], []])
        for answer, baseline, current in zip(report['answers'] if scores[0] else [], *scores[1:], strict=True):
            if baseline['status'] != current['status']:
                changed_scores.append(f"| `{member}#L{answer['line']}` | `{answer['field']}` | "
                                      f"{baseline['status']} → {current['status']} |")
        for combined, local in zip(all_scores, scores, strict=True):
            combined.extend(local)
        if (counts := report.get('record_counts')) and counts[1] != counts[2]:
            delta = ' → '.join('/'.join(map(str, record_count)) for record_count in counts[1:])
            old, new = report['emitted'][1:]
            different_fields = ', '.join(f'`{field}`' for field in sorted(old.keys() | new.keys())
                                         if old.get(field) != new.get(field))
            changed_records.append(f'| `{member}` | {delta} | {different_fields} |')
    if changed_scores:
        lines.extend(['', '| 정답 위치 | 필드 | v2 → v3 |', '|---|---|---|', *changed_scores])
    if changed_records:
        lines.extend(['', '발행 행/자동 사용 행 수와 값 개수가 바뀐 필드(차단 여부 포함). 정답 밖 정확도는 `not_measured`.',
                      '', '| 원문 | v2 → v3 | 개수가 달라진 필드 |', '|---|---|---|', *changed_records])
    lines.extend(['', f'동일 정답 {len(all_scores[0])}칸: v1 / v2 / 수정 v3 = '
                  + ' · '.join(map(_counts, all_scores)), ''])
    return '\n'.join(lines)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--format', choices=('json', 'markdown', 'rates'), default='markdown')
    cli.add_argument('--title', default='오프라인 개발 비교')
    cli.add_argument('--append', type=Path, help='Append generated Markdown to this existing report')
    args = cli.parse_args()
    reports = compare()
    if args.format == 'json':
        report = json.dumps(reports, ensure_ascii=False, indent=2)
    else:
        report = (markdown if args.format == 'markdown' else rate_markdown)(reports, args.title)
    if args.append:
        if args.format == 'json' or not args.append.is_file():
            cli.error('--append requires Markdown and an existing report')
        with args.append.open('a', encoding='utf-8', newline='\n') as stream:
            stream.write(report)
    else:
        print(report)
