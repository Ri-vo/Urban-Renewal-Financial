"""Reproduce local archive inspection; raw source data never exported."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from inventory import history, catalog
from run import dump


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--history', type=Path, required=True)
    parser.add_argument('--catalog', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    cases = json.loads((Path(__file__).parent/'holdouts.json').read_text(encoding='utf8'))['cases']
    result = {'inspected_at': datetime.now(timezone.utc).isoformat(),
              'history': history(args.history, [c['pnu'] for c in cases]),
              'catalog': catalog(args.catalog)}
    dump(args.output, result)


if __name__ == '__main__':
    main()
