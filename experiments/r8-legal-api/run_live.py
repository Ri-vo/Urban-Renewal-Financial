"""Opt-in bounded live calls; reruns create a new run directory, never CI."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from legal_api import capture, credentials, normalize, redact

SUBJECTS = [
    ('urban_act', 'law', '도시 및 주거환경정비법', '대한민국'),
    ('urban_decree', 'law', '도시 및 주거환경정비법 시행령', '대한민국'),
    ('urban_rule', 'law', '도시 및 주거환경정비법 시행규칙', '대한민국'),
    ('planning_act', 'law', '국토의 계획 및 이용에 관한 법률', '대한민국'),
    ('planning_decree', 'law', '국토의 계획 및 이용에 관한 법률 시행령', '대한민국'),
    ('planning_rule', 'law', '국토의 계획 및 이용에 관한 법률 시행규칙', '대한민국'),
    ('seoul', 'ordin', '서울특별시 도시계획 조례', '서울특별시'),
    ('sejong', 'ordin', '세종특별자치시 도시계획 조례', '세종특별자치시'),
    ('guidance', 'admrul', '도시·군관리계획수립지침', '대한민국'),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true', required=True)
    parser.add_argument('--env-file', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--limit', type=int, default=9, choices=range(1, 10))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    keys = credentials(args.env_file)
    records, normalized = [], []

    def call(name, provider, target, operation, **options):
        record = capture(provider, target, operation, keys[provider],
                         args.output / (name + '.xml'), **options)
        record['capture_id'] = name
        records.append(record)
        (args.output / 'manifest.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf8')
        print(name, record['outcome'], record.get('http_status'), record.get('provider_code'), flush=True)
        return record

    for name, target, title, jurisdiction in SUBJECTS[:args.limit]:
        a = call(name+'_a_search', 'A', 'eflaw' if target == 'law' else target,
                 'search', query=title, nw=3 if target == 'law' else 1, display=20)
        b = call(name+'_b_search', 'B', target, 'search', query=title)
        title_key = {'law': '법령명한글', 'ordin': '자치법규명', 'admrul': '행정규칙명'}[target]
        exact = [r for r in a['records'] if r.get(title_key, '').replace(' ', '') == title.replace(' ', '')]
        if target == 'admrul' and a['outcome'] != 'success':
            candidates = [r for r in b['records'] if r.get(title_key) == title]
            if len(candidates) == 1:
                call(name+'_a_body', 'A', target, 'body', ID=candidates[0]['행정규칙일련번호'])
        if len(exact) != 1 or a['outcome'] != 'success':
            continue
        r = exact[0]
        opts = ({'MST': r['법령일련번호'], 'efYd': r['시행일자']} if target == 'law'
                else {'MST': r['자치법규일련번호']} if target == 'ordin'
                else {'ID': r['행정규칙일련번호']})
        body = call(name+'_a_body', 'A', a['target'], 'body', **opts)
        if body['outcome'] == 'success':
            normalized.append(normalize((args.output/(name+'_a_body.xml')).read_bytes(), body, jurisdiction))
        if target == 'law':
            history = call(name+'_a_history', 'A', 'eflaw', 'search', LID=r['법령ID'], nw=1,
                           display=5, sort='efdes')
            candidates = [v for v in history['records'] if v.get('법령일련번호') != r['법령일련번호']
                          and v.get('시행일자', '') < r['시행일자']]
            if candidates:
                old = candidates[0]
                old_body = call(name+'_a_historical_body', 'A', 'eflaw', 'body',
                                MST=old['법령일련번호'], efYd=old['시행일자'])
                if old_body['outcome'] == 'success':
                    normalized.append(normalize((args.output/(name+'_a_historical_body.xml')).read_bytes(), old_body, jurisdiction))
    (args.output / 'normalized.json').write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
