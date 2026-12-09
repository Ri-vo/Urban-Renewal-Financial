import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { comparisonSchema, sessionSchema, sourceSchema, viewSchema } from '../src/contracts';

const fixtures = JSON.parse(readFileSync(0, 'utf8'));
for (const fixture of fixtures.examples) viewSchema.parse(fixture);
for (const fixture of fixtures.sources) sourceSchema.parse(fixture);
for (const fixture of fixtures.sessions) sessionSchema.parse(fixture);
for (const fixture of fixtures.comparisons) comparisonSchema.parse(fixture);

// 예시는 위치가 아니라 사례 이름으로 고른다. `manual`(기본, 미입력이라 blocked_missing_inputs가 정상)과
// `illustrative`가 CASES 앞에 추가된 뒤로 0번·2번 위치는 더 이상 synthetic·gocheok_hold가 아니다.
const example = (name: string) => fixtures.examples[fixtures.example_cases.indexOf(name)];
assert.equal(viewSchema.parse(example('manual')).result?.status, 'blocked_missing_inputs');
const view = viewSchema.parse(example('synthetic'));
assert.equal(view.result?.status, 'calculated');
// 월별 자금수지 단순화(#378, ebf13fa) 뒤로 차입 실행·출자 납입은 원장에 없다. synthetic 첫 달은
// 기초 현금 10 + 수입 100 - 지급 290 - 수수료 3 = -183이라 부족액 183, 마지막 달은 0이다
// (같은 값을 tests/test_b3_contract.py가 독립적으로 단언한다).
assert.equal(view.result?.periods?.[0].cash_deficit, 183);
assert.equal(view.result?.periods?.[2].cash_deficit, 0);
assert.equal(view.claim_boundary.legal_threshold, null);
assert.equal(sourceSchema.parse(fixtures.sources[2]).response.total_count, 0);
assert.equal(sourceSchema.parse(fixtures.sources[3]).response.records, null);

const realSiteFixture = viewSchema.parse(example('gocheok_hold'));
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
