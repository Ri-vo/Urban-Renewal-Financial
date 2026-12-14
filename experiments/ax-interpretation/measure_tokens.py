"""Measure actual Vertex AI token counts for Raw, A, B, C representations across all 25 cases."""
from __future__ import annotations

import json
import os
from pathlib import Path
import statistics
import sys

import google.auth
from google.auth.transport.requests import Request
import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from representations import BUILDERS


PROJECT = os.environ.get('GOOGLE_CLOUD_PROJECT', 'project-a18b2937-3ade-4fec-ac8')
LOCATION = os.environ.get('GOOGLE_CLOUD_LOCATION', 'global')
MODEL = os.environ.get('AX_GEMINI_MODEL', 'gemini-3.5-flash-lite')


def make_token_counter():
    creds, _ = google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
    sess = requests.Session()
    transport = Request(sess)
    ep = f'https://aiplatform.googleapis.com/v1/projects/{PROJECT}/locations/{LOCATION}/publishers/google/models/{MODEL}'

    def count(text: str) -> int:
        headers = {}
        creds.before_request(lambda **kw: transport(**{**kw, 'timeout': 15}), 'POST', ep, headers)
        resp = sess.post(
            f'{ep}:countTokens',
            headers=headers,
            json={'contents': [{'role': 'user', 'parts': [{'text': text}]}]},
            timeout=30,
        )
        resp.raise_for_status()
        return int(resp.json()['totalTokens'])

    return count


def main():
    data = json.loads((HERE / 'cases.json').read_text(encoding='utf-8'))
    cases = data['cases']
    count_tokens = make_token_counter()

    rows = []
    for c in cases:
        cid = c['case_id']
        raw_str = json.dumps(c['payload'], ensure_ascii=False)
        raw_tok = count_tokens(raw_str)
        rec = {
            'case_id': cid,
            'category': c['category'],
            'split': c['split'],
            'raw_chars': len(raw_str),
            'raw_tokens': raw_tok,
        }
        for rep in ('A', 'B', 'C'):
            built = BUILDERS[rep](c)
            s = json.dumps(built['payload'], ensure_ascii=False)
            tok = count_tokens(s)
            rec[f'{rep}_chars'] = len(s)
            rec[f'{rep}_tokens'] = tok
            rec[f'{rep}_refs'] = len(built['evidence_index'])
        rows.append(rec)
        print(f"{cid} [{c['split']:7s}] raw={raw_tok:7d} | A={rec['A_tokens']:7d} | B={rec['B_tokens']:5d} ({rec['B_refs']:3d} refs) | C={rec['C_tokens']:5d} ({rec['C_refs']:3d} refs)")

    summary = {}
    for key in ('raw_tokens', 'A_tokens', 'B_tokens', 'C_tokens'):
        vals = [r[key] for r in rows]
        summary[key] = {
            'min': min(vals),
            'median': int(statistics.median(vals)),
            'mean': round(statistics.mean(vals), 1),
            'max': max(vals),
        }

    out_dir = HERE / 'results'
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / 'token_measurements.json'
    out_path.write_text(json.dumps({'model': MODEL, 'summary': summary, 'cases': rows}, ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n=== SUMMARY (measured Vertex AI countTokens) ===')
    for k, v in summary.items():
        print(f"  {k:12s}: min={v['min']:6d}, median={v['median']:6d}, mean={v['mean']:8.1f}, max={v['max']:6d}")


if __name__ == '__main__':
    main()
