import assert from 'node:assert/strict';
import test from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { sessionSchema } from '../src/contracts';
import { Finance } from '../src/finance';
import { hideResult, reviewState } from '../src/state';

const hash = 'a'.repeat(64);
const request = { contract_version: 'test', model_version: 'test-model',
  plan: { site_id: 'synthetic', plan_id: 'p', version: 1, source_version: 'test-source' },
  scenario: { site_id: 'synthetic', plan_id: 'p', scenario_id: 's', version: 1, plan_version: 1 },
  budget: {}, finance: {} };
const axis = { state: 'unknown', reason: 'test', source: [], as_of: [], scope: 'synthetic', next_action: 'inspect' };
const safety = { version: 'x1-finance-safety-1', support: 'limited', reason: 'scenario_only_declared_scope',
  semantic_validation: 'not_assessed', unsupported: [], warnings: [],
  distribution_eligibility: 'not_assessed', actual_pf_eligibility: 'not_assessed', next_action: 'inspect' };
function session(profit: number | null = 0) {
  return sessionSchema.parse({ session_id: 'test-session', event_version: 0, view: {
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
      axes: Object.fromEntries(['catalog','official_identity','spatial','administrative_edition',
        'legal_applicability','finance_input','scenario'].map(key => [key, axis])) },
    finance_safety: safety, result: { status: 'calculated',
      binding: { contract_version: 'test', quantity_model_version: 'test', site_id: 'synthetic',
        plan_id: 'p', plan_version: 1, source_version: 'test-source', scenario_id: 's', scenario_version: 1,
        model_version: 'test-model', quantity_hash: hash, scenario_hash: hash, input_hash: hash },
      actual_project_verified: false, product_contract_approved: false, currency: 'KRW', period_unit: 'month',
      economics: { revenue: 100, cost_before_finance: 80, finance_cost: 20, project_profit: profit },
      periods: [{ month: '2026-01', receipts: 100, payments: 80, debt_draw: 0, principal_repayment: 0,
        interest_paid: 20, closing_cash: 0, closing_debt: 0, cash_deficit: 0 }],
      closing_cash: 0, closing_debt: 0, maximum_cash_deficit: 0 } } });
}
test('summary displays provider amounts, valid zero and supported period without inventing ratios', () => {
  const html = renderToStaticMarkup(createElement(Finance, { session: session() }));
  assert.match(html, /가정 매출/);
  assert.match(html, /범위 내 사업이익/);
  assert.match(html, /<dd>0<\/dd>/);
  assert.match(html, /2026-01/);
  assert.ok(html.indexOf('현재 가정 경제성 요약') < html.indexOf('대안 월별 수지'));
  const partial = renderToStaticMarkup(createElement(Finance, { session: session(null) }));
  assert.match(partial, /미산정 · 부분 범위\/미지원/);
});
test('stale, calculating and unsupported sessions never render summary or ledger numbers', () => {
  for (const current of [hideResult(session()), session(), session()]) {
    if (current.view.calculation_state === 'current') {
      if (current.view.finance_safety.support === 'limited') current.view.calculation_state = 'calculating';
    }
    const html = renderToStaticMarkup(createElement(Finance, { session: current }));
    assert.doesNotMatch(html, /<dd>/);
    assert.doesNotMatch(html, /<table>/);
  }
  const unsupported = session();
  unsupported.view.finance_safety.support = 'not_calculable';
  assert.doesNotMatch(renderToStaticMarkup(createElement(Finance, { session: unsupported })), /<table>|<dd>/);
});
test('direct-entry input-only drafts preserve mode and never restore runs or deltas', () => {
  const draft = { case: 'synthetic' as const, entryMode: 'assumed' as const,
    restoreA: request, restoreB: request, decision: 'hold' as const, note: 'assumed note' };
  const raw = reviewState.saveInputs(draft);
  const restored = reviewState.restoreInputs(raw)!;
  assert.equal(restored.entryMode, 'assumed');
  assert.equal(restored.note, 'assumed note');
  assert.equal(restored.decision, 'hold');
  for (const field of ['result','session_id','event_version','comparison']) assert.equal(field in JSON.parse(raw), false);
  const legacy = { ...JSON.parse(raw) }; delete legacy.entryMode;
  assert.equal(reviewState.restoreInputs(JSON.stringify(legacy))?.entryMode, undefined);
  assert.equal(reviewState.restoreInputs(JSON.stringify({ ...legacy, entryMode: 'live-approved' })), null);
});
