"""Reusable Python evaluation runner for the AX Parameter Extraction layer.

Evaluates services/ax/query.py parameter extraction (`route_task` with fixed
classification + `resolve_clarification`) against real Vertex AI Gemini 3.5
Flash-Lite (ADC) and independently defined expected contracts.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import sys
from time import perf_counter

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import requests  # noqa: E402
from services.ax import gemini as ax_gemini  # noqa: E402
from services.ax import query as ax_query  # noqa: E402
from services.ax.controller import EVIDENCE  # noqa: E402

ORDER_INSENSITIVE_LIST_KEYS = {
    'fixed', 'purposes', 'required_fields', 'section_ids', 'table_ids',
    'departments', 'topics', 'allowed_variables', 'exclude_samples',
    'stage_groups', 'precedent_catalog_ids',
}
CONTEXT_REF_FIELDS = {
    'alternative_index', 'section_ids', 'table_ids', 'row_number',
    'reference_query_id', 'exclude_samples', 'projects', 'project_id',
}


def _norm_ratio(val):
    if isinstance(val, dict) and 'numerator' in val and 'denominator' in val:
        try:
            f = Fraction(int(val['numerator']), int(val['denominator']))
            return ('ratio', f.numerator, f.denominator)
        except Exception:
            return val
    return val


def _norm_decimal_str(val):
    if isinstance(val, str):
        try:
            d = Decimal(val)
            if d.is_finite():
                return str(d.normalize())
        except InvalidOperation:
            pass
    return val


def _compare_values(actual, expected, *, key=None, case_meta=None):
    """Compare extracted vs expected intent values with exact financial/unit semantics."""
    case_meta = case_meta or {}
    if key in set(case_meta.get('nonempty_str_fields', [])):
        if isinstance(actual, str) and actual.strip():
            return []
        return [f'{key}: expected non-empty string, got {actual!r}']
    if key in set(case_meta.get('nonempty_list_fields', [])):
        if isinstance(actual, list) and len(actual) > 0:
            return []
        return [f'{key}: expected non-empty list, got {actual!r}']

    if isinstance(expected, dict) and isinstance(actual, dict):
        if 'numerator' in expected and 'denominator' in expected:
            if _norm_ratio(actual) != _norm_ratio(expected):
                return [f'{key}: ratio {actual!r} != {expected!r}']
            return []
        diffs = []
        optional = set(case_meta.get('optional_fields', [])) if key in (None, 'project') else set()
        ignore_step_vars = set(case_meta.get('ignore_step_for_vars', []))
        all_keys = set(expected) | set(actual)
        for k in sorted(all_keys):
            if k in optional and k not in expected:
                continue
            if k in optional and k not in actual:
                continue
            if key == 'objective' and k == 'field' and case_meta.get('allow_objective_fields'):
                if actual.get(k) not in case_meta['allow_objective_fields']:
                    diffs.append(f'objective.field: {actual.get(k)!r} not in {case_meta["allow_objective_fields"]}')
                continue
            if key in ignore_step_vars and k == 'step':
                continue
            if k not in actual:
                # Special case: economic_search default policy spec `{}` vs `{"policy": "default"}`
                if expected[k] == {} and actual.get(k) == {'policy': 'default'}:
                    continue
                diffs.append(f'{k}: missing (expected {expected[k]!r})')
            elif k not in expected:
                # Ignore default empty policy wrapper if comparing root? No, report extra keys.
                diffs.append(f'{k}: unexpected extra {actual[k]!r}')
            else:
                if expected[k] == {} and actual[k] == {'policy': 'default'}:
                    continue
                sub = _compare_values(actual[k], expected[k], key=k, case_meta=case_meta)
                diffs.extend(f'{k}.{d}' if not d.startswith(f'{k}:') else d for d in sub)
        return diffs

    if isinstance(expected, list) and isinstance(actual, list):
        if key == 'constraints':
            if len(actual) != len(expected):
                return [f'constraints: len {len(actual)} != {len(expected)}']
            # Order-insensitive matching of constraint dicts
            remaining = list(actual)
            for exp_item in expected:
                matched_idx = None
                for i, act_item in enumerate(remaining):
                    if not _compare_values(act_item, exp_item, key='constraint', case_meta=case_meta):
                        matched_idx = i
                        break
                if matched_idx is None:
                    return [f'constraints: missing expected {exp_item!r} in {actual!r}']
                remaining.pop(matched_idx)
            return []
        if key == 'projects':
            if len(actual) != len(expected):
                return [f'projects: len {len(actual)} != {len(expected)}']
            remaining = list(actual)
            for exp_item in expected:
                matched_idx = None
                for i, act_item in enumerate(remaining):
                    if not _compare_values(act_item, exp_item, key='project', case_meta=case_meta):
                        matched_idx = i
                        break
                if matched_idx is None:
                    return [f'projects: missing expected {exp_item!r} in {actual!r}']
                remaining.pop(matched_idx)
            return []
        if key in ORDER_INSENSITIVE_LIST_KEYS:
            if set(actual) != set(expected):
                return [f'{key}: {sorted(actual)!r} != {sorted(expected)!r}']
            return []
        if actual != expected:
            return [f'{key}: {actual!r} != {expected!r}']
        return []

    if isinstance(expected, str) and isinstance(actual, str):
        if _norm_decimal_str(actual) == _norm_decimal_str(expected):
            return []
    if actual != expected:
        return [f'{key}: {actual!r} != {expected!r}']
    return []


def _classify_failure(case, actual_disp, actual_intent, actual_reason, diffs):
    exp_disp = case['expected_disposition']
    if actual_disp == 'api_error':
        return 'api_or_parse_error'
    if actual_disp != exp_disp:
        if exp_disp == 'routable' and actual_disp == 'failed':
            return 'validation_failed'
        return 'wrong_disposition'
    if exp_disp != 'routable':
        exp_reason = case.get('expected_reason')
        if exp_reason and actual_reason != exp_reason:
            return 'wrong_reason'
        if case.get('expected_intent') and actual_intent:
            if diffs:
                return 'param_mismatch'
        return None
    if not diffs:
        return None
    diff_text = ' '.join(diffs)
    if any(f in diff_text for f in ('fixed', 'constraints', 'conditions', 'goal')):
        if 'missing' in diff_text:
            return 'condition_omission'
    if any(f in diff_text for f in CONTEXT_REF_FIELDS):
        return 'context_ref_error'
    if any(f in diff_text for f in ('krw', 'bps', 'gfa', 'far', 'bcr', 'lower', 'upper', 'step', 'units', 'months', 'percentile')):
        return 'unit_or_numeric_error'
    return 'param_mismatch'


def _has_silent_omission(case, actual_disp, actual_intent, diffs):
    if not case.get('has_explicit_conditions'):
        return False
    if actual_disp != 'routable':
        return False
    if case['expected_disposition'] != 'routable':
        # Non-routable case with explicit conditions wrongly routed as routable!
        return True
    if not diffs:
        return False
    for d in diffs:
        if any(k in d for k in ('fixed', 'fixed_values', 'constraints', 'goal', 'conditions', 'cohort_filters', 'economic_search', 'unsupported_conditions')):
            if 'missing' in d or '!=' in d:
                return True
    return False


class GeminiMetricsCollector:
    """Wraps requests.post to record exact Vertex AI token usage and call counts."""

    def __init__(self):
        self._orig_post = None
        self.calls = []

    def __enter__(self):
        self._orig_post = requests.post

        def wrapped_post(*args, **kwargs):
            t0 = perf_counter()
            resp = self._orig_post(*args, **kwargs)
            dt_ms = (perf_counter() - t0) * 1000.0
            usage = {}
            if resp.status_code == 200:
                try:
                    usage = resp.json().get('usageMetadata') or {}
                except Exception:
                    usage = {}
            self.calls.append({
                'status_code': resp.status_code,
                'latency_ms': round(dt_ms, 1),
                'prompt_tokens': int(usage.get('promptTokenCount', 0)),
                'output_tokens': int(usage.get('candidatesTokenCount', 0)),
                'thought_tokens': int(usage.get('thoughtsTokenCount', 0)),
                'total_tokens': int(usage.get('totalTokenCount', 0)),
            })
            return resp

        requests.post = wrapped_post
        return self

    def __exit__(self, exc_type, exc, tb):
        if self._orig_post is not None:
            requests.post = self._orig_post


def run_case(case, shared_contexts):
    ctx = deepcopy(shared_contexts[case['context_ref']]) if case.get('context_ref') else deepcopy(case.get('context', {}))
    mode = case.get('mode', 'route_task')

    orig_classify = ax_query._classify_task
    orig_extract = ax_query._extract_inputs
    collector = GeminiMetricsCollector()
    captured_raw = []
    t0 = perf_counter()
    error_detail = None

    def spy_extract(*a, **kw):
        out = orig_extract(*a, **kw)
        captured_raw.append(deepcopy(out))
        return out

    with collector:
        try:
            ax_query._extract_inputs = spy_extract
            if mode == 'resolve_clarification':
                res = ax_query.resolve_clarification(
                    case['answer'],
                    case['pending'],
                    case['old_intent'],
                    case['task'],
                    case['message'],
                    EVIDENCE,
                    context=ctx,
                )
            else:
                def fixed_classify(task, evidence_fields, *, context=None, clarification=None, answer=None):
                    return {
                        'disposition': 'routable',
                        'path': case['executor'],
                        'result_scope': case.get('result_scope'),
                        'clarification': '',
                    }

                ax_query._classify_task = fixed_classify
                res = ax_query.route_task(
                    case['message'],
                    case['task'],
                    EVIDENCE,
                    context=ctx,
                    clarification=case.get('clarification'),
                    answer=case.get('answer'),
                )
        except Exception as exc:
            res = {'disposition': 'api_error', 'reason': f'{type(exc).__name__}: {exc}'}
            error_detail = repr(exc)
        finally:
            ax_query._classify_task = orig_classify
            ax_query._extract_inputs = orig_extract

    total_ms = round((perf_counter() - t0) * 1000.0, 1)
    actual_disp = res.get('disposition')
    actual_intent = res.get('intent')
    actual_reason = res.get('reason')

    diffs = []
    if case.get('expected_intent') is not None and actual_intent is not None:
        diffs = _compare_values(actual_intent, case['expected_intent'], case_meta=case)
    elif case['expected_disposition'] == 'routable' and actual_intent is None:
        diffs = ['intent: missing']

    failure_type = _classify_failure(case, actual_disp, actual_intent, actual_reason, diffs)
    silent_omission = _has_silent_omission(case, actual_disp, actual_intent, diffs)
    passed = failure_type is None

    prompt_tokens = sum(c['prompt_tokens'] for c in collector.calls)
    output_tokens = sum(c['output_tokens'] for c in collector.calls)
    thought_tokens = sum(c['thought_tokens'] for c in collector.calls)
    total_tokens = sum(c['total_tokens'] for c in collector.calls)

    return {
        'id': case['id'],
        'category': case['category'],
        'executor': case['executor'],
        'result_scope': case.get('result_scope'),
        'expected_disposition': case['expected_disposition'],
        'actual_disposition': actual_disp,
        'expected_reason': case.get('expected_reason'),
        'actual_reason': actual_reason,
        'passed': passed,
        'failure_type': failure_type,
        'silent_omission': silent_omission,
        'diffs': diffs,
        'actual_intent': actual_intent,
        'raw_extracted': captured_raw,
        'expected_intent': case.get('expected_intent'),
        'has_explicit_conditions': bool(case.get('has_explicit_conditions')),
        'has_context_ref': bool(case.get('has_context_ref')),
        'latency_ms': total_ms,
        'model_calls': len(collector.calls),
        'prompt_tokens': prompt_tokens,
        'output_tokens': output_tokens,
        'thought_tokens': thought_tokens,
        'total_tokens': total_tokens,
        'error_detail': error_detail,
    }


def _percentile(values, p):
    if not values:
        return 0.0
    s = sorted(values)
    k = max(0, min(len(s) - 1, math.ceil(p / 100.0 * len(s)) - 1))
    return round(s[k], 1)


def aggregate(results):
    n = len(results)
    supported = [r for r in results if r['expected_disposition'] == 'routable']
    non_routable = [r for r in results if r['expected_disposition'] != 'routable']
    cond_supported = [r for r in supported if r['has_explicit_conditions']]
    cond_all = [r for r in results if r['has_explicit_conditions']]
    ctx_ref = [r for r in results if r['has_context_ref']]

    # Legacy JSON metric keys are retained for comparison with archived results.
    # Condition/context metrics count whole-case passes, not individual field matches.
    # A routable result is not evidence that an Executor actually ran.
    exact_match = sum(1 for r in supported if r['passed'])
    val_pass = sum(1 for r in supported if r['actual_disposition'] == 'routable')
    cond_preserved = sum(1 for r in cond_supported if r['passed'])
    ctx_ok = sum(1 for r in ctx_ref if r['passed'])
    boundary_false_exec = sum(1 for r in non_routable if r['actual_disposition'] == 'routable')
    wrong_param_exec = sum(1 for r in supported if r['actual_disposition'] == 'routable' and not r['passed'])
    incorrect_exec = boundary_false_exec + wrong_param_exec
    silent_omissions = sum(1 for r in cond_all if r['silent_omission'])
    overall_pass = sum(1 for r in results if r['passed'])

    latencies = [r['latency_ms'] for r in results]
    failure_counts = Counter(r['failure_type'] for r in results if r['failure_type'])
    by_executor = {}
    exec_groups = defaultdict(list)
    for r in results:
        exec_groups[r['executor']].append(r)
    for ex, items in sorted(exec_groups.items()):
        by_executor[ex] = {
            'total': len(items),
            'passed': sum(1 for x in items if x['passed']),
            'avg_tokens': round(sum(x['total_tokens'] for x in items) / len(items), 1),
            'avg_calls': round(sum(x['model_calls'] for x in items) / len(items), 2),
        }

    def pct(num, den):
        return round(100.0 * num / den, 1) if den else 0.0

    return {
        'total_cases': n,
        'overall_pass': f'{overall_pass}/{n} ({pct(overall_pass, n)}%)',
        'overall_pass_rate': pct(overall_pass, n),
        'exact_param_match': f'{exact_match}/{len(supported)} ({pct(exact_match, len(supported))}%)',
        'exact_param_match_rate': pct(exact_match, len(supported)),
        'explicit_condition_preservation': f'{cond_preserved}/{len(cond_supported)} ({pct(cond_preserved, len(cond_supported))}%)',
        'explicit_condition_preservation_rate': pct(cond_preserved, len(cond_supported)),
        'context_ref_accuracy': f'{ctx_ok}/{len(ctx_ref)} ({pct(ctx_ok, len(ctx_ref))}%)',
        'context_ref_accuracy_rate': pct(ctx_ok, len(ctx_ref)),
        'validation_pass_supported': f'{val_pass}/{len(supported)} ({pct(val_pass, len(supported))}%)',
        'validation_pass_supported_rate': pct(val_pass, len(supported)),
        'incorrect_execution': f'{incorrect_exec}/{n} ({pct(incorrect_exec, n)}%) [boundary={boundary_false_exec}, wrong_param={wrong_param_exec}]',
        'incorrect_execution_rate': pct(incorrect_exec, n),
        'silent_condition_omission': f'{silent_omissions}/{len(cond_all)} ({pct(silent_omissions, len(cond_all))}%)',
        'silent_condition_omission_rate': pct(silent_omissions, len(cond_all)),
        'avg_latency_ms': round(sum(latencies) / n, 1) if n else 0.0,
        'p95_latency_ms': _percentile(latencies, 95),
        'avg_prompt_tokens': round(sum(r['prompt_tokens'] for r in results) / n, 1) if n else 0.0,
        'avg_output_tokens': round(sum(r['output_tokens'] for r in results) / n, 1) if n else 0.0,
        'avg_total_tokens': round(sum(r['total_tokens'] for r in results) / n, 1) if n else 0.0,
        'total_tokens': sum(r['total_tokens'] for r in results),
        'avg_model_calls': round(sum(r['model_calls'] for r in results) / n, 2) if n else 0.0,
        'total_model_calls': sum(r['model_calls'] for r in results),
        'failure_types': dict(failure_counts),
        'by_executor': by_executor,
    }


def print_summary(variant, dataset_name, summary, results, compare_to=None):
    print(f'=== AX Extraction Eval: {variant} ({dataset_name}) ===')
    keys = [
        ('Overall pass', 'overall_pass', 'overall_pass_rate', True),
        ('Exact param match (supported)', 'exact_param_match', 'exact_param_match_rate', True),
        ('Condition-case pass (supported)', 'explicit_condition_preservation', 'explicit_condition_preservation_rate', True),
        ('Context/reference-case pass', 'context_ref_accuracy', 'context_ref_accuracy_rate', True),
        ('Validation pass (supported)', 'validation_pass_supported', 'validation_pass_supported_rate', True),
        ('Incorrect routing acceptance', 'incorrect_execution', 'incorrect_execution_rate', False),
        ('Silent cond omission', 'silent_condition_omission', 'silent_condition_omission_rate', False),
    ]
    for label, text_k, num_k, _ in keys:
        delta = ''
        if compare_to and num_k in compare_to:
            d = round(summary[num_k] - compare_to[num_k], 1)
            sign = '+' if d > 0 else ''
            delta = f'  (delta: {sign}{d}pp)'
        print(f'  {label:32s}: {summary[text_k]}{delta}')

    tok_delta = ''
    lat_delta = ''
    if compare_to:
        td = round(summary['avg_total_tokens'] - compare_to['avg_total_tokens'], 1)
        ld = round(summary['avg_latency_ms'] - compare_to['avg_latency_ms'], 1)
        tok_delta = f' (delta: {td:+.1f})'
        lat_delta = f' (delta: {ld:+.1f}ms)'
    print(f"  {'Avg / P95 latency (ms)':32s}: {summary['avg_latency_ms']} / {summary['p95_latency_ms']}{lat_delta}")
    print(f"  {'Avg tokens (in/out/total)':32s}: {summary['avg_prompt_tokens']} / {summary['avg_output_tokens']} / {summary['avg_total_tokens']}{tok_delta}")
    print(f"  {'Total calls / total tokens':32s}: {summary['total_model_calls']} calls / {summary['total_tokens']} tokens (avg {summary['avg_model_calls']}/req)")
    if summary['failure_types']:
        print(f"  {'Failure types':32s}: {summary['failure_types']}")
    print('  By executor:')
    for ex, info in summary['by_executor'].items():
        print(f"    {ex:22s}: {info['passed']}/{info['total']} pass | avg {info['avg_tokens']} tok | {info['avg_calls']} calls")

    failures = [r for r in results if not r['passed']]
    if failures:
        print(f'  Failures ({len(failures)}):')
        for f in failures:
            diff_str = '; '.join(f['diffs'][:3])
            print(f"    - {f['id']} [{f['failure_type']}]: exp={f['expected_disposition']} act={f['actual_disposition']} reason={f['actual_reason']} | {diff_str}")
    else:
        print('  Failures: NONE')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dataset', choices=['dev', 'holdout'], default='dev')
    parser.add_argument('--variant', required=True)
    parser.add_argument('--compare', help='Path to previous/baseline result JSON')
    parser.add_argument('--cases', help='Comma-separated subset of case IDs to run')
    parser.add_argument('--out-dir', default=str(Path(__file__).resolve().parent / 'results'))
    args = parser.parse_args()

    if not os.environ.get('GOOGLE_CLOUD_PROJECT'):
        os.environ['GOOGLE_CLOUD_PROJECT'] = 'project-a18b2937-3ade-4fec-ac8'

    base_dir = Path(__file__).resolve().parent
    data = json.loads((base_dir / f'{args.dataset}_cases.json').read_text(encoding='utf-8'))
    cases = data['cases']
    if args.cases:
        wanted = {c.strip() for c in args.cases.split(',') if c.strip()}
        cases = [c for c in cases if c['id'] in wanted]

    results = [run_case(c, data.get('shared_contexts', {})) for c in cases]
    summary = aggregate(results)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f'{args.dataset}_{args.variant}.json'
    out_path.write_text(json.dumps({
        'variant': args.variant,
        'dataset': args.dataset,
        'model': os.environ.get('AX_GEMINI_MODEL', ax_gemini.DEFAULT_MODEL),
        'summary': summary,
        'results': results,
    }, ensure_ascii=False, indent=2), encoding='utf-8')

    compare_summary = None
    if args.compare and Path(args.compare).exists():
        compare_summary = json.loads(Path(args.compare).read_text(encoding='utf-8')).get('summary')

    print_summary(args.variant, args.dataset, summary, results, compare_to=compare_summary)
    print(f'Saved: {out_path}')


if __name__ == '__main__':
    main()
