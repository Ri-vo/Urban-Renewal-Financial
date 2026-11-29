import assert from 'node:assert/strict';
import test from 'node:test';
import { parseProjects } from '../src/shared/design/management-projects';

test('management listing only uses fields present in the #170 API response', () => {
  const result = parseProjects([
    { id: 'prj-1', baseline_version: 2, registration: { proposal_id: 'proposal-1' }, milestones: {}, risks: {} },
  ]);
  assert.deepEqual(result, [{ id: 'prj-1', proposalId: 'proposal-1', baselineVersion: 2, name: '사업지명 미확인', pendingChanges: null }]);
  assert.equal(Object.hasOwn(result[0], 'pendingChangeCount'), false);
});

test('management listing does not invent projects or quietly accept invalid contracts', () => {
  assert.deepEqual(parseProjects([]), []);
  assert.throws(() => parseProjects({ projects: [] }), /invalid_management_list/);
  assert.throws(() => parseProjects([{ id: 'a', baseline_version: 0, registration: { proposal_id: 'p' } }]), /invalid_management_identity/);
  assert.throws(() => parseProjects([{ id: 'a', baseline_version: 1, registration: {} }]), /invalid_management_identity/);
});

test('management listing shows saved site names and hides unnamed site identifiers', () => {
  const row = { id: 'prj-1', baseline_version: 1, registration: { proposal_id: 'proposal-1', site: { id: 'seoul:OA-22856:1081' } } };
  assert.equal(parseProjects([row])[0].name, '사업지명 미확인');
  assert.equal(parseProjects([{ ...row, registration: { ...row.registration, site: { ...row.registration.site, name: '고척4' } } }])[0].name, '고척4');
});