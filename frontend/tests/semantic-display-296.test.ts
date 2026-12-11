import assert from 'node:assert/strict';
import test from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { sessionSchema, type Session } from '../src/contracts';
import { Finance, FinanceSafetyDisclosure, ScopedFinanceResults } from '../src/features/finance/FinanceResults';
import { DecisionBrief } from '../src/features/decision-brief/DecisionBrief';
import { recordProposalRun } from '../src/features/deal-pipeline/pipeline';
import { hideResult, reviewState } from '../src/state';

// #296 (가): 계산 완료 + 의미 오류 Run은 영향 없는 합계를 표시만 하고 결정 경로에는 쓰지 않는다.
// 손계산(서버 test_session.py와 같은 fixture): 수입 1,350 · 금융 전 비용 780 · 기간 3개월.
// 수입 쪽 선언 오류(refundable_amount_unsupported)이면 비용 780과 기간 3만 남고, 마진은 늘 빠진다.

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
const semantic = { status: 'blocked_missing_inputs', binding, economics: null, periods: null,
  reason: 'refundable_amount_unsupported', semantic_reason: 'refundable_amount_unsupported',
  missing_inputs: ['semantic_scope'], display_only_metrics: { cost_before_finance: 780, duration: 3 } };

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

test('#296 display-only totals parse and reach only the display selector', () => {
  const current = session('s', semantic);
  assert.deepEqual(reviewState.semanticDisplayResult(current)?.display_only_metrics, { cost_before_finance: 780, duration: 3 });
  // Every decision path reads these selectors, which stay closed.
  assert.equal(reviewState.currentScopedResult(current), null);
  assert.equal(reviewState.currentResult(current), null);
  // A semantic Run that already carries scoped metrics keeps the existing partial path instead.
  assert.equal(reviewState.semanticDisplayResult(session('s', { ...semantic, scoped_metrics: { duration: 3 } })), null);
  assert.equal(reviewState.semanticDisplayResult(session('s', { ...semantic, display_only_metrics: undefined })), null);
  // A result bound to another scenario version (an older Run) is never shown.
  assert.equal(reviewState.semanticDisplayResult(session('s', { ...semantic, binding: { ...binding, scenario_version: 2 } })), null);
});

test('#296 Finance shows the unaffected totals with the reason and a display-only notice', () => {
  const html = renderToStaticMarkup(createElement(Finance, { session: session('s', semantic) }));
  assert.match(html, /의미 확인 전 참고 값/);
  assert.match(html, /금융 의미 확인 필요/);
  assert.match(html, /표시 전용 · 비교·Risk·역산·심사 기준·Decision Brief·등록에 쓰지 않습니다/);
  assert.match(html, /직접공사비\(C\)<\/dt><dd>780/);
  assert.match(html, /입력 기간<\/dt><dd>3개월/);
  assert.doesNotMatch(html, /일반분양 수입\(R\)|금융비용 전 부분 수지/);
});

test('#296 Decision Brief and calculation history do not use display-only totals', () => {
  const current = session('s', semantic);
  const brief = renderToStaticMarkup(createElement(DecisionBrief, {
    session: current, baseline: null, comparison: null, review: { decision: '', note: '' },
    storageUnavailable: false, onRetrySave() {}, busy: false, editable: true, onChange() {},
  }));
  assert.doesNotMatch(brief, /의미 확인 전 참고 값|780/);
  const map = new Map<string, string>();
  const storage = { getItem: (key: string) => map.get(key) ?? null, setItem: (key: string, value: string) => { map.set(key, value); } };
  assert.equal(recordProposalRun(storage, '00000000-0000-4000-8000-000000000296', current), 'skipped');
});

test('PR A partial support, calculation_status, unavailable_metrics, and hideResult status', () => {
  const partialSession = session('p', {
    status: 'blocked_missing_inputs', binding, economics: null, periods: null,
    reason: 'partial_inputs_available', scoped_metrics: { revenue: 1000 },
    unavailable_metrics: { cost_before_finance: { reason: 'missing_required_inputs', missing_inputs: ['construction'] } },
  });
  partialSession.view.calculation_status = 'partially_calculated';
  partialSession.view.finance_safety = { ...partialSession.view.finance_safety, support: 'partial', reason: 'partial_inputs_available', calculation_status: 'partially_calculated' };
  const html = renderToStaticMarkup(createElement(FinanceSafetyDisclosure, { session: partialSession, current: true }))
    + renderToStaticMarkup(createElement(ScopedFinanceResults, { session: partialSession }));
  assert.match(html, /확인된 항목만 부분 범위로 계산/);
  assert.match(html, /미산정 지표 및 누락 입력/);
  assert.match(html, /직접공사비 단가·기준면적 또는 총액과 VAT 기준/);
  const invalidated = hideResult(partialSession);
  assert.equal(invalidated.view.calculation_status, 'recalculation_required');
  assert.equal(invalidated.view.finance_safety.calculation_status, 'recalculation_required');
});

// #399 P8: export button and server accept the same independent scoped Run.
import { exportTarget } from '../src/features/investment-export/export-contract';
for (const reason of ['semantic_classification_required', 'semantic_scope_unverified',
  'finance_cost_scope_unresolved', 'finance_inclusive_cost_unsupported']) {
  for (const revenue of [0, 1000]) {
    test(`#399 export permits independent revenue ${revenue} under ${reason}`, () => {
      const current = session('a'.repeat(32), { ...semantic, reason, semantic_reason: reason,
        display_only_metrics: undefined, scoped_metrics: { revenue },
        unavailable_metrics: { cost_before_finance: { reason, missing_inputs: ['semantic_scope'] } } });
      assert.deepEqual(exportTarget(current)?.binding, binding);
      assert.equal(exportTarget(hideResult(current)), null);
      const mismatched = structuredClone(current);
      mismatched.view.result!.binding.scenario_version = 2;
      assert.equal(exportTarget(mismatched), null);
    });
  }
}

test('#399 export keeps display-only, unsupported semantic, cashflow and finance violations blocked', () => {
  for (const result of [semantic,
    { ...semantic, semantic_reason: 'unknown_semantic_reason', scoped_metrics: { revenue: 1000 } },
    { ...semantic, semantic_reason: 'semantic_classification_required', scoped_metrics: {} },
    { ...semantic, semantic_reason: 'semantic_classification_required', scoped_metrics: { revenue: 1000 },
      financing_constraints: { state: 'violated', reason: 'unsupported_interest_mode' } },
    { ...semantic, semantic_reason: 'semantic_classification_required', scoped_metrics: { revenue: 1000 },
      project_cash_flow: [{ month: '2026-01', receipts: 1000, payments: 0, project_cf: 1000, cumulative_project_cf: 1000 }] },
  ]) {
    assert.equal(exportTarget(session('a'.repeat(32), result)), null);
  }
});
