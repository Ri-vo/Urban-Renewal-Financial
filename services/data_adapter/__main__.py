import argparse
import json
import sys

from .service import DataService, SOURCES


def main():
    if sys.argv[1:2] == ['designated-server']:
        from .designated_server import main as serve_designated
        return serve_designated(sys.argv[2:])
    parser = argparse.ArgumentParser(description='B1 versioned JSON data service')
    parser.add_argument('--mode', choices=('mock', 'recorded', 'live'), default='mock')
    parser.add_argument('--source', choices=SOURCES, default='sites')
    parser.add_argument('--now', help='timezone-aware ISO time for reproducible replay')
    parser.add_argument('--pnu', help='explicit caller-supplied PNU; never derived from address')
    parser.add_argument('--enable-live', action='store_true')
    parser.add_argument('--fallback', action='store_true')
    args = parser.parse_args()
    result = DataService(now=args.now, enable_live=args.enable_live, fallback=args.fallback).query(
        args.source, mode=args.mode, query={'pnu': args.pnu} if args.pnu else None)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == '__main__':
    main()
