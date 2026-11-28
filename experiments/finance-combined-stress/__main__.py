"""Entry point for the offline research."""
import argparse
from collections import Counter
import json
from pathlib import Path

from .cases import all_cases
from .probes import counterexamples
from .run import CHECKED_BASE, verify_case


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--summary', type=Path)
    parser.add_argument('--detail', type=Path)
    args = parser.parse_args()
    details = {}
    cases = {c.name: verify_case(c, details) for c in all_cases()}
    mix = cases['mixed_shared']['arms']
    deficit = {key: value['actual']['maximum_cash_deficit'] for key, value in mix.items()}
    interaction = deficit['combined'] - deficit['cost'] - deficit['delay'] + deficit['baseline']
    assert interaction == 56
    result = dict(base_commit=CHECKED_BASE, cases=cases, probes=counterexamples(),
                  maximum_cash_deficit_interaction_krw=interaction)
    for path, payload in ((args.summary, result), (args.detail, details)):
        if path:
            path.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + '\n',
                            encoding='utf-8', newline='\n')
    print(f'{len(cases)} cases, {len(details)} arms: '
          f'{dict(Counter(arm["state"] for case in cases.values() for arm in case["arms"].values()))}; '
          f'{len(result["probes"])} counterexample / representation checks')


if __name__ == '__main__':
    main()
