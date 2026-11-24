import assert from 'node:assert/strict';
import test from 'node:test';
import { pages, pageFromHash, managementIdFromHash, parseProjects, timeline, actualLabel } from '../src/shared/design/management-model';

test('all approved workspace locations and project deep links are refreshable', () => {
  for (const page of pages) assert.equal(pageFromHash('#/' + page), page);
  assert.equal(pageFromHash('#/'), 'landing');
  const id = '0123456789abcdef0123456789abcdef';
  assert.equal(pageFromHash('#/management/' + id), 'manage');
  assert.equal(managementIdFromHash('#/management/' + id), id);
  assert.equal(managementIdFromHash('#/manage/' + id), id);
  assert.equal(managementIdFromHash('#/manage'), null);
});
test('in-page anchors and invalid project paths do not select a project', () => {
  for (const hash of ['#faq','#finance-inputs','#/unknown','#/management/../x','#/management/a/b','#/manage/%2F','#/manage/'+'a'.repeat(129)]) {
    assert.equal(pageFromHash(hash), null);
    assert.equal(managementIdFromHash(hash), null);
  }
});
test('management list contains only recorded ID, proposal and baseline version', () => {
  assert.deepEqual(parseProjects([]), []);
  const row = { id: 'p-1', baseline_version: 2, registration: { proposal_id: 'q-1' }, pendingChanges: 42 };
  assert.deepEqual(parseProjects([row]), [{ id: 'p-1', proposalId: 'q-1', baselineVersion: 2 }]);
  assert.throws(() => parseProjects({ projects: [] }), /invalid_management_list/);
});
test('duplicate, invalid and unbound project rows fail closed', () => {
  const row = { id: 'p-1', baseline_version: 2, registration: { proposal_id: 'q-1' } };
  assert.throws(() => parseProjects([row,row]), /duplicate_management_identity/);
  assert.throws(() => parseProjects([{...row,id:'../p'}]), /invalid_management_identity/);
  assert.throws(() => parseProjects([{...row,registration:{proposal_id:' '}}]), /invalid_management_identity/);
  for (const version of [0,-1,1.5,Infinity,Number.MAX_SAFE_INTEGER+1]) assert.throws(() => parseProjects([{...row,baseline_version:version}]), /invalid_management_identity/);
});
test('timeline follows registered dates and rejects impossible dates', () => {
  assert.deepEqual(timeline([null,'2026-02-30','2026-13-01','0000-01-01']), []);
  const months = timeline(['2027-01-01','2026-12-31',null]);
  assert.equal(months.length,14);
  assert.equal(months[0],'2026-12');
  assert.equal(months[13],'2028-01');
  assert.equal(timeline(['2028-02-29'])[0],'2028-02');
});
test('confirmed zero, missing, unsupported and invalid amounts remain distinct', () => {
  assert.equal(actualLabel('confirmed',0),'0원');
  assert.equal(actualLabel('confirmed',1234),'1,234원');
  assert.equal(actualLabel('missing',null),'미입력');
  assert.equal(actualLabel('unsupported',null),'미지원');
  for (const amount of [null,-1,0.5,Infinity,Number.MAX_SAFE_INTEGER+1]) assert.equal(actualLabel('confirmed',amount),'미확인');
});
