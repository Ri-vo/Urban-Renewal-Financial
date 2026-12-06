import assert from 'node:assert/strict';
import test from 'node:test';
import { registerManagement } from '../src/api';
import { saveAssignment, type Project } from '../src/features/project-management/live';

const registration = {
  proposal_id: 'proposal-A', site: { id: 'site-A' }, plan_ref: 'AB', scenario_ref: 'scenario-A',
  source_snapshot: {}, provenance: {},
  management_start_date: '2026-11-25', baseline: { note: 'A' },
};
const id = 'a'.repeat(32);
const project = { id, registration, baseline_version: 1, forecast_version: 1, milestones: {}, risks: {}, actuals: {} };
const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status });

test('a lost registration response is resolved by an exact, proposal-scoped read', async context => {
  const url: string[] = [];
  context.mock.method(globalThis, 'fetch', async (path: string, init: RequestInit) => {
    url.push(path);
    if (init.method === 'POST') throw new TypeError('network');
    return json([project]);
  });
  assert.equal((await registerManagement(registration)).id, id);
  assert.deepEqual(url, ['/api/management/projects', '/api/management/projects?proposal_id=proposal-A']);
});

test('a registration conflict must not adopt a different baseline for the same proposal', async context => {
  context.mock.method(globalThis, 'fetch', async (_: string, init: RequestInit) => init.method === 'POST'
    ? json({ error: 'proposal_conflict' }, 409)
    : json([{ ...project, registration: { ...registration, baseline: { note: 'other' } } }]));
  await assert.rejects(registerManagement(registration), /management_register_409/);
});

test('a success status with a mismatched risk acknowledgement is rejected', async context => {
  const risk = { id: 'risk-A', cause: 'cause', impact: 'impact', status: 'open', action_status: 'open',
    milestone_id: null, change_id: null, finance_ref: null, owner: null, due_date: null,
    mitigation_action: null, resolution_evidence: null };
  context.mock.method(globalThis, 'fetch', async () => json({ ...risk, id: 'risk-B', owner: 'team', due_date: '2026-12-01' }));
  const record: Project = { ...project, risks: { [risk.id]: risk } };
  await assert.rejects(saveAssignment(record, risk.id, 'team', '2026-12-01'), /management_assignment_mismatch/);
});

test('P07: registration equivalence is checked against the JSON actually sent, not the caller object', async context => {
  // #244 P07 keeps the stringify/parse round trip: undefined keys and Date values exist only in the
  // caller object, so comparing the server echo with that object would reject a committed registration.
  const url: string[] = [];
  const sent = { ...registration, owner: undefined, site: { id: 'site-A', note: undefined },
    provenance: { observed_at: new Date('2026-11-25T00:00:00Z') } };
  context.mock.method(globalThis, 'fetch', async (path: string, init: RequestInit) => {
    url.push(path);
    return json({ ...project, registration: JSON.parse(String(init.body)) }, 201);
  });
  assert.equal((await registerManagement(sent)).id, id);
  assert.deepEqual(url, ['/api/management/projects'], 'a matching acknowledgement needs no verification read');
});
