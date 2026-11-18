"""Offline DEV1 exchange example; an Adapter must persist/compare dispatch tokens."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from domain.finance.dev1_model import binding, calculate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('input', type=Path)
    parser.add_argument('--expected', type=Path, help='Previously stored dispatch binding JSON')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    request = json.loads(args.input.read_text(encoding='utf-8'))
    expected = json.loads(args.expected.read_text(encoding='utf-8')) if args.expected else binding(request)
    result = calculate(request, expected)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, default=str, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(result['status'])


if __name__ == '__main__':
    main()
