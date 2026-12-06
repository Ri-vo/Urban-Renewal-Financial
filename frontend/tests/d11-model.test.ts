import { test } from 'node:test';
import { strict as assert } from 'node:assert';
import { byView, fields, presentation, projectEvidenceFields } from '../src/features/redevelopment/model';
import { isCurrentSimulationReply, type ContributionSimulationReply } from '../src/features/redevelopment/simulation-contract';
import type { Session } from '../src/contracts';

test('simplified D11 fields remove F13, F14, F15, and F17 while keeping 14 total items across 4 views', () => {
  const expectedIds = ['F01', 'F02', 'F03', 'F04', 'F05', 'F06', 'F07', 'F08', 'F09', 'F10', 'F11', 'F12', 'F16'];
  assert.deepEqual(fields.map(f => f.id), expectedIds);
  assert.deepEqual(projectEvidenceFields.map(f => f.id), ['F18']);
  assert.equal(fields.length + projectEvidenceFields.length, 14);
  for (const removed of ['F13', 'F14', 'F15', 'F17']) {
    assert.equal([...fields, ...projectEvidenceFields].find(f => f.id === removed), undefined);
  }
  assert.equal(byView('contractor').find(f => f.id === 'F14'), undefined);
  assert.equal(byView('project').find(f => f.id === 'F13'), undefined);
});

test('valid 0, unknown, stale, and source error cannot be conflated', () => {
  const revenue = fields.find(f => f.id === 'F04')!;
  const zero = presentation(revenue, 'zero');
  const unknown = presentation(revenue, 'unknown');
  const stale = presentation(revenue, 'stale');
  assert.equal(zero.text, '0 억 원');
  assert.equal(unknown.text, '값 미확인');
  assert.equal(stale.text, '표시 보류');
  assert.equal(presentation(fields.find(f => f.id === 'F09')!, 'source_error').status, '원천 장애');
});

test('F10 is an assumption-based simulation that suppresses stale numbers and unknown values', () => {
  const f10 = fields.find(f => f.id === 'F10')!;
  assert.equal(f10.view, 'association');
  assert.equal(presentation(f10, 'baseline').status, '범위 제한');
  assert.equal(presentation(f10, 'stale').text, '표시 보류');
  assert.equal(presentation(f10, 'unknown').text, '값 미확인');
  for (const id of ['F03', 'F04', 'F05', 'F06', 'F10']) {
    assert.equal(presentation(fields.find(f => f.id === id)!, 'stale').text, '표시 보류');
  }
});

test('isCurrentSimulationReply invalidates stale outputs on assumption edits, pendingInput, or context changes', () => {
  const session = {
    session_id: 's1', event_version: 2,
    view: {
      snapshot_id: 'a'.repeat(64), calculation_state: 'current',
      mapping: { site_id: 'site-1', site_version: 'v1' },
      request: { plan: { plan_id: 'p1', version: 1 }, scenario: { scenario_id: 'sc1', version: 1 } },
      result: { binding: { input_hash: 'h1' } },
    },
  } as unknown as Session;
  const reply = {
    binding: {
      session_id: 's1', event_version: 2, site_id: 'site-1', site_version: 'v1',
      source_snapshot: 'a'.repeat(64), plan_id: 'p1', plan_version: 1,
      scenario_id: 'sc1', scenario_version: 1, calculation_state: 'current', finance_input_hash: 'h1',
    },
  } as unknown as ContributionSimulationReply;
  assert.equal(isCurrentSimulationReply(reply, session, false, 'sig1', 'sig1'), true);
  assert.equal(isCurrentSimulationReply(reply, session, false, 'sig1', 'sig2'), false);
  assert.equal(isCurrentSimulationReply(reply, session, true, 'sig1', 'sig1'), false);
  assert.equal(isCurrentSimulationReply(reply, { ...session, event_version: 3 }, false, 'sig1', 'sig1'), false);
  assert.equal(isCurrentSimulationReply(reply, { ...session, view: { ...session.view, mapping: { ...session.view.mapping, site_id: 'site-2' } } } as Session, false, 'sig1', 'sig1'), false);
});
