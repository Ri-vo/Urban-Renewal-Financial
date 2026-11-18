"""Offline replay of the checked-in Gocheok case. No client-supplied legal activation."""
from dataclasses import asdict
import json
from pathlib import Path
from domain.screening.r2_engine import evaluate, from_payload

ROOT = Path(__file__).resolve().parent


def replay():
    fixtures = json.loads((ROOT.parents[1] / "services/screening_adapter/fixtures/gocheok4.json").read_text(encoding="utf-8"))
    results = []
    for case in fixtures:
        rule, data = from_payload(case)
        # Public replay deliberately cannot activate a real-site rule through JSON.
        if rule.activation != "unverified":
            raise ValueError("real-site activation requires a separate trusted review registry")
        results.append(asdict(evaluate(rule, data)))
    return results


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    text = json.dumps(replay(), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text)
