import assert from 'node:assert/strict';
import test from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { comparisonSchema, sessionSchema, type Session } from '../src/contracts';
import { DecisionBrief } from '../src/features/decision-brief/DecisionBrief';
import { exportTarget } from '../src/features/investment-export/export-contract';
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
    { month: '2026-01', receipts: 100, payments: 290, interest_paid: 0, fees_paid: 3, closing_cash: -183, cash_deficit: 183 },
    { month: '2026-02', receipts: 300, payments: 145, interest_paid: 3, fees_paid: 0, closing_cash: -31, cash_deficit: 31 },
    { month: '2026-03', receipts: 600, payments: 145, interest_paid: 2, fees_paid: 0, closing_cash: 422, cash_deficit: 0 },
  ],
  closing_cash: 422, maximum_cash_deficit: 183, no_modeled_cash_shortfall: false };
const missingCashPartial = { status: 'blocked_missing_inputs', binding, economics: null, periods: null,
  reason: 'missing_opening_cash', missing_inputs: ['opening_cash'],
  scoped_metrics: { revenue: 1350, cost_before_finance: 780, scoped_margin_before_finance: 570, finance_cost: 8,
    duration: 3, pre_financing_max_cash_shortfall: 190 } };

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
  'maximum_cash_deficit'] as const;
type Values = Record<(typeof keys)[number], number | null>;
const baselineValues: Values = { revenue: 1350, cost_before_finance: 780, finance_cost: 8,
  scoped_margin_before_finance: 570, scoped_margin_after_finance: 562,
  additional_funding_required: 0, remaining_funds: 562,
  closing_cash: 422, maximum_cash_deficit: 183 };
const partialValues: Values = { revenue: 1350, cost_before_finance: 780, finance_cost: 8,
  scoped_margin_before_finance: 570, scoped_margin_after_finance: null,
  additional_funding_required: null, remaining_funds: null,
  closing_cash: null, maximum_cash_deficit: null };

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
      currency: 'KRW', delta_definition: 'alternative_minus_baseline', metrics,
      periods: a === baselineValues && b === baselineValues ? calculated.periods.map(period => ({
        month: period.month,
        metrics: Object.fromEntries(Object.entries({ receipts: period.receipts, payments: period.payments,
          project_cf: period.receipts - period.payments, financing_cf: -period.interest_paid - period.fees_paid,
          closing_cash: period.closing_cash, interest_paid: period.interest_paid, fees_paid: period.fees_paid })
          .map(([key, value]) => [key, { baseline: value, alternative: value, delta: 0, reason: null }])),
      })) : [],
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
  const kept = reply(baselineValues, partialValues);
  assert.equal(kept.state, 'comparable');
  if (kept.state !== 'comparable') return;
  assert.deepEqual(kept.independent_values, { baseline: baselineValues, alternative: partialValues });
  const legacy = reply(baselineValues, partialValues, { independent: false });
  assert.equal(legacy.state === 'comparable' && legacy.independent_values, undefined);
});

test('#295 comparison shows a partial alternative: own values kept, unmatched delta suppressed with exact KRW tooltips', () => {
  const base = session('base', calculated);
  const alt = session('alt', missingCashPartial);
  assert.ok(reviewState.currentResult(base) && reviewState.currentScopedResult(alt));
  const html = comparisonHtml(base, alt, reply(baselineValues, partialValues));
  // Both produced: values in 억 원 (0.01 미만 with exact KRW tooltip) and genuine 0 delta.
  assert.deepEqual(row(html, '일반분양 수입'), ['0.01 미만', '0.01 미만', '0']);
  assert.match(html, /title="1,350원"/);
  assert.deepEqual(row(html, '금융비용'), ['0.01 미만', '0.01 미만', '0']);
  assert.match(html, /title="8원"/);
  // Baseline only: baseline value shown, alternative and delta rendered as — (distinct from 0).
  assert.deepEqual(row(html, '금융 후 부분 수지'), ['0.01 미만', '—', '—']);
  assert.deepEqual(row(html, '최대 월말 부족액'), ['0.01 미만', '—', '—']);
  assert.deepEqual(row(html, '기말 현금잔액'), ['0.01 미만', '—', '—']);
  assert.match(html, /title="562원"/);
  // No monthly ledger for a partial run; concise cashflow guidance shown.
  assert.doesNotMatch(html, /월별 비교 상세/);
  assert.match(html, /월별 자금수지 비교를 표시하려면/);
});

test('#295 a reply without independent_values never invents a one-sided value', () => {
  const html = comparisonHtml(session('base', calculated), session('alt', missingCashPartial),
    reply(baselineValues, partialValues, { independent: false }));
  assert.deepEqual(row(html, '금융 후 부분 수지'), ['—', '—', '—']);
  assert.deepEqual(row(html, '일반분양 수입'), ['0.01 미만', '0.01 미만', '0']);
});

test('#295 two calculated runs keep every existing comparison value (no regression)', () => {
  const base = session('base', calculated);
  const html = comparisonHtml(base, session('alt', calculated), reply(baselineValues, baselineValues));
  for (const [label, exact] of [['일반분양 수입', '1,350원'], ['직접공사비', '780원'], ['금융비용', '8원'],
    ['금융 후 부분 수지', '562원'], ['기말 현금잔액', '422원'], ['최대 월말 부족액', '183원'],
    // Paid interest 0 + 3 + 2 = 5 from the monthly ledger.
    ['누적 지급 이자', '5원']]) {
    assert.deepEqual(row(html, label), ['0.01 미만', '0.01 미만', '0']);
    assert.match(html, new RegExp(`title="${exact}"`));
  }
  assert.match(html, /자금수지 비교/);
});

test('#295 semantic error: reason is visible and the error-side total stays suppressed', () => {
  // Revenue-side declaration error: X1 drops revenue and the margin, keeps cost and the finance path.
  const semantic = structuredClone(missingCashPartial) as Record<string, unknown> & { scoped_metrics: Record<string, unknown> };
  delete semantic.scoped_metrics.revenue;
  delete semantic.scoped_metrics.scoped_margin_before_finance;
  semantic.semantic_reason = 'refundability_unresolved';
  const alt = session('alt', semantic);
  const values = { ...partialValues, revenue: null };
  const comparison = reply(baselineValues, values);
  const html = comparisonHtml(session('base', calculated), alt, comparison);
  assert.match(html, /금융 의미 확인 필요 · 환급 여부 미확인/);
  assert.deepEqual(row(html, '일반분양 수입'), ['0.01 미만', '—', '—']);
  assert.deepEqual(row(html, '직접공사비'), ['0.01 미만', '0.01 미만', '0']);

  const brief = briefHtml(alt, session('base', calculated), comparison);
  assert.match(brief, /금융 의미 확인 필요 · 환급 여부 미확인/);
  assert.match(brief, /<th scope="row">일반분양 수입<\/th><td title="미산정">미산정<\/td>/);
  assert.match(brief, /<dt>직접공사비\(C\)<\/dt><dd>780원<\/dd>/);
});

test('#295 Decision Brief shows a partial run: scoped values and the comparison table', () => {
  const alt = session('alt', missingCashPartial);
  const html = briefHtml(alt, session('base', calculated), reply(baselineValues, partialValues));
  // Same-definition scoped values only; profit, paid interest and deficit stay 미산정.
  assert.match(html, /<th scope="row">일반분양 수입<\/th><td title="1,350원">/);
  assert.match(html, /<th scope="row">금융 전 최대 누적 부족액<\/th><td title="190원">/);
  assert.match(html, /<th scope="row">금융 후 부분 수지<\/th><td title="미산정">미산정<\/td>/);
  assert.match(html, /<th scope="row">누적 지급 이자<\/th><td title="미산정">미산정<\/td>/);
  assert.match(html, /부분 범위/);
  assert.doesNotMatch(html, /현재 수정안으로 비교를 실행해 주세요/);
  const pair = html.slice(html.indexOf('판단에 사용한 기준안과 대안의 사업수지'));
  assert.deepEqual(row(pair, '기말 현금잔액'), ['422', '미산정', '미산정 · 필수 값 미확인']);
  assert.deepEqual(row(pair, '최대 월말 부족액'), ['183', '미산정', '미산정 · 필수 값 미확인']);
});

test('#295 stale or errored runs still block the comparison table', () => {
  const alt = session('alt', missingCashPartial);
  alt.view.calculation_state = 'error';
  const html = comparisonHtml(session('base', calculated), alt, reply(baselineValues, partialValues));
  assert.doesNotMatch(html, /월별 비교 상세/);
  assert.doesNotMatch(html, /비교 결과 · 억 원/);
  assert.equal(row(html, '일반분양 수입'), undefined);
});

test('#295 run history keeps semantic_reason; a metric-less semantic run is still skipped', () => {
  const map = new Map<string, string>();
  const storage = { getItem: (key: string) => map.get(key) ?? null, setItem: (key: string, value: string) => { map.set(key, value); } };
  const id = '00000000-0000-4000-8000-000000000295';
  const semantic = structuredClone(missingCashPartial) as Record<string, unknown> & { scoped_metrics: Record<string, unknown> };
  delete semantic.scoped_metrics.revenue;
  delete semantic.scoped_metrics.scoped_margin_before_finance;
  semantic.semantic_reason = 'refundability_unresolved';
  assert.equal(recordProposalRun(storage, id, session('alt', semantic)), 'recorded');
  const [run] = readProposalRuns(storage, id).runs;
  assert.equal(run.semanticReason, 'refundability_unresolved');
  assert.equal(run.metrics?.cost_before_finance, 780);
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
  const alt = session('alt', missingCashPartial);
  const kept = reviewState.currentComparison(fullReply(baselineValues, partialValues), base, alt);
  assert.equal(kept?.state, 'comparable');
  alt.view.calculation_state = 'error';
  assert.equal(reviewState.currentComparison(fullReply(baselineValues, partialValues), base, alt), null);
});

test('#295 eligible complete and partial calculations produce an exportTarget while empty, violated, semantic-blocked, or stale stay null', () => {
  const sessionId = 'a'.repeat(32);
  const fullTarget = exportTarget(session(sessionId, calculated));
  assert.equal(fullTarget?.session_id, sessionId);

  const emptyPeriodsFull = session(sessionId, calculated);
  if (emptyPeriodsFull.view.result?.status === 'calculated') emptyPeriodsFull.view.result.periods = [];
  assert.equal(exportTarget(emptyPeriodsFull), null);

  const partialSession = session(sessionId, missingCashPartial);
  const partialTarget = exportTarget(partialSession);
  assert.equal(partialTarget?.session_id, sessionId);
  assert.equal(partialTarget?.binding.input_hash, hash);

  const semanticBlocked = session(sessionId, { ...missingCashPartial, semantic_reason: 'refundability_unresolved' });
  assert.equal(exportTarget(semanticBlocked), null);

  const violated = session(sessionId, {
    ...missingCashPartial,
    financing_constraints: { state: 'violated', violations: ['unsupported_interest_mode'] },
  });
  assert.equal(exportTarget(violated), null);

  const emptyScopedMetrics = session(sessionId, {
    status: 'blocked_missing_inputs', binding, economics: null, periods: null,
    reason: 'missing_all', missing_inputs: ['construction_rate'], scoped_metrics: {},
  });
  assert.equal(exportTarget(emptyScopedMetrics), null);

  const stalePartial = session(sessionId, missingCashPartial);
  stalePartial.view.calculation_state = 'stale';
  assert.equal(exportTarget(stalePartial), null);

  const emptyPartial = session(sessionId, {
    status: 'blocked_missing_inputs', binding, economics: null, periods: null,
    reason: 'missing_all', missing_inputs: ['construction_rate'],
  });
  assert.equal(exportTarget(emptyPartial), null);
});
