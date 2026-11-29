"""v3 scoring keeps v2 field comparisons but requires exact, unique A `row:` matches."""
from collections import defaultdict

from a_eval_v2 import score_document as score_v2
from a_parse_v3 import match_on


def _requires_exact_line(row):
    return row['family'] == 'A_guarantor_pf' and row['match_on'].startswith('row:')


def score_document(expected, parsed_out):
    """Score only uniquely identified A `row:` fields; retain v2 scoring for other selectors."""
    expected = list(expected)
    by_field_line = defaultdict(list)
    for rec in parsed_out['records']:
        if rec['family'] != 'A_guarantor_pf' or rec.get('period') != 'current':
            continue
        key = match_on(rec['fields'].get('borrower'), rec['fields'].get('loan_period'))
        for field, line in rec['field_lines'].items():
            by_field_line[key, field, line].append(rec)

    other_scores = iter(score_v2((r for r in expected if not _requires_exact_line(r)), parsed_out))
    scores = []
    for row in expected:
        if not _requires_exact_line(row):
            scores.append(next(other_scores))
            continue
        line = row.get('line') or ''
        matches = by_field_line.get((row['match_on'], row['field'], int(line)), []) if line.isdecimal() else []
        # Reuse v2's outcome rules without exposing any fallback candidate.
        scores.extend(score_v2([row], {'records': matches if len(matches) == 1 else []}))
    return scores
