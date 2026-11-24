import assert from 'node:assert/strict';
import test from 'node:test';
import { actualLabel, timeline } from '../src/features/project-management/live';
import { parseProjects } from '../src/shared/design/management-projects';

test('live management dates do not invent duration or a fixed demo date',()=>{
  assert.deepEqual(timeline([null]),[]);
  const months=timeline(['2027-01-01','2026-12-31',null]);
  assert.equal(months.length,14);assert.equal(months[0],'2026-12');assert.equal(months[13],'2028-01');
});
test('actuals distinguish confirmed zero from missing and unsupported',()=>{
  assert.equal(actualLabel('confirmed',0),'0원');
  assert.equal(actualLabel('missing',null),'미입력');
  assert.equal(actualLabel('unsupported',null),'미지원');
  assert.equal(actualLabel('confirmed',null),'미확인');
});
test('management listing rejects invalid route identities and duplicate project identities',()=>{
  const row={id:'p-1',baseline_version:1,registration:{proposal_id:'q'}};
  assert.throws(()=>parseProjects([row,row]),/duplicate_management_identity/);
  assert.throws(()=>parseProjects([{...row,id:'../p'}]),/invalid_management_identity/);
});
