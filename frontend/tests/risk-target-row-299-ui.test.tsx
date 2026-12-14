import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create } from 'react-test-renderer';
import { webcrypto } from 'node:crypto';
import { RiskWorkspace } from '../src/features/risk/RiskWorkspace';
import { reviewState } from '../src/state';

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
if (!globalThis.crypto) Object.defineProperty(globalThis, 'crypto', { value: webcrypto });

const rows = [
  { row_id: 'A-1F', type_id: 'A', floor: '1층', units: 10, price_krw: 1000 },
  { row_id: 'A-2F', type_id: 'A', floor: '2층', units: 30, price_krw: 1100 },
];
const session = {
  session_id: 's', event_version: 1,
  view: { mapping: { site_id: 'site' }, request: { scenario: { price_rows: rows }, finance: { loan: {} } } },
} as any;
const baseline = { run: { comparison_basis: { coverage: 'declared_complete', interest_mode: 'opening_balance_rate' } } };
const metric = (base: number, alternative: number) => ({ baseline: base, alternative, delta: alternative - base, reason: null });

test('#299 several price rows: the chosen row is sent, disclosed, and a new choice hides the old result', async () => {
  const original = reviewState.currentResult;
  (reviewState as any).currentResult = () => ({ status: 'calculated', periods: null, economics: { scoped_margin_after_finance: 43_000 }, maximum_cash_deficit: 0 });
  const sent: any[] = [];
  const api = new Proxy({
    riskBaseline: async () => baseline,
    runRisk: async (_s: unknown, _b: unknown, request: any) => {
      sent.push(request);
      return {
        baseline, operation_id: request.operation_id, variable: 'sale_price', goal: null, scope: 'scenario_only',
        row_id: request.row_id ?? null, target_row: { row_id: 'A-2F', type_id: 'A', floor: '2층', units: 30 },
        state: 'finished', boundary_candidate: null,
        // 손계산: 2층만 1,100 → 990. 10×1,000 + 30×990 = 39,700 (기준 43,000).
        points: [{ value: 990, baseline_value: 1100, unit: 'KRW/unit', state: 'calculated', reason: null, run_id: 'r', run: {},
          metrics: { scoped_margin_after_finance: metric(43_000, 39_700), maximum_cash_deficit: metric(0, 0),
            first_shortfall_month: { baseline: null, alternative: null } }, monthly_deficits: [] }],
      };
    },
  }, { get: (target: any, key) => target[key] ?? (async () => ({ items: [], total: 0 })) });
  try {
    let r: any;
    await act(async () => { r = create(<RiskWorkspace api={api} session={session} />); });
    const rowSelect = () => r.root.findAllByType('select').find((s: any) => s.props['aria-labelledby'] === 'risk-row-label');
    assert.ok(rowSelect(), 'a row selector appears for two rows');
    assert.deepEqual(rowSelect().findAllByType('option').map((o: any) => o.props.children.join('')), ['A-1F · A · 1층 · 10세대', 'A-2F · A · 2층 · 30세대']);
    await act(async () => { rowSelect().props.onChange({ target: { value: 'A-2F' } }); });
    assert.ok(JSON.stringify(r.toJSON()).includes('현재 기준값 · ","1100 원/세대'));
    await act(async () => { r.root.findByType('textarea').props.onChange({ target: { value: '990' } }); });
    await act(async () => { r.root.findAllByType('form').find((f: any) => f.findAllByType('textarea').length).props.onSubmit({ preventDefault() {} }); await Promise.resolve(); await Promise.resolve(); });
    assert.equal(sent[0].row_id, 'A-2F');
    assert.deepEqual(sent[0].values, [990]);
    const shown = JSON.stringify(r.toJSON());
    assert.match(shown, /선택한 가격 행 \(A-2F · A · 2층\) · 30세대/);
    assert.equal(r.root.findAllByProps({ 'aria-label': '민감도 계산 결과' }).length, 1);
    await act(async () => { rowSelect().props.onChange({ target: { value: 'A-1F' } }); });
    assert.equal(r.root.findAllByProps({ 'aria-label': '민감도 계산 결과' }).length, 0);
    assert.equal(r.root.findByType('textarea').props.value, '');
    assert.ok(JSON.stringify(r.toJSON()).includes('현재 기준값 · ","1000 원/세대'));
    await act(async () => r.unmount());
  } finally {
    (reviewState as any).currentResult = original;
  }
});

test('#299 a single price row keeps the previous form without a row selector or row_id', async () => {
  const original = reviewState.currentResult;
  (reviewState as any).currentResult = () => ({ status: 'calculated', periods: null, economics: { scoped_margin_after_finance: 0 }, maximum_cash_deficit: 0 });
  const single = { ...session, view: { ...session.view, request: { ...session.view.request, scenario: { price_rows: [rows[0]] } } } };
  const api = new Proxy({ riskBaseline: async () => baseline }, { get: (target: any, key) => target[key] ?? (async () => ({ items: [], total: 0 })) });
  try {
    let r: any;
    await act(async () => { r = create(<RiskWorkspace api={api} session={single} />); });
    assert.equal(r.root.findAllByType('select').filter((s: any) => s.props['aria-labelledby'] === 'risk-row-label').length, 0);
    assert.match(JSON.stringify(r.toJSON()), /첫 번째 가격 행 \(A-1F · A · 1층\) · 10세대만 변경/);
    await act(async () => r.unmount());
  } finally {
    (reviewState as any).currentResult = original;
  }
});


test('#485 scenario parameters remain editable while upstream drafts block execution', async () => {
  const original = reviewState.currentResult;
  (reviewState as any).currentResult = () => ({ status: 'calculated', periods: null, economics: { scoped_margin_after_finance: 0 }, maximum_cash_deficit: 0 });
  let calls = 0;
  const api = new Proxy({ runRisk: async () => { calls++; } }, { get: (target: any, key) => target[key] ?? (async () => ({ items: [], total: 0 })) });
  let r: any;
  try {
    await act(async () => { r = create(<RiskWorkspace api={api} session={session} draftBlocked />); });
    const form = () => r.root.findAllByType('form').find((f: any) => f.findAllByType('textarea').length);
    assert.equal(form().findByType('fieldset').props.disabled, false);
    await act(async () => { form().findByType('textarea').props.onChange({ target: { value: '999' } }); });
    assert.equal(form().findByType('button').props.disabled, true);
    await act(async () => { form().props.onSubmit({ preventDefault() {} }); });
    assert.equal(calls, 0);
    await act(async () => { r.update(<RiskWorkspace api={api} session={session} draftBlocked busy />); });
    assert.equal(form().findByType('fieldset').props.disabled, true);
    assert.equal(form().findByType('textarea').props.value, '999');
    await act(async () => { r.unmount(); });
  } finally { (reviewState as any).currentResult = original; }
});
