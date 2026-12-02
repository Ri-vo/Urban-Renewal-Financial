import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import test from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { sessionSchema } from '../src/contracts';
import { reviewState } from '../src/state';
import { Finance } from '../src/features/finance/FinanceResults';
import { migrateLegacySelection } from '../src/features/finance/analysis-restoration';

function session(caseName: string) {
  const program = `import json\nfrom services.x1_consumer.factory import build_pipeline\np=build_pipeline('${caseName}',calculate=False)\nprint(json.dumps(dict(session_id='test',event_version=0,view=p.view())))`;
  return sessionSchema.parse(JSON.parse(execFileSync('python', ['-B', '-c', program], { cwd: '..', encoding: 'utf8' })));
}

test('manual and illustrative sessions round-trip inputs, notes and mode', () => {
  for (const name of ['manual', 'illustrative', 'synthetic'] as const) {
    const current = session(name);
    const request = current.view.request;
    const raw = reviewState.saveInputs({ case: name, entryMode: 'assumed', restoreA: request, restoreB: request,
      decision: 'hold', note: 'kept note', sourceSnapshot: current.view.snapshot_id });
    const restored = reviewState.restoreInputs(raw);
    assert.equal(restored?.case, name);
    assert.equal(restored?.note, 'kept note');
    assert.deepEqual(restored?.restoreB, request);
    assert.equal(reviewState.currentResult(current), null);
    assert.doesNotMatch(renderToStaticMarkup(createElement(Finance, { session: current })), /<table>|<dd>/);
  }
});

test('legacy selected-site input migration keeps assumptions and rejects other sites', () => {
  const current = session('manual').view.request;
  current.plan.source_version = 'catalog-only';
  const old = structuredClone(current);
  old.plan.source_version = 'assumed-plan@recorded'; old.plan.plan_id = 'AB';
  old.scenario.plan_id = 'AB'; old.scenario.scenario_id = 'old-scenario';
  old.scenario.price_rows = [{ price_krw: 123 }];
  const selection = { source_case: 'recorded', source_snapshot: 'a'.repeat(64), site_id: old.plan.site_id,
    use_fallback: false, confirm_assumptions: true, selected_mode: 'recorded', original_state: 'ready', mapping_verified: false } as const;
  const migrated = migrateLegacySelection(old, current, selection);
  assert.equal(migrated.plan.source_version, old.plan.source_version);
  assert.deepEqual(migrated.scenario.price_rows, old.scenario.price_rows);
  assert.equal(migrated.plan.plan_id, current.plan.plan_id);
  const other = structuredClone(current); other.plan.site_id = 'different';
  assert.equal(migrateLegacySelection(old, other, selection), old);
});
