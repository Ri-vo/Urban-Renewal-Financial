import assert from 'node:assert/strict';
import test from 'node:test';
import { pages, pageFromHash, managementIdFromHash, managementAtlasProjectIdFromHash, managementAtlasReference, nextManagementTab, parseProjects, timeline, actualLabel } from '../src/shared/design/management-model';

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
  assert.deepEqual(parseProjects([row]), [{ id: 'p-1', proposalId: 'q-1', baselineVersion: 2, name: '사업지명 미확인', pendingChanges: null }]);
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

test('management Atlas deep link is distinct from ordinary Atlas and project routes', () => {
  const id='0123456789abcdef0123456789abcdef';
  assert.equal(pageFromHash('#/atlas/management/'+id),'atlas');
  assert.equal(managementAtlasProjectIdFromHash('#/atlas/management/'+id),id);
  assert.equal(managementIdFromHash('#/atlas/management/'+id),null);
  for (const hash of ['#/atlas','#/atlas/management/../x','#/atlas/management/p-1','#/atlas/management/'+id+'/x']) assert.equal(managementAtlasProjectIdFromHash(hash),null);
});
test('management Atlas reference requires the registered project, non-synthetic site and exact source binding',()=>{
  const id='0123456789abcdef0123456789abcdef',snapshot='a'.repeat(64);
  const evidence={mode:'recorded',siteId:'site-1',siteVersion:'edition-1',sourceVersion:'source-1',snapshot};
  const registration={site:{id:'site-1'},source_snapshot:{source_version:'source-1',snapshot_id:snapshot},provenance:{judgment_evidence:evidence}};
  const project={id,registration};
  assert.deepEqual(managementAtlasReference(project,id),{siteId:'site-1',siteVersion:'edition-1',sourceVersion:'source-1',snapshot});
  assert.equal(managementAtlasReference(project,'b'.repeat(32)),null);
  for(const bad of [{mode:'mock'},{siteId:'other'},{siteVersion:''},{sourceVersion:'other'},{snapshot:'b'.repeat(64)}]){
    assert.equal(managementAtlasReference({...project,registration:{...registration,provenance:{judgment_evidence:{...evidence,...bad}}}},id),null);
  }
  assert.equal(managementAtlasReference({...project,registration:{...registration,site:{id:'synthetic'}}},id),null);
  assert.equal(managementAtlasReference({...project,registration:{...registration,provenance:{}}},id),null);
});

test('management tab keyboard navigation wraps, supports Home and End and ignores unrelated keys',()=>{
  assert.equal(nextManagementTab(2,'ArrowRight'),0);
  assert.equal(nextManagementTab(0,'ArrowLeft'),2);
  assert.equal(nextManagementTab(1,'Home'),0);
  assert.equal(nextManagementTab(1,'End'),2);
  assert.equal(nextManagementTab(1,'Tab'),null);
  assert.equal(nextManagementTab(-1,'Home'),null);
});


test('action list uses recorded unresolved prerequisites, open risks, and calculation state', async () => {
  const { managementActions } = await import('../src/features/project-management/management-data');
  const { projectSchema } = await import('../src/features/project-management/live');
  const milestone = (id: string, predecessors: string[], forecast_date: string | null) => ({ id, name: id, category: 'work', baseline_date: null, forecast_date, actual_date: null, owner: null, status: 'planned', evidence: null, predecessors });
  const risk = { id: 'r', cause: '위험', impact: '영향', status: 'open', milestone_id: null, change_id: null, finance_ref: null, owner: null, due_date: null, mitigation_action: null, action_status: 'pending', resolution_evidence: null };
  const project = projectSchema.parse({ id: 'p', baseline_version: 1, forecast_version: 1, registration: { proposal_id: 'q', management_start_date: '2026-01-01', site: {} }, milestones: { a: milestone('a', [], null), b: milestone('b', ['a'], '2026-03-01') }, risks: { r: risk }, actuals: {} });
  assert.deepEqual(managementActions(project, true).map(item => item.key), ['schedule:a', 'risk:r', 'finance']);
  assert.deepEqual(managementActions({ ...project, milestones: { ...project.milestones, a: milestone('a', [], '2026-02-01') }, risks: { r: { ...risk, status: 'closed' } } }, false), []);
});

test('origin link requires a readable registry and a matching proposal', async () => {
  const { managementOrigin } = await import('../src/features/project-management/management-data');
  const id = '11111111-1111-4111-8111-111111111111';
  const registry = { version: 1, activeId: id, cases: [{ local_deal_id: id, display_name: '원래 제안', entry_origin: 'manual_proposal', provenance: '', official_id_hint: '', lifecycle: 'active', created_at: '2026-01-01', identity: null }] };
  assert.equal(managementOrigin({ getItem: () => JSON.stringify(registry) }, id).proposal?.display_name, '원래 제안');
  assert.equal(managementOrigin({ getItem: () => JSON.stringify(registry) }, 'other').proposal, undefined);
  const blocked = managementOrigin({ getItem: () => { throw Error('unavailable'); } }, id);
  assert.equal(blocked.proposal, undefined);
  assert.ok(blocked.warning);
});
