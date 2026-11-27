import assert from 'node:assert/strict';
import test from 'node:test';
import { webcrypto } from 'node:crypto';
import { cloneProfile, evaluationMatches, importProfile, newProfile, profileSchema, restoreProfiles, reverseTargets, type Evaluation } from '../src/features/corporate-policy/policy-contract';
import { disclosureNote } from '../src/features/investment-export/export-contract';
import { pageFromHash } from '../src/shared/design/management-model';

if (!globalThis.crypto) Object.defineProperty(globalThis, 'crypto', { value: webcrypto });

test('profiles clone independently, retain versions and reject corrupt files', () => {
  const first = newProfile();
  const revised = { ...first, versions: [...first.versions, { ...structuredClone(first.versions[0]), version: 2, name: '변경' }] };
  assert.equal(importProfile(JSON.stringify(revised)).versions.length, 2);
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
});

test('only an unmet inclusive supported bound forwards to existing P33 contract', () => {
  const c = newProfile().versions[0].conditions[0];
  const result = { id: c.id, metric: c.metric, required: true, scope: 'project', applicable: true, lower: c.lower!, upper: null, unit: 'KRW', actual: '-1', status: 'not_met' as const,
    reason: 'condition_not_met', gaps: { lower: '-1' } };
  assert.deepEqual(reverseTargets(c, result), [{ metric: 'closing_cash', op: '>=', value: '0' }]);
  assert.deepEqual(reverseTargets({ ...c, lower: { value: '0', inclusive: false } }, result), []);
  assert.deepEqual(reverseTargets({ ...c, metric: 'closing_debt' }, result), []);
  assert.deepEqual(reverseTargets(c, { ...result, status: 'unknown' }), []);
});

test('P35 text is excluded by default and explicit inclusion is bounded', () => {
  assert.equal(disclosureNote('기존 메모', false, '기밀 기준'), '기존 메모');
  assert.equal(disclosureNote('  기존 메모  ', false, '기밀 기준'), '  기존 메모  ');
  assert.equal(disclosureNote('기존 메모', true, '기밀 기준'), '기존 메모\n\n기밀 기준');
  assert.equal(disclosureNote('', true, 'x'.repeat(2001)), null);
});

test('run, profile or version changes hide the previous result immediately', () => {
  const result = { baseline: { session_id: 'run-a', event_version: 2 }, profile_id: 'profile-a', version: 1 } as Evaluation;
  assert.equal(evaluationMatches(result, 'run-a', 2, 'profile-a', 1), true);
  assert.equal(evaluationMatches(result, 'run-a', 3, 'profile-a', 1), false);
  assert.equal(evaluationMatches(result, 'run-b', 2, 'profile-a', 1), false);
  assert.equal(evaluationMatches(result, 'run-a', 2, 'profile-b', 1), false);
  assert.equal(evaluationMatches(result, 'run-a', 2, 'profile-a', 2), false);
});
