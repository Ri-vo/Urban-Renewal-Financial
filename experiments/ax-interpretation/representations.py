"""Three input representations (A, B, C) for AX Interpretation Research (Phase 1).

All three representations produce:
  {
    "payload": <JSON-serializable dict sent to Gemini>,
    "evidence_index": { "E01": {...}, ... }  # stable ID -> source evidence metadata for validation
  }

Representation A (existing_json):
  Minimal transformation over existing report/task JSON. Preserves raw table rows
  and result structures without semantic normalization, only removing duplicate
  `snapshot` when `report` is present and UI-only `display_columns` / `charts`.

Representation B (compact_json):
  Preserves existing meaningful table/result structures while deterministically
  removing duplicate display/raw fields, technical hashes/provenance blobs,
  and raw P33 period-by-period dumps embedded inside risk rows. Retains all
  metrics, units, scopes, limitations, missing inputs, stale flags, and
  heterogeneous executor outputs.

Representation C (semantic_context):
  Lightweight semantic projection reusing `services.ax.documents.evidence_catalog`
  when a Standard Review snapshot exists, plus a conservative domain projector
  for standalone / Extension AX executor outputs.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from services.ax import documents as ax_documents
from services.ax import review as ax_review


TECH_BLOAT_KEYS = {
    'candidate_input_hash', 'candidate_binding', 'baseline_provenance',
    'baseline_binding', 'input_snapshot_hash', 'operation_id', 'snapshot_hash',
    'approval', 'display_columns', 'source_table_id', 'binding', 'operation',
    'alternative_ref', 'plan_id', 'evidence_ids', 'source_version',
    'display_label', 'display_status', 'display_unit', 'display_scope',
    'display_definition', 'display_missing_inputs', 'display_producer_scope',
    'display_components', 'display_per_member', 'display_comparison',
    'display_goal_checks',
}

# Heavy nested P33 raw calculation dumps inside risk_sensitivity / risk_reverse rows
HEAVY_ROW_SUBTREES = {'baseline', 'alternative', 'result', 'periods', 'pre_financing_summary'}


class _RefCounter:
    def __init__(self):
        self.n = 0
        self.index = {}

    def next_id(self, summary: dict) -> str:
        self.n += 1
        eid = f'E{self.n:02d}'
        self.index[eid] = summary
        return eid


def _compact_value(val, depth=0):
    if depth > 4:
        return '...'
    if isinstance(val, dict):
        out = {}
        for k, v in val.items():
            if k in TECH_BLOAT_KEYS or k in HEAVY_ROW_SUBTREES:
                continue
            if v is None or v == [] or v == {}:
                continue
            out[k] = _compact_value(v, depth + 1)
        return out
    if isinstance(val, list):
        return [_compact_value(x, depth + 1) for x in val[:25]]
    return val


def _summarize_risk_row(row: dict) -> dict:
    """Keep scenario label, terms, status, scope, comparison metrics, goal_checks, limitation; drop raw P33 dumps."""
    keep = {}
    for k in ('scenario_label', 'kind', 'variable', 'status', 'analysis_status',
              'scope', 'fixed_conditions', 'terms', 'reference_goal',
              'price_adjustment_percent', 'additional_cost_krw', 'limitation',
              'reason', 'stale', 'replacement_reason'):
        if row.get(k) not in (None, [], {}):
            keep[k] = row[k]
    # Compact comparison rows if present
    comp = row.get('comparison')
    if isinstance(comp, list) and comp:
        keep['comparison'] = [
            {ck: cv for ck, cv in c.items()
             if ck in ('metric', 'label', 'baseline', 'alternative', 'delta', 'unit', 'reason') and cv is not None}
            for c in comp[:10]
        ]
    # Extract compact points from sensitivity result if comparison absent
    res = row.get('result')
    if isinstance(res, dict) and not comp:
        pts = res.get('points') or []
        if pts:
            compact_pts = []
            for pt in pts[:6]:
                p_metrics = {
                    mk: {k: mv.get(k) for k in ('baseline', 'alternative', 'delta', 'reason') if mv.get(k) is not None}
                    for mk, mv in (pt.get('metrics') or {}).items()
                    if mk in ('revenue', 'cost_before_finance', 'finance_cost',
                              'scoped_margin_after_finance', 'maximum_cash_deficit',
                              'construction_cost_coverage_ratio')
                }
                compact_pts.append({
                    'label': pt.get('label') or pt.get('shock') or pt.get('delta_bps') or pt.get('value'),
                    'metrics': p_metrics,
                })
            keep['points'] = compact_pts
    if row.get('goal_checks'):
        keep['goal_checks'] = [
            {gk: gv for gk, gv in g.items() if gk in ('metric', 'op', 'target', 'actual', 'met', 'status', 'reason') and gv is not None}
            for g in row['goal_checks']
        ]
    return keep


def _compact_table(table: dict, refs: _RefCounter) -> dict | None:
    tid = table.get('id', 'table')
    title = table.get('title', tid)
    rows = table.get('rows') or []
    note = table.get('note')
    status = table.get('display_status')
    reason = table.get('display_reason')

    if not rows:
        if status or reason or note:
            eid = refs.next_id({'table': tid, 'title': title, 'status': status, 'reason': reason})
            return {
                'evidence_id': eid,
                'table_id': tid,
                'title': title,
                'empty': True,
                **({'status': status} if status else {}),
                **({'reason': reason} if reason else {}),
            }
        return None

    # Special compacting for 66-row sale_price table -> group by type_id (preserves all housing types & price ranges)
    if tid == 'development_sale_price' and len(rows) > 15:
        by_type = {}
        for r in rows:
            t_id = str(r.get('type_id') or r.get('housing_type') or 'unknown')
            entry = by_type.setdefault(t_id, {'type_id': t_id, 'floors': 0, 'total_units': 0, 'prices': []})
            entry['floors'] += 1
            if isinstance(r.get('units'), int):
                entry['total_units'] += r['units']
            if r.get('price_krw') is not None:
                try:
                    entry['prices'].append(int(r['price_krw']))
                except Exception:
                    pass
        compact_rows = []
        for t_id, info in by_type.items():
            eid = refs.next_id({'table': tid, 'type_id': t_id, 'units': info['total_units'],
                                'min_price_krw': min(info['prices']) if info['prices'] else None,
                                'max_price_krw': max(info['prices']) if info['prices'] else None})
            compact_rows.append({
                'evidence_id': eid,
                'type_id': t_id,
                'units': info['total_units'],
                'floor_rows': info['floors'],
                'min_price_krw': min(info['prices']) if info['prices'] else None,
                'max_price_krw': max(info['prices']) if info['prices'] else None,
                'unit': 'KRW_per_dwelling',
            })
        return {'table_id': tid, 'title': title, 'grouped_by': 'type_id', 'total_raw_rows': len(rows), 'rows': compact_rows}

    # Skip redundant next_checks if priority_checks exists (cap next_checks to top 12)
    max_rows = 12 if tid in ('next_checks', 'risk_assumptions') else 30
    compact_rows = []
    for r in rows[:max_rows]:
        if tid in ('risk_sensitivity', 'risk_reverse'):
            cr = _summarize_risk_row(r)
        elif tid in ('priority_checks', 'next_checks'):
            cr = {k: r[k] for k in ('priority', 'field', 'label', 'state', 'status', 'reason',
                                    'scope', 'affected_metrics', 'missing_inputs')
                  if r.get(k) not in (None, [], {})}
        else:
            cr = _compact_value(r)
        eid = refs.next_id({'table': tid, 'row': cr})
        compact_rows.append({'evidence_id': eid, **cr})

    out = {'table_id': tid, 'title': title, 'rows': compact_rows}
    if len(rows) > max_rows:
        out['total_rows'] = len(rows)
        out['truncated_rows'] = len(rows) - max_rows
    if note:
        out['note'] = note
    return out


# ======================================================================
# Representation A: Existing Report / Result JSON (minimal transformation)
# ======================================================================
def build_rep_a(case: dict) -> dict:
    payload = case['payload']
    refs = _RefCounter()

    out = {
        'objective': payload.get('objective'),
        'conditions': payload.get('conditions') or [],
        'status': payload.get('status') or (payload.get('global_result') or {}).get('status'),
    }

    if 'global_result' in payload:
        gr = deepcopy(payload['global_result'])
        tagged_tables = []
        for t in gr.get('tables') or []:
            t_copy = {k: v for k, v in t.items() if k != 'display_columns'}
            t_copy['rows'] = [{'evidence_id': refs.next_id({'table': t.get('id'), 'row': r}), **r}
                              for r in (t.get('rows') or [])]
            if not t_copy['rows']:
                t_copy['evidence_id'] = refs.next_id({'table': t.get('id'), 'status': t.get('display_status')})
            tagged_tables.append(t_copy)
        gr['tables'] = tagged_tables
        if gr.get('limitations'):
            gr['limitations'] = [{'evidence_id': refs.next_id({'limitation': lim}), 'text': lim}
                                 for lim in gr['limitations']]
        if gr.get('profiles'):
            gr['profiles'] = [{'evidence_id': refs.next_id({'profile': p.get('label'), 'status': p.get('status')}), **p}
                              for p in gr['profiles']]
        out['global_result'] = gr
        return {'payload': out, 'evidence_index': refs.index}

    review = payload.get('review')
    if review:
        rep = review.get('report') or {}
        tables = []
        for t in rep.get('tables') or []:
            t_copy = {k: v for k, v in t.items() if k != 'display_columns'}
            rows = t.get('rows') or []
            if rows:
                t_copy['rows'] = [{'evidence_id': refs.next_id({'table': t.get('id'), 'row_keys': list(r.keys())[:6]}), **r}
                                  for r in rows]
            else:
                t_copy['evidence_id'] = refs.next_id({'table': t.get('id'), 'empty': True, 'reason': t.get('display_reason')})
            tables.append(t_copy)
        out['review'] = {
            'title': rep.get('title'),
            'section_updates': review.get('section_updates') or {},
            'tables': tables,
        }

    # Include task results (skip duplicating full review snapshot/report already in out['review'])
    tasks = []
    for item in payload.get('results') or []:
        t_entry = {
            'evidence_id': refs.next_id({'query_id': item.get('query_id'), 'path': item.get('path'),
                                         'status': item.get('status'), 'reason': item.get('reason')}),
            'query_id': item.get('query_id'),
            'query': item.get('query'),
            'path': item.get('path'),
            'status': item.get('status'),
            'reason': item.get('reason'),
            'clarification': item.get('clarification'),
        }
        if item.get('path') != 'review' or not review:
            if item.get('tables'):
                t_tables = []
                for tbl in item['tables']:
                    tc = {k: v for k, v in tbl.items() if k != 'display_columns'}
                    tc['rows'] = [{'evidence_id': refs.next_id({'task': item.get('query_id'), 'table': tbl.get('id')}), **r}
                                  for r in (tbl.get('rows') or [])]
                    t_tables.append(tc)
                t_entry['tables'] = t_tables
            res = item.get('result')
            if isinstance(res, dict):
                t_entry['result'] = {k: v for k, v in res.items() if k not in ('snapshot', 'report')}
        tasks.append(t_entry)
    out['results'] = tasks
    return {'payload': out, 'evidence_index': refs.index}


# ======================================================================
# Representation B: Compact Report / Result JSON
# ======================================================================
def build_rep_b(case: dict) -> dict:
    payload = case['payload']
    refs = _RefCounter()

    out = {
        'objective': payload.get('objective'),
        'conditions': payload.get('conditions') or [],
        'status': payload.get('status') or (payload.get('global_result') or {}).get('status'),
    }

    if 'global_result' in payload:
        gr = payload['global_result']
        compact_tables = []
        for t in gr.get('tables') or []:
            ct = _compact_table(t, refs)
            if ct:
                compact_tables.append(ct)
        limitations = []
        for lim in gr.get('limitations') or []:
            eid = refs.next_id({'limitation': lim})
            limitations.append({'evidence_id': eid, 'text': lim})
        profiles = []
        for p in gr.get('profiles') or []:
            cp = _compact_value(p)
            eid = refs.next_id({'profile': cp.get('label'), 'status': cp.get('status'), 'reason': cp.get('reason')})
            profiles.append({'evidence_id': eid, **cp})
        out['global_result'] = {
            'path': gr.get('path'),
            'status': gr.get('status'),
            'reason': gr.get('reason'),
            'profiles': profiles,
            'tables': compact_tables,
            'limitations': limitations,
        }
        return {'payload': out, 'evidence_index': refs.index}

    review = payload.get('review')
    if review:
        rep = review.get('report') or {}
        sec_updates = review.get('section_updates') or {}
        stale_sections = [
            {'evidence_id': refs.next_id({'stale_section': sec, **info}), 'section': sec, **info}
            for sec, info in sec_updates.items() if info.get('stale')
        ]
        # Skip duplicate summary/detail tables when higher-signal tables already carry the info
        skip_tables = {'development_quantity_evidence', 'risk_assumptions'}
        compact_tables = []
        for t in rep.get('tables') or []:
            if t.get('id') in skip_tables:
                continue
            ct = _compact_table(t, refs)
            if ct:
                compact_tables.append(ct)
        out['review'] = {
            'title': rep.get('title'),
            **({'stale_sections': stale_sections} if stale_sections else {}),
            'tables': compact_tables,
        }

    tasks = []
    for item in payload.get('results') or []:
        t_eid = refs.next_id({'query_id': item.get('query_id'), 'path': item.get('path'),
                              'status': item.get('status'), 'reason': item.get('reason')})
        t_entry = {
            'evidence_id': t_eid,
            'query_id': item.get('query_id'),
            'query': item.get('query'),
            'path': item.get('path'),
            'status': item.get('status'),
            **({'reason': item['reason']} if item.get('reason') else {}),
            **({'clarification': item['clarification']} if item.get('clarification') else {}),
        }
        if item.get('path') != 'review' or not review:
            if item.get('tables'):
                t_tables = [ct for tbl in item['tables'] if (ct := _compact_table(tbl, refs))]
                if t_tables:
                    t_entry['tables'] = t_tables
            res = item.get('result')
            if isinstance(res, dict):
                # Keep compact metadata/limitations/missing_inputs/market_reference_note not in tables
                extra = {}
                for k in ('reason', 'missing_inputs', 'limitations', 'search_outcome', 'search_completeness',
                          'counts', 'fixed_conditions', 'fixed_value_checks', 'goal_checks',
                          'exception_basis', 'public_contribution_notes', 'rental_obligation_notes',
                          'market_reference_note', 'outcomes', 'requested_conditions'):
                    if res.get(k) not in (None, [], {}):
                        extra[k] = _compact_value(res[k])
                if extra:
                    extra_eid = refs.next_id({'task': item.get('query_id'), 'extra': extra})
                    t_entry['result_summary'] = {'evidence_id': extra_eid, **extra}
                # Standalone diagnose/adjust tasks may omit rendered `tables`; preserve their analytical payloads.
                if not item.get('tables'):
                    if isinstance(res.get('baseline_metrics'), dict):
                        bm = {k: v for k, v in res['baseline_metrics'].items() if v is not None}
                        if bm:
                            bm_eid = refs.next_id({'task': item.get('query_id'), 'baseline_metrics': bm})
                            t_entry['baseline_metrics'] = {'evidence_id': bm_eid, **bm}
                    for field in ('sensitivity_results', 'reverse_results'):
                        rows_f = res.get(field) or []
                        if rows_f:
                            t_entry[field] = [
                                {'evidence_id': refs.next_id({'task': item.get('query_id'), 'field': field, 'row': (sr := _summarize_risk_row(r))}), **sr}
                                for r in rows_f[:10]
                            ]
                    if res.get('research_priorities'):
                        t_entry['research_priorities'] = [
                            {'evidence_id': refs.next_id({'task': item.get('query_id'), 'priority': p.get('priority'), 'field': p.get('field')}),
                             **{k: p[k] for k in ('priority', 'field', 'label', 'reason', 'affected_metrics') if p.get(k) not in (None, [], {})}}
                            for p in res['research_priorities'][:10]
                        ]
                    if res.get('metric_gaps'):
                        mg_eid = refs.next_id({'task': item.get('query_id'), 'metric_gaps': res['metric_gaps']})
                        t_entry['metric_gaps'] = {'evidence_id': mg_eid, 'items': _compact_value(res['metric_gaps'])}
        tasks.append(t_entry)
    out['results'] = tasks
    return {'payload': out, 'evidence_index': refs.index}


# ======================================================================
# Representation C: Semantic Interpretation Context
# ======================================================================
def build_rep_c(case: dict) -> dict:
    payload = case['payload']
    refs = _RefCounter()

    project_info = {}
    stale_sections = []
    domain_buckets = {}
    alternatives = []
    priority_checks = []

    def add_fact(domain: str, label: str, value, *, unit=None, status=None, scope=None,
                 limitation=None, reason=None, missing_inputs=None):
        eid = refs.next_id({'domain': domain, 'label': label, 'value': value, 'unit': unit,
                            'status': status, 'scope': scope, 'reason': reason})
        fact = {'id': eid, 'label': label, 'value': value}
        if unit:
            fact['unit'] = unit
        if status:
            fact['status'] = status
        if scope:
            fact['scope'] = scope
        if limitation:
            fact['limitation'] = limitation
        if reason:
            fact['reason'] = reason
        if missing_inputs:
            fact['missing_inputs'] = missing_inputs
        bucket = domain_buckets.setdefault(domain, {'domain': domain, 'facts': [], 'limitations': []})
        bucket['facts'].append(fact)
        return eid

    def add_limitation(domain: str, text: str):
        bucket = domain_buckets.setdefault(domain, {'domain': domain, 'facts': [], 'limitations': []})
        if text and text not in bucket['limitations']:
            bucket['limitations'].append(text)

    if 'global_result' in payload:
        gr = payload['global_result']
        for p in gr.get('profiles') or []:
            add_fact('comparison', p.get('label') or '사업지', p.get('status'),
                     status=p.get('status'), reason=p.get('reason'))
        for tbl in gr.get('tables') or []:
            for r in (tbl.get('rows') or [])[:20]:
                cr = _compact_value(r)
                add_fact('comparison', f"{tbl.get('title', tbl.get('id'))}", cr,
                         status=r.get('status') or gr.get('status'), scope='cross_project_comparison')
        for lim in gr.get('limitations') or []:
            add_limitation('comparison', lim)
    else:
        review = payload.get('review')
        if review and review.get('snapshot'):
            snap = review['snapshot']
            updates = review.get('section_updates') or {}
            for sec, info in updates.items():
                if info.get('stale'):
                    eid = refs.next_id({'stale_section': sec, **info})
                    stale_sections.append({'id': eid, 'section': sec, 'reason': info.get('reason')})
            # Project profile
            for r in (snap.get('sections', {}).get('profile') or {}).get('rows') or []:
                if r.get('value') not in (None, '', [], {}):
                    project_info[r.get('field')] = r.get('value')
            if (snap.get('sections', {}).get('profile') or {}).get('identity_status') == 'conflicting':
                project_info['identity_status'] = 'conflicting'
            # Reuse existing `services.ax.documents.evidence_catalog`!
            cat = ax_documents.evidence_catalog(snap, updates)
            group_to_domain = {'design': 'development', 'cost': 'construction', 'finance': 'economics', 'legal': 'legal'}
            for grp, items in cat.items():
                dom = group_to_domain.get(grp, grp)
                for it in items:
                    if it.get('priority') == 'P1':
                        eid = refs.next_id({'priority_check': it.get('label'), 'reason': it.get('reason')})
                        priority_checks.append({
                            'id': eid, 'priority': 'P1', 'domain': dom,
                            'label': it.get('label'), 'reason': it.get('reason'),
                            'missing_inputs': it.get('missing_inputs'),
                        })
                    else:
                        add_fact(
                            dom, it.get('label', ''), it.get('value'),
                            unit=it.get('unit'), status=it.get('kind'),
                            scope=it.get('scope'),
                            limitation='; '.join(it['limitations']) if isinstance(it.get('limitations'), list) and it['limitations'] else None,
                            reason=it.get('reason'),
                            missing_inputs=it.get('missing_inputs'),
                        )
            # Also add explicit limitations from snapshot
            for lim in (snap.get('sections', {}).get('limitations') or []):
                add_limitation(lim.get('section', 'general'), f"{lim.get('reason')} ({lim.get('status', '')})".strip())

        # Project standalone / composite tasks
        for item in payload.get('results') or []:
            path = item.get('path') or 'task'
            st = item.get('status')
            if path == 'review' and review:
                continue
            if st in ('blocked', 'failed', 'infeasible', 'insufficient_evidence', 'unsupported', 'needs_clarification'):
                add_fact(
                    path, item.get('query', path), None,
                    status=st, reason=item.get('reason') or item.get('clarification'),
                    missing_inputs=(item.get('result') or {}).get('missing_inputs'),
                )
            for tbl in item.get('tables') or []:
                tid = tbl.get('id', '')
                for r in (tbl.get('rows') or [])[:15]:
                    if tid in ('risk_sensitivity', 'risk_reverse'):
                        cr = _summarize_risk_row(r)
                        eid = refs.next_id({'table': tid, 'alt': cr})
                        alternatives.append({'id': eid, 'type': tid, **cr})
                    else:
                        cr = _compact_value(r)
                        add_fact(path, f"{tbl.get('title', tid)}", cr,
                                 status=r.get('status') or st, scope=r.get('scope'))
            res = item.get('result') or {}
            if isinstance(res, dict):
                if res.get('market_reference_note'):
                    mr = res['market_reference_note']
                    add_fact('market', '주변 참고 거래가', mr, status=mr.get('status'),
                             scope=mr.get('scope'), limitation=mr.get('limitation'))
                if res.get('exception_basis'):
                    add_fact('legal', '특례 가정 근거', res['exception_basis'],
                             status='conditional_assumption', scope='unadopted_exception_alternative',
                             limitation='법령 적합성·인허가 확정 아님')
                if not item.get('tables'):
                    if isinstance(res.get('baseline_metrics'), dict):
                        for mk, mv in res['baseline_metrics'].items():
                            if mv is not None:
                                lbl, unit = ax_review.METRICS.get(mk, (mk, None))
                                add_fact('economics', lbl, mv, unit=unit, status='calculated', scope='current_session')
                    for field in ('sensitivity_results', 'reverse_results'):
                        for r in (res.get(field) or [])[:10]:
                            cr = _summarize_risk_row(r)
                            eid = refs.next_id({'field': field, 'alt': cr})
                            alternatives.append({'id': eid, 'type': field, **cr})
                    for p in (res.get('research_priorities') or [])[:10]:
                        eid = refs.next_id({'priority_check': p.get('field'), 'reason': p.get('reason')})
                        priority_checks.append({
                            'id': eid, 'priority': p.get('priority'), 'domain': 'economics',
                            'label': p.get('label') or p.get('field'), 'reason': p.get('reason'),
                            'affected_metrics': p.get('affected_metrics'),
                        })
                    if res.get('metric_gaps'):
                        add_fact('economics', '미산정 지표', _compact_value(res['metric_gaps']), status='missing')
                for lim in res.get('limitations') or []:
                    add_limitation(path, str(lim))

    out = {
        'objective': payload.get('objective'),
        'requested_conditions': payload.get('conditions') or [],
        'overall_status': payload.get('status') or (payload.get('global_result') or {}).get('status'),
        'project': project_info,
        **({'stale_sections': stale_sections} if stale_sections else {}),
        'results': list(domain_buckets.values()),
        **({'alternatives': alternatives} if alternatives else {}),
        **({'priority_checks': priority_checks} if priority_checks else {}),
    }
    return {'payload': out, 'evidence_index': refs.index}


BUILDERS = {
    'A': build_rep_a,
    'B': build_rep_b,
    'C': build_rep_c,
}
