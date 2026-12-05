import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create } from 'react-test-renderer';
import { webcrypto } from 'node:crypto';
import { RiskWorkspace } from '../src/features/risk/RiskWorkspace';
import { riskMetricsSchema, shortfallStatusMatches } from '../src/features/risk/risk-contract';
import { reviewState } from '../src/state';

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
if (!globalThis.crypto) Object.defineProperty(globalThis, 'crypto', { value: webcrypto });

const hash = 'a'.repeat(64);
const run = { revision: 1, request_sequence: 1, source_snapshot: 's', source_mode: 'recorded', mapping: {}, binding: {},
  comparison_basis: {} } as const;
const metric = (base: number | null, alternative: number | null, reason: string | null = null) =>
  ({ baseline: base, alternative, delta: base === null || alternative === null ? null : alternative - base, reason });

function point(firstShortfall: object, status?: object, monthly: object[] = []) {
  return { value: 990, baseline_value: 1100, unit: 'KRW/unit', state: 'calculated', reason: null, run_id: hash, run,
    metrics: { scoped_margin_after_finance: metric(43_000, 39_700), maximum_cash_deficit: metric(0, 0),
      first_shortfall_month: firstShortfall, ...(status ? { first_shortfall_status: status } : {}) },
    monthly_deficits: monthly };
}

const group = (points: object[]) => ({
  baseline: { session_id: 's', event_version: 1, run_id: hash, run }, operation_id: 'o'.repeat(8),
  variable: 'sale_price', goal: null, scope: 'scenario_only', row_id: null, target_row: null,
  state: 'finished', boundary_candidate: null, points,
});

test('#354 risk replies parse with or without first_shortfall_status; unknown statuses are rejected', () => {
  const months = { baseline: null, alternative: '2026-11' };
  const parse = (status?: object) => riskMetricsSchema.safeParse(point(months, status).metrics);
  const without = parse();
  assert.ok(without.success, JSON.stringify(without.error?.issues));
  assert.equal(without.data?.first_shortfall_status, undefined);
  assert.ok(parse({ baseline: 'no_shortfall', alternative: 'shortfall' }).success);
  assert.equal(parse({ baseline: 'none', alternative: 'shortfall' }).success, false);
  assert.equal(parse({ baseline: 'no_shortfall' }).success, false);
});

test('#354 a status must agree with its month and with whether the series was calculated', () => {
  const both = { baseline: true, alternative: true };
  assert.ok(shortfallStatusMatches({ baseline: null, alternative: null }, undefined, both), 'older servers omit it');
  assert.ok(shortfallStatusMatches({ baseline: null, alternative: '2026-11' },
    { baseline: 'no_shortfall', alternative: 'shortfall' }, both));
  assert.ok(shortfallStatusMatches({ baseline: null, alternative: null },
    { baseline: 'not_calculated', alternative: 'not_calculated' }, { baseline: false, alternative: false }));
  // A calculated series cannot be reported as uncalculated, nor the reverse.
  assert.equal(shortfallStatusMatches({ baseline: null, alternative: null },
    { baseline: 'not_calculated', alternative: 'no_shortfall' }, both), false);
  assert.equal(shortfallStatusMatches({ baseline: null, alternative: null },
    { baseline: 'no_shortfall', alternative: 'no_shortfall' }, { baseline: false, alternative: false }), false);
  // 'shortfall' needs a month; a month cannot be 'no_shortfall'.
  assert.equal(shortfallStatusMatches({ baseline: null, alternative: null },
    { baseline: 'no_shortfall', alternative: 'shortfall' }, both), false);
  assert.equal(shortfallStatusMatches({ baseline: null, alternative: '2026-11' },
    { baseline: 'no_shortfall', alternative: 'no_shortfall' }, both), false);
});

async function shownShortfall(reply: object) {
  const original = reviewState.currentResult;
  (reviewState as any).currentResult = () => ({ status: 'calculated', periods: null, economics: { scoped_margin_after_finance: 43_000 }, maximum_cash_deficit: 0, closing_debt: 0 });
  const rows = [{ row_id: 'A-1F', type_id: 'A', floor: '1층', units: 10, price_krw: 1100 }];
  const session = { session_id: 's', event_version: 1,
    view: { mapping: { site_id: 'site' }, request: { scenario: { price_rows: rows }, finance: { loan: {} } } } } as any;
  const baseline = { run: { comparison_basis: { coverage: 'declared_complete', interest_mode: 'opening_balance_rate' } } };
  const api = new Proxy({
    riskBaseline: async () => baseline,
    runRisk: async (_s: unknown, _b: unknown, request: any) => ({ ...group([reply]), baseline, operation_id: request.operation_id }),
  }, { get: (target: any, key) => target[key] ?? (async () => ({ items: [], total: 0 })) });
  try {
    let r: any;
    await act(async () => { r = create(<RiskWorkspace api={api} session={session} />); });
    await act(async () => { r.root.findByType('textarea').props.onChange({ target: { value: '990' } }); });
    await act(async () => { r.root.findAllByType('form').find((f: any) => f.findAllByType('textarea').length).props.onSubmit({ preventDefault() {} }); await Promise.resolve(); await Promise.resolve(); });
    const table = r.root.findByProps({ 'aria-label': '민감도 계산 결과' });
    const cells = table.findAllByType('td').map((cell: any) => [cell.children].flat(Infinity).filter((x: unknown) => typeof x === 'string').join(''));
    await act(async () => r.unmount());
    return cells[4];  // 조건, 상태, 이익, 최대 부족액, 첫 부족 월
  } finally {
    (reviewState as any).currentResult = original;
  }
}

test('#354 the first-shortfall cell separates "no shortfall" from "not calculated" per side', async () => {
  // 부분 기준: 두 계열 모두 월별 현금흐름이 없다 → 미산정.
  assert.equal(await shownShortfall(point({ baseline: null, alternative: null },
    { baseline: 'not_calculated', alternative: 'not_calculated' })), '미산정 / 미산정');
  // 계산 완료: 기준은 부족 없음, 대안은 2026-11에 첫 부족.
  assert.equal(await shownShortfall(point({ baseline: null, alternative: '2026-11' },
    { baseline: 'no_shortfall', alternative: 'shortfall' },
    [{ month: '2026-11', cash_deficit: 2 }, { month: '2026-12', cash_deficit: 0 }])), '부족 없음 / 2026-11');
  // 상태가 없는 이전 응답은 이전 표시 그대로다.
  assert.equal(await shownShortfall(point({ baseline: null, alternative: null })), '미산정');
});
