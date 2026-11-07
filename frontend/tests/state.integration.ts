import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import { comparisonSchema, sessionSchema } from '../src/contracts';
import { createStateAdapters, hideResult } from '../src/state';
import type { LegacyState } from '../src/state';

const legacy = createRequire(import.meta.url)('../../services/review_ui/state.js') as LegacyState;
const state = createStateAdapters(legacy);
// The production bundle may place a CommonJS module variable in the same scope.
const browser: { ReviewState?: LegacyState } = {};
const moduleStub = { exports: {} };
runInNewContext(readFileSync(new URL('../../services/review_ui/state.js', import.meta.url), 'utf8'), {
  window: browser, module: moduleStub,
});
assert.equal(typeof browser.ReviewState?.current, 'function');
assert.deepEqual(moduleStub.exports, {});
const fixtures = JSON.parse(readFileSync(0, 'utf8'));
const [initial, , current, alternative] = fixtures.sessions.map((fixture: unknown) => sessionSchema.parse(fixture));
const comparison = comparisonSchema.parse(fixtures.comparisons[0]);

for (const session of [initial, current, alternative, hideResult(current)]) {
  assert.deepEqual(state.claim(session), legacy.boundary(session));
  assert.deepEqual(state.financeSupport(session), legacy.financeSupport(session));
  assert.equal(Boolean(state.currentResult(session)), legacy.current(session));
}
assert.equal(state.claim(current)?.legal_rule_active, false);
assert.equal(state.claim(current)?.legal_threshold, null);
assert.equal(state.claim(current)?.axes.official_identity.state, 'unknown');
assert.equal(state.currentResult(current)?.periods[0].cash_deficit, 0);
assert.equal(state.currentResult(hideResult(current)), null);
assert.equal(state.currentComparison(comparison, current, alternative)?.metrics?.closing_cash.delta, 0);
assert.equal(state.currentComparison(comparison, hideResult(current), alternative), null);
assert.equal(state.currentComparison(comparison, alternative, current), null);
const obsolete = { ...current, event_version: current.event_version + 1 };
assert.equal(state.currentComparison(comparison, obsolete, alternative), null);

const unsupported = structuredClone(current);
unsupported.view.finance_safety.support = 'not_calculable';
assert.equal(legacy.current(unsupported), false);
assert.equal(state.currentResult(unsupported), null);
assert.equal(state.currentComparison(comparison, unsupported, alternative), null);
const mismatched = structuredClone(current);
mismatched.view.result!.binding.source_version = 'incorrect-version';
assert.equal(state.currentResult(mismatched), null);

const context = { case: 'synthetic' as const, a: current, b: alternative, decision: 'hold' as const, note: '조건 검토' };
const saved = state.saveInputs(context);
assert.equal(saved, legacy.save(context));
assert.deepEqual(state.restoreInputs(saved), legacy.restore(saved));
for (const key of ['result', 'session_id', 'event_version', 'comparison']) assert.equal(key in JSON.parse(saved), false);
assert.equal(state.restoreInputs('broken json'), null);
const broken = JSON.parse(saved);
broken.baseline.plan = [];
assert.equal(state.restoreInputs(JSON.stringify(broken)), null);
console.log('RT1 shared state, stale output, and input-only restore checks passed');
