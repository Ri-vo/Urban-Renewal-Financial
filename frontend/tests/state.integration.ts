import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { comparisonSchema, sessionSchema } from '../src/contracts';
import { hideResult, reviewState as state } from '../src/state';

const fixtures = JSON.parse(readFileSync(0, 'utf8'));
const [, , current, alternative] = fixtures.sessions.map((fixture: unknown) => sessionSchema.parse(fixture));
const comparison = comparisonSchema.parse(fixtures.comparisons[0]);

assert.equal(state.claim(current)?.legal_rule_active, false);
assert.equal(state.claim(current)?.legal_threshold, null);
assert.equal(state.claim(current)?.axes.official_identity.state, 'unknown');
// 월별 자금수지 단순화(#378, ebf13fa)로 차입 실행·출자 납입이 원장에서 빠져 synthetic 첫 달은
// 10 + 100 - 290 - 3 = -183, 부족액 183이다(tests/test_b3_contract.py:110이 같은 값을 단언).
assert.equal(state.currentResult(current)?.periods[0].cash_deficit, 183);
const hidden = hideResult(current);
assert.equal(state.currentResult(hidden), null);
assert.equal(state.financeSupport(hidden)?.reason, 'stale');
assert.deepEqual(state.financeSupport(hidden)?.warnings, []);
assert.equal(state.claim(hidden)?.axes.scenario.state, 'blocked');
assert.equal(state.claim(hidden)?.axes.finance_input.reason, 'stale');
assert.deepEqual(state.claim(hidden)?.axes.catalog, state.claim(current)?.axes.catalog);
assert.deepEqual(state.claim(hidden)?.axes.legal_applicability, state.claim(current)?.axes.legal_applicability);
assert.equal(state.currentComparison(comparison, current, alternative)?.metrics?.closing_cash.delta, 0);
assert.equal(state.currentComparison(comparison, hideResult(current), alternative), null);
assert.equal(state.currentComparison(comparison, alternative, current), null);
const obsolete = { ...current, event_version: current.event_version + 1 };
assert.equal(state.currentComparison(comparison, obsolete, alternative), null);

const unsupported = structuredClone(current);
unsupported.view.finance_safety.support = 'not_calculable';
assert.equal(state.currentResult(unsupported), null);
assert.equal(state.currentComparison(comparison, unsupported, alternative), null);
const mismatched = structuredClone(current);
mismatched.view.result!.binding.source_version = 'incorrect-version';
assert.equal(state.currentResult(mismatched), null);

const context = { case: 'synthetic' as const, restoreA: current.view.request, restoreB: alternative.view.request, decision: 'hold' as const, note: '조건 검토' };
const saved = state.saveInputs(context);
// 물량 기준안(quantityBaseline)을 저장본에 따로 보존하게 된 뒤(#391, c1c08c2) 복원 결과는 값이 없으면 null을 함께 돌려준다
// (frontend/src/state.ts의 restoreInputs, frontend/tests/spatial-redesign.test.tsx의 R1 시험).
assert.deepEqual(state.restoreInputs(saved), { ...context, quantityBaseline: null, sourceSelection: null });
for (const metadata of [{ sourceSnapshot: 'invalid' }, { decision: 'approve' }, { note: 'x'.repeat(2001) }]) {
  assert.equal(state.restoreInputs(JSON.stringify({ ...JSON.parse(saved), ...metadata })), null);
}
const unsafeClaim = structuredClone(current);
Object.assign(unsafeClaim.view.claim_boundary, { legal_rule_active: true, legal_threshold: 20 });
assert.equal(state.claim(unsafeClaim), null);
assert.equal(state.currentResult(unsafeClaim), null);
const unsafeSupport = structuredClone(current);
Object.assign(unsafeSupport.view.finance_safety, { actual_pf_eligibility: 'approved' });
assert.equal(state.financeSupport(unsafeSupport), null);
assert.equal(state.currentResult(unsafeSupport), null);
for (const key of ['result', 'session_id', 'event_version', 'comparison']) assert.equal(key in JSON.parse(saved), false);
assert.equal(state.restoreInputs('broken json'), null);
const broken = JSON.parse(saved);
broken.baseline.plan = [];
assert.equal(state.restoreInputs(JSON.stringify(broken)), null);
console.log('RT1 shared state, stale output, and input-only restore checks passed');
