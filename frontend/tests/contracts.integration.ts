import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { comparisonSchema, sessionSchema, sourceSchema, viewSchema } from '../src/contracts';

const fixtures = JSON.parse(readFileSync(0, 'utf8'));
for (const fixture of fixtures.examples) viewSchema.parse(fixture);
for (const fixture of fixtures.sources) sourceSchema.parse(fixture);
for (const fixture of fixtures.sessions) sessionSchema.parse(fixture);
for (const fixture of fixtures.comparisons) comparisonSchema.parse(fixture);

const view = viewSchema.parse(fixtures.examples[0]);
assert.equal(view.result?.status, 'calculated');
assert.equal(view.result?.periods?.[0].cash_deficit, 0);
assert.equal(view.claim_boundary.legal_threshold, null);
assert.equal(sourceSchema.parse(fixtures.sources[2]).response.total_count, 0);
assert.equal(sourceSchema.parse(fixtures.sources[3]).response.records, null);

const realSiteFixture = viewSchema.parse(fixtures.examples[2]);
assert.equal(realSiteFixture.screening?.rule_scope.active_real_rules, 0);
assert.equal(realSiteFixture.screening?.result?.threshold, null);
assert.equal(realSiteFixture.legal_status, 'needs_expert');
assert.equal(view.screening?.rule_scope.activation, 'synthetic');
assert.equal(view.screening?.result?.threshold, '30');

const badClaim = structuredClone(view);
delete (badClaim.claim_boundary.axes as Partial<typeof badClaim.claim_boundary.axes>).spatial;
assert.equal(viewSchema.safeParse(badClaim).success, false);
assert.equal(viewSchema.safeParse({ ...view, finance_safety: null }).success, false);
assert.equal(viewSchema.safeParse({ ...view, revision: '2' }).success, false);
assert.equal(viewSchema.safeParse({ ...view, snapshot_id: 'a'.repeat(64) }).success, false);
assert.equal(viewSchema.safeParse({ ...view, result: { ...view.result, periods: [] } }).success, false);
assert.equal(sessionSchema.safeParse({ session_id: 'session', event_version: 0 }).success, false);
assert.equal(comparisonSchema.safeParse({ ...fixtures.comparisons[0], alternative: null }).success, false);
console.log('RT1 contract fixtures and invalid boundaries passed');
