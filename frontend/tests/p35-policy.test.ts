import assert from 'node:assert/strict';
import test from 'node:test';
import { webcrypto } from 'node:crypto';
import { cloneProfile, evaluationMatches, importProfile, newProfile, profileSchema, readProfileVersion, restoreProfiles, reverseTargets, type Evaluation } from '../src/features/corporate-policy/policy-contract';
import { changeComparison, comparisonOf, editValue, wireValue } from '../src/features/corporate-policy/policy-edit-values';
import { pageFromHash } from '../src/shared/design/management-model';

if (!globalThis.crypto) Object.defineProperty(globalThis, 'crypto', { value: webcrypto });

test('profiles clone independently, retain versions and reject corrupt files', () => {
  const first = newProfile();
  const revised = { ...first, versions: [...first.versions, { ...structuredClone(first.versions[0]), version: 2, name: '변경' }] };
  assert.equal(importProfile(JSON.stringify(revised)).versions.length, 2);
  const illustrative = newProfile('illustrative'); illustrative.versions[0].perspective = 'contractor';
  const copy = cloneProfile(importProfile(JSON.stringify(illustrative)));
  assert.equal(copy.versions[0].origin, 'illustrative');
  assert.equal(copy.versions[0].perspective, 'contractor');
  const old = JSON.parse(JSON.stringify(first)); delete old.versions[0].origin; delete old.versions[0].perspective;
  assert.equal(importProfile(JSON.stringify(old)).versions[0].origin, 'user_defined');
  assert.equal(importProfile(JSON.stringify(old)).versions[0].perspective, 'unspecified');
  const clone = cloneProfile(revised);
  assert.notEqual(clone.id, revised.id);
  assert.notEqual(clone.versions[0].conditions[0].id, revised.versions[1].conditions[0].id);
  clone.versions[0].conditions[0].lower!.value = '999';
  assert.equal(revised.versions[1].conditions[0].lower!.value, '0');
  assert.throws(() => importProfile('{'));
  assert.throws(() => importProfile(' '.repeat(200001)));
  assert.equal(profileSchema.safeParse({ ...first, versions: [first.versions[0], first.versions[0]] }).success, false);
  assert.equal(pageFromHash('#/decision/policy/' + first.id), 'decision');
  assert.equal(pageFromHash('#/decision/policy/threshold-123'), null);
  const storage = { getItem: (key: string) => key === 'p35:one' ? JSON.stringify([first]) : null };
  assert.deepEqual(restoreProfiles(storage, 'one'), [first]);
  assert.deepEqual(restoreProfiles(storage, 'two'), []);
  assert.throws(() => restoreProfiles({getItem: () => JSON.stringify([first, first])}, 'one'));
  const versions = { getItem: (key: string) => key === `p35:one:version:${first.id}` ? '1' : null };
  assert.equal(readProfileVersion(versions, 'one', revised), 1);
  assert.equal(readProfileVersion(versions, 'two', revised), 2);
  assert.equal(profileSchema.safeParse(cloneProfile({ ...first, versions: [{ ...first.versions[0], name: 'x'.repeat(100) }] })).success, true);
});

test('only an unmet inclusive supported bound forwards to existing P33 contract', () => {
  const c = newProfile().versions[0].conditions[0];
  const result = { id: c.id, metric: c.metric, required: true, scope: 'project', applicable: true, lower: c.lower!, upper: null, unit: 'KRW', actual: '-1', status: 'not_met' as const,
    reason: 'condition_not_met', gaps: { lower: '-1' } };
  assert.deepEqual(reverseTargets(c, result), [{ metric: 'closing_cash', op: '>=', value: '0' }]);
  assert.deepEqual(reverseTargets({ ...c, lower: { value: '0', inclusive: false } }, result), []);
  assert.deepEqual(reverseTargets({ ...c, metric: 'duration' }, result), []);
  assert.deepEqual(reverseTargets(c, { ...result, status: 'unknown' }), []);
  const ratio = { ...c, metric: 'construction_cost_coverage_ratio' as const, unit: 'ratio' as const, lower: { value: '1/2', inclusive: true } };
  assert.deepEqual(reverseTargets(ratio, { ...result, gaps: { lower: '-1/6' } }), [{metric:'construction_cost_coverage_ratio', op:'>=', value:'1/2'}]);
  const upper = { ...c, lower: undefined, upper: { value: '90', inclusive: true } };
  assert.deepEqual(reverseTargets(upper, { ...result, gaps: { upper: '-10' } }), [{metric:'closing_cash', op:'<=', value:'90'}]);
});

test('run, profile or version changes hide the previous result immediately', () => {
  const result = { baseline: { session_id: 'run-a', event_version: 2 }, profile_id: 'profile-a', version: 1 } as Evaluation;
  assert.equal(evaluationMatches(result, 'run-a', 2, 'profile-a', 1), true);
  assert.equal(evaluationMatches(result, 'run-a', 3, 'profile-a', 1), false);
  assert.equal(evaluationMatches(result, 'run-b', 2, 'profile-a', 1), false);
  assert.equal(evaluationMatches(result, 'run-a', 2, 'profile-b', 1), false);
  assert.equal(evaluationMatches(result, 'run-a', 2, 'profile-a', 2), false);
});

test('policy editor converts units exactly without changing contract bounds', () => {
  assert.equal(wireValue('100.00000001', 'KRW'), '10000000001');
  assert.equal(editValue('10000000001', 'KRW'), '100.00000001');
  assert.equal(wireValue('0.000000001', 'KRW'), null);
  assert.equal(wireValue('120.5', 'ratio'), '241/200');
  assert.equal(editValue('1/3', 'ratio'), '100/3');
  assert.equal(wireValue('100/3', 'ratio'), '1/3');
  assert.equal(wireValue('48.5', 'month'), null);
  assert.equal(wireValue('', 'KRW'), null);
  assert.equal(wireValue('100000000', 'KRW'), null);
  const c = newProfile().versions[0].conditions[0];
  const range = { ...c, lower: { value: '1', inclusive: false }, upper: { value: '3', inclusive: true } };
  assert.equal(comparisonOf(range), 'range');
  assert.deepEqual(changeComparison(range, 'range'), range);
  const upper = changeComparison(range, 'lt');
  assert.equal(upper.lower, undefined);
  assert.deepEqual(upper.upper, { value: '3', inclusive: false });
  assert.equal(comparisonOf(upper), 'lt');
});
