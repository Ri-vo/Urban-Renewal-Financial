import assert from 'node:assert/strict';
import test from 'node:test';
import { addDeal, draftKey, emptyPipeline, readPipeline, reviewSwitchDecision, savePipeline, siteReferences, updateDeal } from '../src/features/deal-pipeline/pipeline';
import type { DealCase, SiteIdentity } from '../src/features/deal-pipeline/pipeline';
import { reviewState } from '../src/state';
const ids = ['00000000-0000-4000-8000-000000000001', '00000000-0000-4000-8000-000000000002'];
const identity: SiteIdentity = { officialId: 'official-test', jurisdiction: 'test-jurisdiction',
  businessScope: 'test-scope', edition: 'test-edition', sourceMode: 'recorded', sourceState: 'ready',
  selectedSiteId: 'test-record', sourceSnapshot: 'a'.repeat(64),
  sourceVersion: 'source-1', siteVersion: 'site-1', evidenceRefs: ['https://example.invalid/test-evidence'] };
function deal(index: number, site: SiteIdentity | null = null): DealCase {
  return { local_deal_id: ids[index], display_name: 'same-name', entry_origin: 'manual_proposal',
    provenance: 'proposal-' + index, official_id_hint: 'unverified-hint', lifecycle: 'active',
    created_at: '2026-11-09', identity: site, identityReason: site ? 'test-verified-fixture' : 'unknown' };
}
test('case registration is idempotent by local ID, never by similar names or addresses', () => {
  const first = addDeal(emptyPipeline(), deal(0));
  assert.equal(addDeal(first, { ...deal(0), provenance: 'do not overwrite' }), first);
  const both = addDeal(first, deal(1));
  assert.equal(both.cases.length, 2);
  assert.equal(siteReferences(both).size, 0);
  assert.notEqual(draftKey(ids[0]), draftKey(ids[1]));
  assert.throws(() => draftKey('../other'));
});
test('verified identical identity normalizes only Site references and preserves independent cases/provenance', () => {
  const both = addDeal(addDeal(emptyPipeline(), deal(0, identity)), deal(1, {
    ...identity, sourceSnapshot: 'b'.repeat(64), selectedSiteId: 'other-record', sourceVersion: 'source-2',
    siteVersion: 'site-2', evidenceRefs: ['https://example.invalid/second'],
  }));
  const refs = [...siteReferences(both).values()];
  assert.equal(refs.length, 1);
  assert.deepEqual(refs[0].caseIds, ids);
  assert.equal(refs[0].evidenceRefs.length, 2);
  assert.deepEqual(both.cases.map(item => item.provenance), ['proposal-0','proposal-1']);
  assert.equal(updateDeal(both, ids[0], { lifecycle: 'archived' }).cases[1].lifecycle, 'active');
});
test('jurisdiction, official ID and scope differences keep projects separate', () => {
  for (const changed of [
    { jurisdiction: 'other' }, { officialId: 'other' }, { businessScope: 'other' },
  ]) {
    const both = addDeal(addDeal(emptyPipeline(), deal(0, identity)), deal(1, { ...identity, ...changed }));
    assert.equal(siteReferences(both).size, 2);
  }
  assert.throws(() => addDeal(emptyPipeline(), deal(0, { ...identity, sourceState: 'stale' as 'ready' })));
});
test('registry restoration validates versions and preserves invalid storage instead of replacing it', () => {
  const map = new Map<string,string>();
  const storage = { getItem: (key: string) => map.get(key) ?? null, setItem: (key: string, value: string) => { map.set(key,value); } };
  const value = addDeal(emptyPipeline(), deal(0));
  savePipeline(storage,value);
  assert.deepEqual(readPipeline(storage).value, value);
  const raw = JSON.stringify({ ...value, version: 999 });
  storage.setItem('urban-deal-pipeline-v1', raw);
  assert.ok(readPipeline(storage).warning);
  assert.equal(storage.getItem('urban-deal-pipeline-v1'), raw);
  assert.ok(readPipeline({ getItem: () => { throw Error('denied'); } }).warning);
  assert.throws(() => savePipeline({ setItem: () => { throw Error('quota'); } }, value));
});
test('drafts preserve decision conditions, restore legacy inputs and never contain a prior Run', () => {
  const request = { contract_version: 'test', model_version: 'test',
    plan: { site_id: 's', plan_id: 'p', version: 1, source_version: 'v' },
    scenario: { site_id: 's', plan_id: 'p', scenario_id: 'x', version: 1, plan_version: 1 }, budget: {}, finance: {} };
  const raw = reviewState.saveInputs({ case: 'synthetic', restoreA: request, restoreB: request,
    decision: 'hold', note: 'separate note', decisionBasis: request });
  assert.deepEqual(reviewState.restoreInputs(raw)?.decisionBasis, request);
  assert.equal(reviewState.restoreInputs(JSON.stringify({ ...JSON.parse(raw), version: 'prior-review-version' }))?.note, 'separate note');
  for (const field of ['result','session_id','comparison']) assert.equal(field in JSON.parse(raw), false);
});

test('legacy deals and previously stored identity hints load without a verified reference', () => {
  const { identity: _identity, identityReason: _reason, ...legacy } = deal(0);
  const oldIdentity = { ...identity, selectedSiteId: undefined, sourceSnapshot: undefined };
  const raw = JSON.stringify({ version: 1, activeId: ids[0], cases: [legacy, deal(1, oldIdentity)] });
  const { value, warning } = readPipeline({ getItem: () => raw });
  assert.equal(warning, '');
  assert.equal(value.activeId, ids[0]);
  assert.deepEqual(value.cases.map(item => item.provenance), ['proposal-0', 'proposal-1']);
  assert.equal(siteReferences(value).size, 0);
});


test('separate proposal editions share a verified project without losing edition provenance', () => {
  const first = addDeal(emptyPipeline(), deal(0, identity));
  const second = addDeal(first, deal(1, { ...identity, edition: 'next-edition' }));
  assert.equal(siteReferences(second).size, 1);
  assert.deepEqual(second.cases.map(item => item.identity?.edition), ['test-edition', 'next-edition']);
});

test('#240 switch guard asks only when a Review remount would drop unapplied edits', () => {
  assert.equal(reviewSwitchDecision(ids[0], ids[1], true), 'confirm');
  assert.equal(reviewSwitchDecision(ids[0], 'independent-review', true), 'confirm');
  assert.equal(reviewSwitchDecision(ids[0], ids[0], true), 'proceed');
  assert.equal(reviewSwitchDecision('legacy-review', 'legacy-review', true), 'proceed');
  assert.equal(reviewSwitchDecision(ids[0], ids[1], false), 'proceed');
});
