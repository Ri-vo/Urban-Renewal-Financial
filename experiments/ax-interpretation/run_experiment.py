"""Experiment runner for AX Interpretation Research (Phase 1 & Phase 2).

Reuses the project's Vertex AI ADC REST configuration (`services/ax/gemini.py`)
while capturing exact `usageMetadata` (prompt/output/thought/total tokens),
wall-clock latency, structured-output validity, and deterministic evidence
citation checks.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import re
import statistics
import sys
from time import perf_counter

import google.auth
from google.auth.transport.requests import Request
import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from representations import BUILDERS

PROJECT = os.environ.get('GOOGLE_CLOUD_PROJECT', 'project-a18b2937-3ade-4fec-ac8')
LOCATION = os.environ.get('GOOGLE_CLOUD_LOCATION', 'global')

OUTPUT_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': ['conclusion', 'insights', 'risks', 'follow_up'],
    'properties': {
        'conclusion': {
            'type': 'object',
            'additionalProperties': False,
            'required': ['text', 'evidence_refs'],
            'properties': {
                'text': {'type': 'string'},
                'evidence_refs': {'type': 'array', 'items': {'type': 'string'}},
            },
        },
        'insights': {
            'type': 'array',
            'items': {
                'type': 'object',
                'additionalProperties': False,
                'required': ['text', 'evidence_refs'],
                'properties': {
                    'text': {'type': 'string'},
                    'evidence_refs': {'type': 'array', 'items': {'type': 'string'}},
                },
            },
        },
        'risks': {
            'type': 'array',
            'items': {
                'type': 'object',
                'additionalProperties': False,
                'required': ['text', 'evidence_refs'],
                'properties': {
                    'text': {'type': 'string'},
                    'evidence_refs': {'type': 'array', 'items': {'type': 'string'}},
                },
            },
        },
        'follow_up': {
            'type': 'array',
            'items': {
                'type': 'object',
                'additionalProperties': False,
                'required': ['text', 'evidence_refs'],
                'properties': {
                    'text': {'type': 'string'},
                    'evidence_refs': {'type': 'array', 'items': {'type': 'string'}},
                },
            },
        },
    },
}

# Verified Vertex AI standard pay-as-you-go pricing (USD per 1M tokens)
# Note: Recorded explicitly as reference estimates; actual billing depends on GCP SKU/tier.
PRICING_USD_PER_1M = {
    'gemini-3.5-flash-lite': {'input': 0.10, 'output': 0.40},
    'gemini-3.5-flash': {'input': 0.30, 'output': 2.50},
}


def call_vertex(model: str, system_prompt: str, user_payload: str, *, temperature: float = 0.0,
                max_output_tokens: int = 1200, thinking_level: str | None = 'MINIMAL', read_timeout: int = 90):
    creds, _ = google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
    host = 'aiplatform.googleapis.com' if LOCATION == 'global' else f'{LOCATION}-aiplatform.googleapis.com'
    ep = f'https://{host}/v1/projects/{PROJECT}/locations/{LOCATION}/publishers/google/models/{model}'
    headers = {}
    t0 = perf_counter()
    try:
        with requests.Session() as sess:
            transport = Request(sess)
            creds.before_request(lambda **kw: transport(**{**kw, 'timeout': 15}), 'POST', ep, headers)
            gen_cfg = {
                'responseMimeType': 'application/json',
                'responseJsonSchema': OUTPUT_SCHEMA,
                'maxOutputTokens': max_output_tokens,
                'temperature': temperature,
            }
            if thinking_level and ('flash-lite' in model or '3.5-flash' in model):
                gen_cfg['thinkingConfig'] = {'thinkingLevel': thinking_level}
            body = {
                'systemInstruction': {'parts': [{'text': system_prompt}]},
                'contents': [{'role': 'user', 'parts': [{'text': user_payload}]}],
                'generationConfig': gen_cfg,
            }
            t0 = perf_counter()
            resp = sess.post(f'{ep}:generateContent', headers=headers, json=body, timeout=(5, read_timeout))
            latency_ms = round((perf_counter() - t0) * 1000.0, 1)
    except requests.RequestException as exc:
        latency_ms = round((perf_counter() - t0) * 1000.0, 1)
        return {
            'ok': False,
            'status_code': 0,
            'error': f'request_error: {type(exc).__name__}',
            'latency_ms': latency_ms,
            'usage': {},
            'parsed': None,
        }

    if resp.status_code != 200:
        return {
            'ok': False,
            'status_code': resp.status_code,
            'error': resp.text[:400],
            'latency_ms': latency_ms,
            'usage': {},
            'parsed': None,
        }
    data = resp.json()
    usage = data.get('usageMetadata') or {}
    try:
        cand = data['candidates'][0]
        finish = cand.get('finishReason')
        parts = cand['content']['parts']
        raw_text = ''.join(p.get('text', '') for p in parts if not p.get('thought'))
        parsed = json.loads(raw_text)
        ok = (finish == 'STOP') and isinstance(parsed, dict)
        return {
            'ok': ok,
            'status_code': 200,
            'finish_reason': finish,
            'latency_ms': latency_ms,
            'usage': {
                'prompt_tokens': int(usage.get('promptTokenCount', 0)),
                'output_tokens': int(usage.get('candidatesTokenCount', 0)),
                'thought_tokens': int(usage.get('thoughtsTokenCount', 0)),
                'total_tokens': int(usage.get('totalTokenCount', 0)),
            },
            'parsed': parsed,
            'error': None if ok else f'finish_reason={finish}',
        }
    except Exception as exc:
        return {
            'ok': False,
            'status_code': 200,
            'latency_ms': latency_ms,
            'usage': {
                'prompt_tokens': int(usage.get('promptTokenCount', 0)),
                'output_tokens': int(usage.get('candidatesTokenCount', 0)),
                'thought_tokens': int(usage.get('thoughtsTokenCount', 0)),
                'total_tokens': int(usage.get('totalTokenCount', 0)),
            },
            'parsed': None,
            'error': f'parse_error: {exc}',
        }


def deterministic_checks(parsed: dict | None, evidence_index: dict) -> dict:
    if not isinstance(parsed, dict):
        return {
            'structured_ok': False,
            'cited_refs': [],
            'invalid_refs': [],
            'empty_ref_items': 0,
            'counts': {},
        }
    valid_ids = set(evidence_index.keys())
    cited = []
    invalid = []
    empty_ref_items = 0

    def _check_refs(refs):
        nonlocal empty_ref_items
        if not refs:
            empty_ref_items += 1
        for r in refs or []:
            cited.append(r)
            if r not in valid_ids:
                invalid.append(r)

    _check_refs((parsed.get('conclusion') or {}).get('evidence_refs'))
    for sec in ('insights', 'risks', 'follow_up'):
        for item in parsed.get(sec) or []:
            _check_refs(item.get('evidence_refs'))

    return {
        'structured_ok': True,
        'cited_refs': cited,
        'unique_cited_count': len(set(cited)),
        'invalid_refs': invalid,
        'invalid_ref_count': len(invalid),
        'empty_ref_items': empty_ref_items,
        'counts': {
            'conclusion_chars': len((parsed.get('conclusion') or {}).get('text', '')),
            'insights': len(parsed.get('insights') or []),
            'risks': len(parsed.get('risks') or []),
            'follow_up': len(parsed.get('follow_up') or []),
        },
    }


def run_experiment(exp_id: str, rep: str, model: str, prompt_path: Path, split: str,
                   case_ids: list[str] | None = None, temperature: float = 0.0,
                   thinking_level: str | None = 'MINIMAL', workers: int = 4,
                   max_output_tokens: int = 2048):
    dataset = json.loads((HERE / 'cases.json').read_text(encoding='utf-8'))
    cases = dataset['cases']
    if split != 'all':
        cases = [c for c in cases if c['split'] == split]
    if case_ids:
        wanted = set(case_ids)
        cases = [c for c in cases if c['case_id'] in wanted]

    system_prompt = prompt_path.read_text(encoding='utf-8')
    builder = BUILDERS[rep]

    def _run_one(case):
        built = builder(case)
        user_json = json.dumps(built['payload'], ensure_ascii=False)
        res = call_vertex(model, system_prompt, user_json, temperature=temperature,
                          max_output_tokens=max_output_tokens, thinking_level=thinking_level)
        checks = deterministic_checks(res['parsed'], built['evidence_index'])
        return {
            'case_id': case['case_id'],
            'category': case['category'],
            'split': case['split'],
            'data_origin': case['data_origin'],
            'edge_tags': case['edge_tags'],
            'objective': case['payload'].get('objective'),
            'input_chars': len(user_json),
            'evidence_count': len(built['evidence_index']),
            'ok': res['ok'],
            'error': res.get('error'),
            'latency_ms': res['latency_ms'],
            'usage': res['usage'],
            'checks': checks,
            'output': res['parsed'],
        }

    records = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_run_one, c): c['case_id'] for c in cases}
        for fut in as_completed(futs):
            rec = fut.result()
            records.append(rec)
            u = rec['usage']
            print(f"[{exp_id}] {rec['case_id']} ok={rec['ok']} in={u.get('prompt_tokens',0):6d} "
                  f"out={u.get('output_tokens',0):4d} lat={rec['latency_ms']:6.1f}ms "
                  f"invalid_refs={rec['checks'].get('invalid_ref_count',0)}")

    records.sort(key=lambda r: r['case_id'])
    in_toks = [r['usage'].get('prompt_tokens', 0) for r in records if r['ok']]
    out_toks = [r['usage'].get('output_tokens', 0) for r in records if r['ok']]
    lats = [r['latency_ms'] for r in records if r['ok']]
    price = PRICING_USD_PER_1M.get(model, {'input': 0.0, 'output': 0.0})
    est_cost = (sum(in_toks) / 1e6) * price['input'] + (sum(out_toks) / 1e6) * price['output']

    summary = {
        'exp_id': exp_id,
        'model': model,
        'representation': rep,
        'prompt_file': prompt_path.name,
        'split': split,
        'temperature': temperature,
        'thinking_level': thinking_level,
        'total_cases': len(records),
        'structured_ok': sum(1 for r in records if r['ok']),
        'structured_fail_rate': round(1.0 - (sum(1 for r in records if r['ok']) / max(1, len(records))), 4),
        'total_invalid_refs': sum(r['checks'].get('invalid_ref_count', 0) for r in records),
        'total_empty_ref_items': sum(r['checks'].get('empty_ref_items', 0) for r in records),
        'input_tokens_mean': round(statistics.mean(in_toks), 1) if in_toks else 0,
        'input_tokens_median': int(statistics.median(in_toks)) if in_toks else 0,
        'input_tokens_total': sum(in_toks),
        'output_tokens_mean': round(statistics.mean(out_toks), 1) if out_toks else 0,
        'output_tokens_median': int(statistics.median(out_toks)) if out_toks else 0,
        'output_tokens_total': sum(out_toks),
        'latency_ms_median': round(statistics.median(lats), 1) if lats else 0,
        'latency_ms_mean': round(statistics.mean(lats), 1) if lats else 0,
        'estimated_cost_usd': round(est_cost, 6),
    }

    out_dir = HERE / 'results'
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / f'{exp_id}.json'
    out_path.write_text(json.dumps({'summary': summary, 'records': records}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"\nSaved {out_path}")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--exp-id', required=True)
    p.add_argument('--rep', required=True, choices=['A', 'B', 'C'])
    p.add_argument('--model', default='gemini-3.5-flash-lite')
    p.add_argument('--prompt', default='prompts/v1_initial.txt')
    p.add_argument('--split', default='dev', choices=['dev', 'holdout', 'all'])
    p.add_argument('--cases', nargs='*', default=None)
    p.add_argument('--temperature', type=float, default=0.0)
    p.add_argument('--thinking', default='MINIMAL')
    p.add_argument('--workers', type=int, default=4)
    p.add_argument('--max-output-tokens', type=int, default=2048)
    args = p.parse_args()
    run_experiment(
        args.exp_id, args.rep, args.model, HERE / args.prompt, args.split,
        case_ids=args.cases, temperature=args.temperature,
        thinking_level=None if args.thinking.lower() == 'none' else args.thinking,
        workers=args.workers, max_output_tokens=args.max_output_tokens,
    )


if __name__ == '__main__':
    main()
