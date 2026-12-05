// #244 E3-02 and the 11-30 acceptance item: while needsRefresh is set, no consumer may treat the previous
// calculation as the current result (Finance, Decision, A-B comparison, judgment reconfirmation).
import assert from 'node:assert/strict';
import test from 'node:test';
import { sessionSchema, type Session } from '../src/contracts';
import { displayedReview, hideResult, reviewState } from '../src/state';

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
      economics: { revenue: 100, cost_before_finance: 80, finance_cost: 20,
        scoped_margin_before_finance: 20, scoped_margin_after_finance: profit ?? 0,
        construction_cost_coverage_ratio: { numerator: 5, denominator: 4 },
        construction_and_financing_cost_coverage_ratio: { numerator: 1, denominator: 1 },
        additional_funding_required: 0, remaining_funds: Math.max(0, profit ?? 0) },
      periods: [{ month: '2026-01', receipts: 100, payments: 80, debt_draw: 0, principal_repayment: 0,
        interest_paid: 20, closing_cash: 0, closing_debt: 0, cash_deficit: 0 }],
      closing_cash: 0, closing_debt: 0, maximum_cash_deficit: 0 } } });
}

const general = { draftBlocked: false, needsRefresh: false, busy: false, redevelopment: false };
const event = (base: Session, event_version: number, change: Partial<Session['view']> = {}): Session =>
  ({ ...base, event_version, view: { ...base.view, revision: base.view.revision + 1, ...change } });
// A comparison reply bound to exactly these two sessions; it is current only while both results are current.
const pairReply = (baseline: Session, alternative: Session) => ({
  baseline: { session_id: baseline.session_id, event_version: baseline.event_version },
  alternative: { session_id: alternative.session_id, event_version: alternative.event_version },
  comparison: { state: 'not_comparable', reasons: ['fixture'] },
}) as never;

test('fixture precondition: a settled review shows its bound result as current', () => {
  const shown = displayedReview(session(), general);
  assert.equal(shown.hidden, false);
  assert.ok(reviewState.currentResult(shown.session));
});

test('market adoption failure or a lost reply hides the previous result in the general Finance mode', () => {
  // onAdoptionError sets needsRefresh without replacing the Session, which still carries its old result.
  const previous = session();
  const shown = displayedReview(previous, { ...general, needsRefresh: true });
  assert.equal(shown.hidden, true);
  assert.equal(reviewState.currentResult(shown.session), null, 'Finance and Decision receive no current result');
  assert.equal(reviewState.currentScopedResult(shown.session), null);
  const baseline = { ...session(), session_id: 'baseline-session' };
  assert.ok(reviewState.currentComparison(pairReply(baseline, previous), baseline, previous), 'comparison fixture precondition');
  assert.equal(reviewState.currentComparison(pairReply(baseline, previous), baseline, shown.session), null, 'A-B comparison is withheld');
});

test('market adoption success publishes the server reply; only a result bound to it is current', () => {
  const previous = session();
  // The applied price advances the event and invalidates the old calculation on the server.
  const applied = event(previous, 1, { calculation_state: 'stale', result: null });
  assert.equal(reviewState.currentResult(displayedReview(applied, general).session), null);
  // A reply whose result binding matches its own request (version match) remains current.
  const recalculated = event(previous, 2);
  assert.ok(reviewState.currentResult(displayedReview(recalculated, general).session));
  // A reply whose result is bound to another plan version (version mismatch) is never current.
  const mismatched = event(previous, 2, { request: { ...previous.view.request, plan: { ...previous.view.request.plan, version: 2 } } });
  assert.equal(reviewState.currentResult(displayedReview(mismatched, general).session), null);
});

test('refresh republishes the server Session without its result, whether or not the version changed', () => {
  // main.tsx refresh(): publish(hideResult(await api.refresh(base)), base) — already in place; kept as a regression check.
  for (const reply of [session(), event(session(), 3)]) {
    assert.equal(reviewState.currentResult(displayedReview(hideResult(reply), general).session), null);
  }
});

test('redevelopment mode keeps hiding while busy, and draft edits hide in every mode', () => {
  assert.equal(displayedReview(session(), { ...general, redevelopment: true, busy: true }).hidden, true);
  assert.equal(displayedReview(session(), { ...general, busy: true }).hidden, false);
  assert.equal(displayedReview(session(), { ...general, draftBlocked: true }).hidden, true);
});
