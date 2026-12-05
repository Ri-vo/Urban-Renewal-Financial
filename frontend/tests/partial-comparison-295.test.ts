import assert from 'node:assert/strict';
import test from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { comparisonSchema, sessionSchema, type Session } from '../src/contracts';
import { DecisionBrief } from '../src/features/decision-brief/DecisionBrief';
import { ScenarioComparison } from '../src/features/scenario-comparison/ScenarioComparison';
import { readProposalRuns, recordProposalRun } from '../src/features/deal-pipeline/pipeline';
import { reviewState } from '../src/state';

// #295: 부분 산출 Run의 비교·Decision Brief·이력 소비.
// 손계산(서버 test_comparison.py의 같은 fixture 값):
//   기준안(계산 완료) 수입 1,350 · 금융 전 비용 780 · 금융비용 8(이자 0+3+2, 수수료 3) · 이익 1,350-780-8=562
//   기말 현금 192 · 최대 월말 부족 0 · 상환 전 최대 max(0+300, 300+0, 200+0)=300
//   수정안(한도 위반 부분 산출) 수입 1,350 · 비용 780 · 금융비용 8 · 상환 전 최대 300, 이익·현금·부족액은 미산정

const hash = 'a'.repeat(64);
const binding = { contract_version: 'test', quantity_model_version: 'test', site_id: 'synthetic',
  plan_id: 'p', plan_version: 1, source_version: 'test-source', scenario_id: 's', scenario_version: 1,
  model_version: 'test-model', quantity_hash: hash, scenario_hash: hash, input_hash: hash };
const request = { contract_version: 'test', model_version: 'test-model',
  plan: { site_id: 'synthetic', plan_id: 'p', version: 1, source_version: 'test-source' },
  scenario: { site_id: 'synthetic', plan_id: 'p', scenario_id: 's', version: 1, plan_version: 1 },
  budget: {}, finance: {} };
const axis = { state: 'unknown', reason: 'test', source: [], as_of: [], scope: 'synthetic', next_action: 'inspect' };
const safety = { version: 'x1-finance-safety-1', support: 'limited', reason: 'scenario_only_declared_scope',
  semantic_validation: 'not_assessed', unsupported: [], warnings: [],
  distribution_eligibility: 'not_assessed', actual_pf_eligibility: 'not_assessed', next_action: 'inspect' };
const calculated = { status: 'calculated', binding,
  actual_project_verified: false, product_contract_approved: false, currency: 'KRW', period_unit: 'month',
  economics: { revenue: 1350, cost_before_finance: 780, finance_cost: 8,
    scoped_margin_before_finance: 570, scoped_margin_after_finance: 562,
    construction_cost_coverage_ratio: { numerator: 45, denominator: 26 },
    construction_and_financing_cost_coverage_ratio: { numerator: 675, denominator: 394 },
    additional_funding_required: 0, remaining_funds: 562 },
  periods: [
    { month: '2026-01', receipts: 110, payments: 490, opening_debt: 0, debt_draw: 300, principal_repayment: 0,
      interest_paid: 0, fees_paid: 3, closing_cash: 27, closing_debt: 300, cash_deficit: 0 },
    { month: '2026-02', receipts: 390, payments: 145, opening_debt: 300, debt_draw: 0, principal_repayment: 100,
      interest_paid: 3, fees_paid: 0, closing_cash: 169, closing_debt: 200, cash_deficit: 0 },
    { month: '2026-03', receipts: 770, payments: 145, opening_debt: 200, debt_draw: 0, principal_repayment: 200,
      interest_paid: 2, fees_paid: 0, closing_cash: 192, closing_debt: 0, cash_deficit: 0 },
  ],
  closing_cash: 192, closing_debt: 0, maximum_cash_deficit: 0 };
const limitBreach = { status: 'blocked_missing_inputs', binding, economics: null, periods: null,
  reason: 'loan_limit_exceeded', missing_inputs: [],
  financing_constraints: { state: 'violated', violations: ['loan_limit_exceeded'] },
  scoped_metrics: { revenue: 1350, cost_before_finance: 780, scoped_margin_before_finance: 570, finance_cost: 8,
    closing_debt: 0, peak_debt_before_repayment: 300, terminal_debt_unpaid: false, duration: 3 } };

function session(id: string, result: unknown): Session {
  return sessionSchema.parse({ session_id: id, event_version: 0, view: {
    contract_version: 'x1-session-candidate-1', revision: 1, request_sequence: 1,
    snapshot_id: hash, mode: 'mock', source_state: 'ready', freshness: { retrieval: 'fixture', reference: 'fixture' },
    mapping: { site_id: 'synthetic', site_version: '1', snapshot_id: hash, plan_site_id: 'synthetic' },
    source: { contract_version: 'b1-data-v1', source: 'sites', source_version: 'test-source',
      snapshot_id: hash, mode: 'mock', state: 'ready', freshness: { retrieval: 'fixture', reference: 'fixture' }, records: [] },
    request, calculation_state: 'current', calculation_error: null, screening_state: 'needs_data',
    screening: null, screening_mapping: null, screening_input: null, rule_id: null,
    legal_status: 'needs_expert', mapping_verified: false, finance_is_legal_approval: false, actual_project_verified: false,
    claim_boundary: { version: 'x1-claim-boundary-1', source_snapshot: hash, plan_version: 1,
      legal_rule_active: false, legal_threshold: null, source_state: 'ready', mode: 'mock', usage_rights: 'fixture',
      axes: Object.fromEntries(['catalog', 'official_identity', 'spatial', 'administrative_edition',
        'legal_applicability', 'finance_input', 'scenario'].map(key => [key, axis])) },
    finance_safety: safety, result: structuredClone(result) } });
}

const keys = ['revenue', 'cost_before_finance', 'finance_cost', 'scoped_margin_before_finance',
  'scoped_margin_after_finance', 'additional_funding_required', 'remaining_funds', 'closing_cash',
  'maximum_cash_deficit', 'peak_debt_before_repayment'] as const;
type Values = Record<(typeof keys)[number], number | null>;
const baselineValues: Values = { revenue: 1350, cost_before_finance: 780, finance_cost: 8,
  scoped_margin_before_finance: 570, scoped_margin_after_finance: 562,
  additional_funding_required: 0, remaining_funds: 562,
  closing_cash: 192, maximum_cash_deficit: 0, peak_debt_before_repayment: 300 };
const breachValues: Values = { revenue: 1350, cost_before_finance: 780, finance_cost: 8,
  scoped_margin_before_finance: 570, scoped_margin_after_finance: null,
  additional_funding_required: null, remaining_funds: null,
  closing_cash: null, maximum_cash_deficit: null, peak_debt_before_repayment: 300 };

/** Same shape as services/x1_consumer/comparison.py: a one-sided metric has null values and a reason. */
function reply(a: Values, b: Values, options: { independent?: boolean } = {}) {
  return fullReply(a, b, options).comparison;
}
function fullReply(a: Values, b: Values, { independent = true } = {}) {
  const metrics = Object.fromEntries(keys.map(key => {
    const left = a[key], right = b[key];
    return [key, left !== null && right !== null
      ? { baseline: left, alternative: right, delta: right - left, reason: null }
      : { baseline: null, alternative: null, delta: null, reason: 'missing_or_invalid_numeric_value' }];
  }));
  const identity = { binding, revision: 1, request_sequence: 1, source_snapshot: hash };
  return comparisonSchema.parse({
    comparison: { contract_version: 'x1-comparison-candidate-1', state: 'comparable', reason: null, pair_id: hash,
      currency: 'KRW', delta_definition: 'alternative_minus_baseline', metrics, periods: [],
      changed_input_paths: ['finance.loan.limit.value'], identities: [identity, identity],
      ...(independent ? { independent_values: { baseline: a, alternative: b } } : {}),
      scope: 'scenario_only', legal_status: 'needs_expert' },
    baseline: { session_id: 'base', event_version: 0 }, alternative: { session_id: 'alt', event_version: 0 },
  });
}

const row = (html: string, label: string) => html.match(new RegExp(`<th scope="row">${label}</th>((?:<td[^>]*>.*?</td>){3})`))?.[1]
  .replace(/<[^>]+>/g, '|').split('|').filter(Boolean);
const comparisonHtml = (baseline: Session, alternative: Session, comparison: ReturnType<typeof reply>) =>
  renderToStaticMarkup(createElement(ScenarioComparison, { comparison, baseline, alternative, ready: true, onCompare() {} }));
const briefHtml = (current: Session, baseline: Session, comparison: ReturnType<typeof reply> | null) =>
  renderToStaticMarkup(createElement(DecisionBrief, {
    session: current, baseline, comparison, review: { decision: '', note: '' },
    storageUnavailable: false, onRetrySave() {}, busy: false, editable: true, onChange() {},
  }));

test('#295 zod keeps independent_values and still parses a reply without them', () => {
  const kept = reply(baselineValues, breachValues);
  assert.equal(kept.state, 'comparable');
  if (kept.state !== 'comparable') return;
  assert.deepEqual(kept.independent_values, { baseline: baselineValues, alternative: breachValues });
  const legacy = reply(baselineValues, breachValues, { independent: false });
  assert.equal(legacy.state === 'comparable' && legacy.independent_values, undefined);
});

test('#295 comparison shows a partial alternative: own values kept, unmatched delta 미산정', () => {
  const base = session('base', calculated);
  const alt = session('alt', limitBreach);
  assert.ok(reviewState.currentResult(base) && reviewState.currentScopedResult(alt));
  const html = comparisonHtml(base, alt, reply(baselineValues, breachValues));
  // Both produced: values and delta (1,350 - 1,350 = 0; 300 - 300 = 0).
  assert.deepEqual(row(html, '일반분양 수입'), ['1,350', '1,350', '0']);
  assert.deepEqual(row(html, '상환 전 최대 차입잔액'), ['300', '300', '0']);
  // Baseline only: baseline value shown, alternative and delta 미산정 (valid zero stays 0).
  assert.deepEqual(row(html, '금융 후 부분 수지'), ['562', '미산정', '미산정 · 필수 값 미확인']);
  assert.deepEqual(row(html, '최대 월말 부족액'), ['0', '미산정', '미산정 · 필수 값 미확인']);
  assert.deepEqual(row(html, '기말 현금잔액'), ['192', '미산정', '미산정 · 필수 값 미확인']);
  // No monthly ledger for a partial run.
  assert.doesNotMatch(html, /월별 차이 \(원\)/);
  assert.match(html, /월별 원장에 필요한 입력을 확인하세요/);
});

test('#295 a reply without independent_values never invents a one-sided value', () => {
  const html = comparisonHtml(session('base', calculated), session('alt', limitBreach),
    reply(baselineValues, breachValues, { independent: false }));
  assert.deepEqual(row(html, '금융 후 부분 수지'), ['미산정', '미산정', '미산정 · 필수 값 미확인']);
  assert.deepEqual(row(html, '일반분양 수입'), ['1,350', '1,350', '0']);
});

test('#295 two calculated runs keep every existing comparison value (no regression)', () => {
  const base = session('base', calculated);
  const html = comparisonHtml(base, session('alt', calculated), reply(baselineValues, baselineValues));
  for (const [label, value] of [['일반분양 수입', '1,350'], ['직접공사비', '780'], ['금융비용', '8'],
    ['금융 후 부분 수지', '562'], ['기말 현금잔액', '192'], ['최대 월말 부족액', '0'], ['상환 전 최대 차입잔액', '300'],
    // Paid interest 0 + 3 + 2 = 5 from the monthly ledger.
    ['누적 지급 이자', '5']]) assert.deepEqual(row(html, label), [value, value, '0']);
  assert.match(html, /월별 원장에 필요한 입력을 확인하세요|월별 차이/);
});

test('#295 semantic error: reason is visible and the error-side total stays 미산정', () => {
  // Revenue-side declaration error: X1 drops revenue and the margin, keeps cost and the finance path.
  const semantic = structuredClone(limitBreach) as Record<string, unknown> & { scoped_metrics: Record<string, unknown> };
  delete semantic.scoped_metrics.revenue;
  delete semantic.scoped_metrics.scoped_margin_before_finance;
  semantic.semantic_reason = 'refundability_unresolved';
  const alt = session('alt', semantic);
  const values = { ...breachValues, revenue: null };
  const comparison = reply(baselineValues, values);
  const html = comparisonHtml(session('base', calculated), alt, comparison);
  assert.match(html, /금융 의미 확인 필요 · 환급 여부 미확인/);
  assert.deepEqual(row(html, '일반분양 수입'), ['1,350', '미산정', '미산정 · 필수 값 미확인']);
  assert.deepEqual(row(html, '직접공사비'), ['780', '780', '0']);

  const brief = briefHtml(alt, session('base', calculated), comparison);
  assert.match(brief, /금융 의미 확인 필요 · 환급 여부 미확인/);
  assert.match(brief, /<th scope="row">일반분양 수입<\/th><td title="미산정">미산정<\/td>/);
  assert.match(brief, /<th scope="row">상환 전 최대 차입잔액<\/th><td title="300원">/);
});

test('#295 Decision Brief shows a partial run: scoped values and the comparison table', () => {
  const alt = session('alt', limitBreach);
  const html = briefHtml(alt, session('base', calculated), reply(baselineValues, breachValues));
  // Same-definition scoped values only; profit, paid interest and deficit stay 미산정.
  assert.match(html, /<th scope="row">일반분양 수입<\/th><td title="1,350원">/);
  assert.match(html, /<th scope="row">상환 전 최대 차입잔액<\/th><td title="300원">/);
  assert.match(html, /<th scope="row">금융 후 부분 수지<\/th><td title="미산정">미산정<\/td>/);
  assert.match(html, /<th scope="row">누적 지급 이자<\/th><td title="미산정">미산정<\/td>/);
  assert.match(html, /부분 범위/);
  assert.doesNotMatch(html, /현재 수정안으로 비교를 실행해 주세요/);
  const pair = html.slice(html.indexOf('판단에 사용한 기준안과 수정안의 사업수지'));
  assert.deepEqual(row(pair, '상환 전 최대 차입잔액'), ['300', '300', '0']);
  assert.deepEqual(row(pair, '최대 월말 부족액'), ['0', '미산정', '미산정 · 필수 값 미확인']);
});

test('#295 stale or errored runs still block the comparison table', () => {
  const alt = session('alt', limitBreach);
  alt.view.calculation_state = 'error';
  const html = comparisonHtml(session('base', calculated), alt, reply(baselineValues, breachValues));
  assert.doesNotMatch(html, /월별 원장에 필요한 입력을 확인하세요/);
  assert.equal(row(html, '일반분양 수입')?.[1], '미산정');
});

test('#295 run history keeps semantic_reason; a metric-less semantic run is still skipped', () => {
  const map = new Map<string, string>();
  const storage = { getItem: (key: string) => map.get(key) ?? null, setItem: (key: string, value: string) => { map.set(key, value); } };
  const id = '00000000-0000-4000-8000-000000000295';
  const semantic = structuredClone(limitBreach) as Record<string, unknown> & { scoped_metrics: Record<string, unknown> };
  delete semantic.scoped_metrics.revenue;
  delete semantic.scoped_metrics.scoped_margin_before_finance;
  semantic.semantic_reason = 'refundability_unresolved';
  assert.equal(recordProposalRun(storage, id, session('alt', semantic)), 'recorded');
  const [run] = readProposalRuns(storage, id).runs;
  assert.equal(run.semanticReason, 'refundability_unresolved');
  assert.equal(run.metrics?.peak_debt_before_repayment, 300);
  assert.equal(run.metrics?.revenue, undefined);
  // Complete input with a semantic error: X1 returns no scoped metrics or lines, so nothing is recorded.
  const blocked = { status: 'blocked_missing_inputs', binding: { ...binding, input_hash: 'b'.repeat(64) },
    economics: null, periods: null, reason: 'refundability_unresolved', semantic_reason: 'refundability_unresolved',
    missing_inputs: ['semantic_scope'] };
  assert.equal(recordProposalRun(storage, id, session('alt', blocked)), 'skipped');
  // A record written before this field existed still reads.
  const legacy = new Map([['urban-deal-review-v1:' + id + ':runs', JSON.stringify([{ inputHash: hash, sourceSnapshot: hash,
    planVersion: 1, scenarioVersion: 1, metrics: { revenue: 1350 }, state: 'blocked_missing_inputs', recordedAt: '2026-12-01T00:00:00Z' }])]]);
  const old = readProposalRuns({ getItem: key => legacy.get(key) ?? null }, id);
  assert.equal(old.state, 'saved');
  assert.equal(old.runs[0].semanticReason, undefined);
});

test('#295 the app path accepts a calculated + partial pair and still rejects an errored run', () => {
  const base = session('base', calculated);
  const alt = session('alt', limitBreach);
  const kept = reviewState.currentComparison(fullReply(baselineValues, breachValues), base, alt);
  assert.equal(kept?.state, 'comparable');
  alt.view.calculation_state = 'error';
  assert.equal(reviewState.currentComparison(fullReply(baselineValues, breachValues), base, alt), null);
});
