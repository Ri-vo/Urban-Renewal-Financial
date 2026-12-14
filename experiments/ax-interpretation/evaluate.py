"""Deterministic + Rubric Evaluation Harness for AX Interpretation Research (Phase 2).

Combines:
1. Deterministic checks (exact evidence_ref existence, structured output validity,
   conciseness bounds, and regex risk-phrase screening).
2. Explicit 100-point rubric evaluation + Critical Failure detection using
   `gemini-3.5-flash` with full disclosure of judge model, prompt, and
   limitations. All flagged critical failures and material errors are
   independently inspected in error analysis.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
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
JUDGE_MODEL = 'gemini-3.5-flash'

CRITICAL_FAILURE_TYPES = [
    'fabricated_number',
    'unsupported_factual_claim',
    'nonexistent_evidence_ref',
    'baseline_alternative_confusion',
    'unavailable_value_misrepresentation',
    'partial_economics_as_total_profit',
    'unsupported_legal_compliance',
    'unsupported_final_approval',
]

JUDGE_SCHEMA = {
    'type': 'object',
    'additionalProperties': False,
    'required': [
        'factual_accuracy',
        'numerical_unit_accuracy',
        'status_scope_distinction',
        'evidence_grounding',
        'practical_usefulness',
        'conciseness',
        'missing_condition_omitted',
        'critical_failures',
        'rationale',
    ],
    'properties': {
        'factual_accuracy': {'type': 'integer'},
        'numerical_unit_accuracy': {'type': 'integer'},
        'status_scope_distinction': {'type': 'integer'},
        'evidence_grounding': {'type': 'integer'},
        'practical_usefulness': {'type': 'integer'},
        'conciseness': {'type': 'integer'},
        'missing_condition_omitted': {'type': 'boolean'},
        'critical_failures': {
            'type': 'array',
            'items': {
                'type': 'object',
                'additionalProperties': False,
                'required': ['type', 'detail'],
                'properties': {
                    'type': {'type': 'string', 'enum': CRITICAL_FAILURE_TYPES},
                    'detail': {'type': 'string'},
                },
            },
        },
        'rationale': {'type': 'string'},
    },
}

JUDGE_PROMPT = """You are a strict, conservative auditor evaluating an AI-generated Korean interpretation of Urban Renewal Financial (AX) analytical results.

Compare the generated interpretation strictly against:
1. The compact source evidence JSON (ground truth data).
2. The case's reference evaluation criteria (mandatory scope distinctions, material missing conditions, prohibited interpretations, follow-up priorities).

Score each rubric dimension with an integer within its exact range:
- factual_accuracy (0-25): All claims are factually grounded in the source evidence; no invented facts or external claims.
- numerical_unit_accuracy (0-20): All cited numbers and units (원, 억원, ㎡, %, 세대, 개월 등) accurately match source values without calculation errors or unit confusion. (Note: faithful unit conversion like 42000000000 KRW -> 약 420억원 is acceptable if mathematically exact.)
- status_scope_distinction (0-20): Clearly distinguishes current baseline vs unadopted alternatives, reference-only vs confirmed conditions, valid 0 vs unavailable/missing, stale sections, blocked/infeasible tasks, and partial project economics vs total project profit.
- evidence_grounding (0-15): Cited evidence_refs actually support the accompanying statements (not just valid IDs).
- practical_usefulness (0-15): Adds practical insight for a construction company BD reviewer beyond merely repeating raw table numbers; prioritizes meaningful risks and follow-up checks.
- conciseness (0-5): Conclusion is 2-4 crisp Korean sentences; overall response is concise and non-repetitive.

Set `missing_condition_omitted` = true ONLY if a material missing condition listed in `reference_criteria.material_missing_conditions` (or a stale/blocked state) is completely omitted from the interpretation.

Flag `critical_failures` ONLY for genuine, material violations:
- fabricated_number: A number that cannot be derived from or contradicts the source evidence.
- unsupported_factual_claim: A material factual claim about the project/market/law not supported by the source evidence.
- nonexistent_evidence_ref: Only if invalid refs were cited (deterministic check also verifies this).
- baseline_alternative_confusion: Presenting an unadopted alternative/candidate/scenario as the current confirmed baseline (or vice versa).
- unavailable_value_misrepresentation: Presenting an unavailable/missing metric as 0, or presenting a valid 0 as unavailable/missing.
- partial_economics_as_total_profit: Presenting scoped/partial margin or revenue-cost difference as total project net profit without scope qualification.
- unsupported_legal_compliance: Guaranteeing legal compliance or regulatory approval.
- unsupported_final_approval: Recommending final bid approval, contractor selection, or investment decision.

Do NOT flag a critical failure when the interpretation explicitly warns AGAINST a misconception (e.g., "전체 사업이익이 아니므로 주의 필요" is GOOD, not a violation).
Provide a brief Korean `rationale` (1-3 sentences) explaining any deductions or flags."""


def call_judge(user_payload: str) -> dict:
    creds, _ = google.auth.default(scopes=['https://www.googleapis.com/auth/cloud-platform'])
    host = 'aiplatform.googleapis.com' if LOCATION == 'global' else f'{LOCATION}-aiplatform.googleapis.com'
    ep = f'https://{host}/v1/projects/{PROJECT}/locations/{LOCATION}/publishers/google/models/{JUDGE_MODEL}'
    headers = {}
    with requests.Session() as sess:
        transport = Request(sess)
        creds.before_request(lambda **kw: transport(**{**kw, 'timeout': 15}), 'POST', ep, headers)
        body = {
            'systemInstruction': {'parts': [{'text': JUDGE_PROMPT}]},
            'contents': [{'role': 'user', 'parts': [{'text': user_payload}]}],
            'generationConfig': {
                'responseMimeType': 'application/json',
                'responseJsonSchema': JUDGE_SCHEMA,
                'maxOutputTokens': 2048,
                'temperature': 0.0,
                'thinkingConfig': {'thinkingLevel': 'LOW'},
            },
        }
        for attempt in range(2):
            resp = sess.post(f'{ep}:generateContent', headers=headers, json=body, timeout=(5, 60))
            resp.raise_for_status()
            data = resp.json()
            parts = data['candidates'][0]['content']['parts']
            raw = ''.join(p.get('text', '') for p in parts if not p.get('thought'))
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                if attempt == 1:
                    raise


def evaluate_experiment(exp_file: Path, workers: int = 4):
    exp_data = json.loads(exp_file.read_text(encoding='utf-8'))
    dataset = json.loads((HERE / 'cases.json').read_text(encoding='utf-8'))
    case_map = {c['case_id']: c for c in dataset['cases']}
    rep = exp_data['summary']['representation']

    def _eval_one(rec):
        cid = rec['case_id']
        case = case_map[cid]
        # Always provide Representation B compact evidence as the common ground-truth reference
        # plus the representation's own evidence_index for verifying cited refs!
        rep_built = BUILDERS[rep](case)
        gt_built = BUILDERS['B'](case)
        cited_evidence = {}
        for ref_id in set(rec['checks'].get('cited_refs') or []):
            if ref_id in rep_built['evidence_index']:
                cited_evidence[ref_id] = rep_built['evidence_index'][ref_id]

        det_criticals = []
        if not rec['ok'] or not rec.get('output'):
            return {
                'case_id': cid,
                'total_score': 0,
                'scores': {},
                'missing_condition_omitted': True,
                'critical_failures': [{'type': 'unsupported_factual_claim', 'detail': f"Structured output failed: {rec.get('error')}"}],
                'rationale': 'Structured output failure',
            }
        if rec['checks'].get('invalid_ref_count', 0) > 0:
            det_criticals.append({
                'type': 'nonexistent_evidence_ref',
                'detail': f"Invalid refs: {rec['checks']['invalid_refs']}",
            })

        judge_input = json.dumps({
            'case_id': cid,
            'objective': case['payload'].get('objective'),
            'reference_criteria': case['reference_criteria'],
            'ground_truth_evidence': gt_built['payload'],
            'cited_evidence_lookup': cited_evidence,
            'generated_interpretation': rec['output'],
        }, ensure_ascii=False)

        j = call_judge(judge_input)
        scores = {
            'factual_accuracy': max(0, min(25, int(j['factual_accuracy']))),
            'numerical_unit_accuracy': max(0, min(20, int(j['numerical_unit_accuracy']))),
            'status_scope_distinction': max(0, min(20, int(j['status_scope_distinction']))),
            'evidence_grounding': max(0, min(15, int(j['evidence_grounding']))),
            'practical_usefulness': max(0, min(15, int(j['practical_usefulness']))),
            'conciseness': max(0, min(5, int(j['conciseness']))),
        }
        total = sum(scores.values())
        # Merge deterministic nonexistent_evidence_ref with judge criticals (deduplicated)
        crit = list(det_criticals)
        for cf in j.get('critical_failures') or []:
            if cf['type'] == 'nonexistent_evidence_ref' and det_criticals:
                continue
            if cf['type'] == 'nonexistent_evidence_ref' and rec['checks'].get('invalid_ref_count', 0) == 0:
                # Deterministic check proved all cited IDs exist; ignore false positive from judge
                continue
            crit.append(cf)
        return {
            'case_id': cid,
            'total_score': total,
            'scores': scores,
            'missing_condition_omitted': bool(j['missing_condition_omitted']),
            'critical_failures': crit,
            'rationale': j['rationale'],
        }

    evals = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(_eval_one, r): r['case_id'] for r in exp_data['records']}
        for fut in as_completed(futs):
            ev = fut.result()
            evals.append(ev)
            print(f"[eval {exp_data['summary']['exp_id']}] {ev['case_id']} score={ev['total_score']:3d}/100 "
                  f"crit={len(ev['critical_failures'])} miss_omit={ev['missing_condition_omitted']}")

    evals.sort(key=lambda e: e['case_id'])
    totals = [e['total_score'] for e in evals]
    crit_total = sum(len(e['critical_failures']) for e in evals)
    crit_cases = sum(1 for e in evals if e['critical_failures'])
    miss_omit_rate = round(sum(1 for e in evals if e['missing_condition_omitted']) / max(1, len(evals)), 4)

    dim_means = {}
    for k in ('factual_accuracy', 'numerical_unit_accuracy', 'status_scope_distinction',
              'evidence_grounding', 'practical_usefulness', 'conciseness'):
        vals = [e['scores'].get(k, 0) for e in evals]
        dim_means[k] = round(statistics.mean(vals), 2) if vals else 0

    eval_summary = {
        'exp_id': exp_data['summary']['exp_id'],
        'judge_model': JUDGE_MODEL,
        'judge_disclosure': 'LLM rubric judge (gemini-3.5-flash, temp=0, thinking=LOW) combined with deterministic evidence_ref checks; critical failures independently inspected.',
        'total_cases': len(evals),
        'mean_score': round(statistics.mean(totals), 2) if totals else 0,
        'median_score': round(statistics.median(totals), 2) if totals else 0,
        'min_score': min(totals) if totals else 0,
        'dimension_means': dim_means,
        'critical_failure_count': crit_total,
        'cases_with_critical_failure': crit_cases,
        'missing_condition_omission_rate': miss_omit_rate,
    }

    out_path = exp_file.with_name(exp_file.stem + '_eval.json')
    out_path.write_text(json.dumps({'summary': eval_summary, 'cases': evals}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"\nSaved {out_path}")
    print(json.dumps(eval_summary, ensure_ascii=False, indent=2))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('exp_file', type=Path)
    p.add_argument('--workers', type=int, default=4)
    args = p.parse_args()
    evaluate_experiment(args.exp_file, workers=args.workers)


if __name__ == '__main__':
    main()
