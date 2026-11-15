"""Generate reviewable RV3 comparisons from pytest's captured production replies."""
import argparse
import csv
import json
from pathlib import Path

from tests.rv3_oracle import ledger, totals

CASES = (
    ('zero_change_500bp', 'interest_rate', 0, 584_993_500_000, 300_000_000_000, 500),
    ('interest_700bp', 'interest_rate', 1, 584_993_500_000, 300_000_000_000, 700),
    ('construction_3300000', 'construction_cost', 0, 584_993_500_000, 330_000_000_000, 500),
    ('first_sale_row_plus_10pct', 'sale_price', 0, 585_089_270_000, 300_000_000_000, 500),
)


def read(path, name):
    return json.loads((path / f'{name}.json').read_text(encoding='utf-8'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    groups = {axis: read(args.capture, axis) for _, axis, *_ in CASES}
    actual = {axis: data['group'] for axis, data in groups.items()}
    actual.update({name: read(args.capture, name) for name in (
        'http', 'standard_selection', 'raw_r5_blocked', 'missing_opening_debt',
        'missing_loan_rate', 'missing_cost', 'missing_unsupported')})
    summary = {}
    with (args.output / 'financial_comparison.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        columns = list(ledger(*CASES[0][-3:])[0])
        writer.writerow(['case', 'series', *columns])
        for name, axis, index, sale, cost, bps in CASES:
            expected = ledger(sale, cost, bps)
            result = groups[axis]['calculations'][index]
            observed = result['periods']
            assert len(observed) == len(expected) == 40
            matches = sum(all(wanted[k] == got[k] for k in columns)
                          for wanted, got in zip(expected, observed))
            summary[name] = dict(expected=totals(expected), actual=totals(observed),
                                 matching_months=matches,
                                 run_id=actual[axis]['points'][index]['run_id'],
                                 base_evidence=result['base_evidence'])
            for wanted, got in zip(expected, observed):
                writer.writerow([name, 'expected', *(wanted[k] for k in columns)])
                writer.writerow([name, 'actual', *(got[k] for k in columns)])
    (args.output / 'risk_outputs.json').write_text(
        json.dumps(dict(financial_summary=summary, production=actual), ensure_ascii=False, indent=2) + '\n',
        encoding='utf-8')


if __name__ == '__main__':
    main()
